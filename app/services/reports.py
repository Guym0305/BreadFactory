from calendar import monthrange
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session, joinedload

from app.models.bakery import Customer, Order, OrderItem, OrderStatus
from app.services.admin import product_label
from app.services.slots import bakery_now, week_sunday

RANGE_PRESETS = ("week", "last", "month", "prev", "custom")
REPORT_TABS = ("revenue", "products", "customers")
CUSTOMER_FILTERS = ("all", "regular", "lapsed")


def _status_name(order: Order) -> str:
    status = order.status
    return status.value if isinstance(status, OrderStatus) else str(status)


def _as_date(value: datetime | date) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value


def months_before(day: date, months: int) -> date:
    """The same calendar day, shifted back by whole months."""
    month = day.month - months
    year = day.year
    while month <= 0:
        month += 12
        year -= 1
    last = monthrange(year, month)[1]
    return date(year, month, min(day.day, last))


def bounds_for(preset: str, today: date, start: date | None, end: date | None) -> tuple[str, date | None, date | None]:
    """Return the chosen preset and inclusive delivery-date bounds.

    A custom range without both dates stays open so the page can ask for them.
    """
    chosen = preset if preset in RANGE_PRESETS else "month"
    if chosen in ("week", "last"):
        sunday = week_sunday(today)
        if chosen == "last":
            sunday -= timedelta(days=7)
        return chosen, sunday, sunday + timedelta(days=6)
    if chosen == "prev":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return chosen, last_prev.replace(day=1), last_prev
    if chosen == "custom":
        if start is None or end is None:
            return chosen, None, None
        if end < start:
            start, end = end, start
        return chosen, start, end
    last = monthrange(today.year, today.month)[1]
    return "month", today.replace(day=1), today.replace(day=last)


def normalize_phone(phone: str | None) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit() or ch == "+")


def customer_key(customer: Customer | None) -> tuple[str, str]:
    """Guests are the same person when the phone matches. Accounts stay themselves."""
    if customer is None:
        return ("missing", "0")
    user = customer.user
    if user is not None and not customer.is_guest:
        return ("account", str(customer.id))
    phone = normalize_phone(customer.phone)
    if phone:
        return ("phone", phone)
    return ("account", str(customer.id))


def _eligible(order: Order, today: date, start: date | None = None, end: date | None = None) -> bool:
    if _status_name(order) == OrderStatus.CANCELLED.value:
        return False
    day = _as_date(order.delivery_date)
    if day > today:
        return False
    if start is not None and day < start:
        return False
    if end is not None and day > end:
        return False
    return True


def _eligible_delivery_days(order: Order, days: set[date]) -> bool:
    if _status_name(order) == OrderStatus.CANCELLED.value:
        return False
    return _as_date(order.delivery_date) in days


def _load_orders(db: Session) -> list[Order]:
    rows = (
        db.query(Order)
        .options(
            joinedload(Order.items).joinedload(OrderItem.product),
            joinedload(Order.customer).joinedload(Customer.user),
        )
        .all()
    )
    unique: dict[int, Order] = {}
    for order in rows:
        unique[order.id] = order
    return list(unique.values())


def _bars(rows: list[dict], value_key: str) -> list[dict]:
    peak = max((row[value_key] for row in rows), default=0)
    if peak <= 0:
        return []
    bars = []
    for row in rows:
        value = row[value_key]
        bars.append({**row, "pct": round(100 * value / peak, 1)})
    return bars


def build_report(
    db: Session,
    *,
    tab: str,
    preset: str,
    start: date | None,
    end: date | None,
    sort: str,
    product_id: int | None,
    who: str,
    lang: str,
    today: date | None = None,
    delivery_days: list[date] | None = None,
) -> dict:
    current = today or bakery_now().date()
    chosen_tab = tab if tab in REPORT_TABS else "revenue"
    chosen_sort = sort if sort in ("qty", "revenue") else "qty"
    chosen_who = who if who in CUSTOMER_FILTERS else "all"
    chosen_preset, range_start, range_end = bounds_for(preset, current, start, end)
    orders = _load_orders(db)
    report = {
        "tab": chosen_tab,
        "preset": chosen_preset,
        "start": range_start,
        "end": range_end,
        "needs_dates": False,
        "needs_delivery_dates": False,
        "delivery_days": sorted(set(delivery_days or [])),
        "sort": chosen_sort,
        "product_id": product_id,
        "who": chosen_who,
        "today": current,
    }
    if chosen_tab == "customers":
        report["needs_dates"] = chosen_preset == "custom" and (range_start is None or range_end is None)
        period = (
            [order for order in orders if _eligible(order, current, range_start, range_end)]
            if range_start is not None and range_end is not None
            else []
        )
        report["customers"] = _customers(orders, current, chosen_who)
        report["revenue"] = _revenue(period)
        report["products"] = _products(period, lang, chosen_sort)
        return report
    day_set = set(delivery_days or [])
    if not day_set:
        period: list[Order] = []
        report["needs_delivery_dates"] = True
    else:
        period = [order for order in orders if _eligible_delivery_days(order, day_set)]
    report["revenue"] = _revenue(period)
    report["products"] = _products(period, lang, chosen_sort)
    report["product_fridays"] = _product_fridays(period, product_id)
    report["selected_product"] = next(
        (row for row in report["products"] if row["product_id"] == product_id),
        None,
    )
    return report


def _revenue(orders: list[Order]) -> dict:
    by_day: dict[date, dict] = {}
    total = 0.0
    for order in orders:
        day = _as_date(order.delivery_date)
        row = by_day.setdefault(day, {"day": day, "revenue": 0.0, "orders": 0, "products": 0})
        row["revenue"] = round(row["revenue"] + float(order.total_amount), 2)
        row["orders"] += 1
        row["products"] += sum(item.quantity for item in order.items)
        total = round(total + float(order.total_amount), 2)
    count = len(orders)
    fridays = [by_day[day] for day in sorted(by_day)]
    return {
        "total": total,
        "orders": count,
        "average": round(total / count, 2) if count else 0.0,
        "fridays": fridays,
        "bars": _bars(fridays, "revenue"),
    }


def _products(orders: list[Order], lang: str, sort: str) -> list[dict]:
    grouped: dict[int, dict] = {}
    for order in orders:
        for item in order.items:
            row = grouped.setdefault(
                item.product_id,
                {
                    "product_id": item.product_id,
                    "name": product_label(item.product, lang),
                    "quantity": 0,
                    "revenue": 0.0,
                },
            )
            row["quantity"] += item.quantity
            row["revenue"] = round(row["revenue"] + item.quantity * float(item.unit_price), 2)
    rows = list(grouped.values())
    if sort == "revenue":
        rows.sort(key=lambda row: (-row["revenue"], -row["quantity"], row["name"]))
    else:
        rows.sort(key=lambda row: (-row["quantity"], -row["revenue"], row["name"]))
    return rows


def _product_fridays(orders: list[Order], product_id: int | None) -> list[dict]:
    if product_id is None:
        return []
    by_day: dict[date, dict] = {}
    for order in orders:
        day = _as_date(order.delivery_date)
        for item in order.items:
            if item.product_id != product_id:
                continue
            row = by_day.setdefault(day, {"day": day, "quantity": 0, "revenue": 0.0})
            row["quantity"] += item.quantity
            row["revenue"] = round(row["revenue"] + item.quantity * float(item.unit_price), 2)
    return [by_day[day] for day in sorted(by_day)]


def _customers(orders: list[Order], today: date, who: str) -> list[dict]:
    grouped: dict[tuple[str, str], dict] = {}
    lapsed_on = months_before(today, 2)
    for order in orders:
        if not _eligible(order, today):
            continue
        customer = order.customer
        key = customer_key(customer)
        day = _as_date(order.delivery_date)
        row = grouped.get(key)
        if row is None:
            phone = normalize_phone(customer.phone) if customer is not None else ""
            guest = key[0] == "phone"
            name = customer.full_name if customer is not None else "—"
            row = {
                "name": name,
                "phone": phone,
                "guest": guest,
                "orders": 0,
                "last": day,
            }
            grouped[key] = row
        elif customer is not None and day >= row["last"]:
            row["name"] = customer.full_name or row["name"]
        row["orders"] += 1
        if day > row["last"]:
            row["last"] = day
    rows = []
    for row in grouped.values():
        regular = row["orders"] >= 3
        lapsed = regular and row["last"] <= lapsed_on
        if who == "regular" and not regular:
            continue
        if who == "lapsed" and not lapsed:
            continue
        row["regular"] = regular
        row["lapsed"] = lapsed
        rows.append(row)
    rows.sort(key=lambda row: (-row["orders"], row["name"]))
    return rows
