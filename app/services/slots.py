from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.i18n import t
from app.models.bakery import BakerySetting, Order, OrderItem, OrderStatus, Product, utcnow
from app.services.cart import MAX_LINE
from app.services.errors import CheckoutError

BAKERY_TZ = ZoneInfo("Asia/Jerusalem")
# Israeli week opens on Sunday and closes on Saturday.
# Orders for this Friday close on Wednesday at 20:00. Delivery is Friday.
WEDNESDAY = 2
THURSDAY = 3
FRIDAY = 4
ORDER_CUTOFF = time(20, 0)
MISSED_NOTICE_UNTIL = time(18, 0)
ORDER_CUTOFF_LABEL = "20:00"
DELIVERY_WINDOW = "11:00–13:00"
WEEKDAYS = {
    "en": (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ),
    "he": (
        "יום שני",
        "יום שלישי",
        "יום רביעי",
        "יום חמישי",
        "יום שישי",
        "שבת",
        "יום ראשון",
    ),
}
MONTHS = {
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
    "he": (
        "ינואר",
        "פברואר",
        "מרץ",
        "אפריל",
        "מאי",
        "יוני",
        "יולי",
        "אוגוסט",
        "ספטמבר",
        "אוקטובר",
        "נובמבר",
        "דצמבר",
    ),
}


class DeliverySlot:
    def __init__(self, day: date, remaining: int, capacity: int, lang: str = "en", order_by: date | None = None):
        names = WEEKDAYS.get(lang, WEEKDAYS["en"])
        months = MONTHS.get(lang, MONTHS["en"])
        self.date = day
        self.weekday = names[day.weekday()]
        self.day = day.day
        self.month = months[day.month - 1]
        self.window = DELIVERY_WINDOW
        self.remaining = remaining
        self.capacity = capacity
        deadline = order_by or day
        self.order_by = deadline
        self.order_weekday = names[deadline.weekday()]
        self.order_day = deadline.day
        self.order_month = months[deadline.month - 1]
        self.order_cutoff = ORDER_CUTOFF_LABEL

    @property
    def available(self) -> bool:
        return self.remaining > 0

    @property
    def label(self) -> str:
        return f"{self.weekday}, {self.day} {self.month}"


def bakery_now() -> datetime:
    return datetime.now(BAKERY_TZ)


def _as_bakery_time(now: datetime | None) -> datetime:
    current = now or bakery_now()
    if current.tzinfo is None:
        return current.replace(tzinfo=BAKERY_TZ)
    return current.astimezone(BAKERY_TZ)


def delivery_datetime(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 8, 0, 0)


def week_sunday(day: date) -> date:
    """Sunday that opens the Israeli week containing this date."""
    return day - timedelta(days=(day.weekday() - 6) % 7)


def coming_cycle(now: datetime | None = None) -> tuple[date, date]:
    """Wednesday 20:00 order deadline and Friday delivery for the open week.

    From Wednesday at 20:00 through Saturday, this Friday is closed, so the
    coming delivery is Friday of the following week.
    """
    current = _as_bakery_time(now)
    sunday = week_sunday(current.date())
    weekday = current.weekday()
    past_cutoff = weekday == WEDNESDAY and current.time() >= ORDER_CUTOFF
    if past_cutoff or weekday in (THURSDAY, THURSDAY + 1, THURSDAY + 2):
        sunday += timedelta(days=7)
    return sunday + timedelta(days=3), sunday + timedelta(days=5)


def this_weeks_friday(now: datetime | None = None) -> date:
    current = _as_bakery_time(now)
    return week_sunday(current.date()) + timedelta(days=5)


def ordering_closed(now: datetime | None = None) -> bool:
    """True from Wednesday at 20:00, once this Friday can no longer be ordered."""
    _, coming = coming_cycle(now)
    return coming != this_weeks_friday(now)


def missed_deadline_notice(now: datetime | None = None) -> bool:
    """The 'this Friday has passed' note, from Wednesday 20:00 until Friday 18:00."""
    current = _as_bakery_time(now)
    weekday = current.weekday()
    clock = current.time()
    if weekday == WEDNESDAY and clock >= ORDER_CUTOFF:
        return True
    if weekday == THURSDAY:
        return True
    return weekday == FRIDAY and clock < MISSED_NOTICE_UNTIL


def cycle_for(week: str, now: datetime | None = None) -> tuple[date, date]:
    order_by, delivery = coming_cycle(now)
    if week == "next":
        return order_by + timedelta(days=7), delivery + timedelta(days=7)
    return order_by, delivery


def week_choice_for(day: date | None, now: datetime | None = None) -> str:
    if day is None:
        return "coming"
    _, coming = coming_cycle(now)
    return "next" if day != coming else "coming"


def _reservation_rows(db: Session, days: list[date]):
    if not days:
        return []
    settings = get_settings()
    start = datetime.combine(min(days), time.min)
    end = datetime.combine(max(days) + timedelta(days=1), time.min)
    cutoff = utcnow() - timedelta(minutes=settings.payment_hold_minutes)
    rows = (
        db.query(
            Order.delivery_date,
            Order.status,
            Order.created_at,
            OrderItem.product_id,
            OrderItem.quantity,
            Product.counts_toward_capacity,
        )
        .join(OrderItem, OrderItem.order_id == Order.id)
        .join(Product, Product.id == OrderItem.product_id)
        .filter(Order.delivery_date >= start, Order.delivery_date < end)
        .filter(
            Order.status.in_(
                [OrderStatus.PENDING_PAYMENT, OrderStatus.PAID, OrderStatus.DELIVERED]
            )
        )
        .all()
    )
    kept = []
    for delivery_date, status, created_at, product_id, quantity, counts in rows:
        day = delivery_date.date()
        if day not in days:
            continue
        if status == OrderStatus.PENDING_PAYMENT and created_at is not None and created_at < cutoff:
            continue
        kept.append((day, product_id, quantity, bool(counts)))
    return kept


def reserved_quantities(db: Session, days: list[date]) -> dict[date, int]:
    totals = {day: 0 for day in days}
    for day, _product_id, quantity, counts in _reservation_rows(db, days):
        if counts:
            totals[day] += quantity
    return totals


def reserved_product_quantities(db: Session, day: date) -> dict[int, int]:
    totals: dict[int, int] = {}
    for _day, product_id, quantity, _counts in _reservation_rows(db, [day]):
        totals[product_id] = totals.get(product_id, 0) + quantity
    return totals


def max_units_for_product(
    db: Session,
    day: date,
    product: Product,
    cart_quantities: dict[int, int],
    *,
    products_by_id: dict[int, Product] | None = None,
) -> int:
    """Maximum total units of this product allowed in the cart for one delivery."""
    by_id = products_by_id or {product.id: product}
    slot = find_slot(db, day)
    cap = MAX_LINE
    if product.delivery_limit is not None:
        taken = reserved_product_quantities(db, day)
        cap = min(cap, max(product.delivery_limit - taken.get(product.id, 0), 0))
    if product.counts_toward_capacity and slot is not None:
        cart_counted = sum(
            qty
            for pid, qty in cart_quantities.items()
            if (row := by_id.get(pid)) is not None and row.counts_toward_capacity
        )
        current = cart_quantities.get(product.id, 0)
        bake_cap = max(slot.remaining - (cart_counted - current), 0)
        cap = min(cap, bake_cap)
    return max(cap, 0)


def assert_cart_fits(db: Session, day: date | None, quantities: dict[int, int]) -> DeliverySlot:
    """Check a basket against the general bake limit and each product limit."""
    slot = find_slot(db, day)
    if not quantities:
        return slot
    products = {
        product.id: product
        for product in db.query(Product).filter(
            Product.id.in_(list(quantities)),
            Product.is_active.is_(True),
        )
    }
    if set(quantities) - set(products):
        raise CheckoutError(t("unavailable"))
    counted = 0
    for product_id, quantity in quantities.items():
        product = products[product_id]
        if product.counts_toward_capacity:
            counted += quantity
        allowed = max_units_for_product(db, slot.date, product, quantities, products_by_id=products)
        if quantity > allowed:
            if allowed <= 0:
                if product.counts_toward_capacity and slot.remaining <= 0:
                    raise CheckoutError(t("fully_booked"))
                raise CheckoutError(t("product_sold_out"))
            if allowed == 1:
                raise CheckoutError(t("product_one_left"))
            raise CheckoutError(t("product_n_left", n=allowed))
    if counted > slot.remaining:
        if slot.remaining <= 0:
            raise CheckoutError(t("fully_booked"))
        if slot.remaining == 1:
            raise CheckoutError(t("one_left"))
        raise CheckoutError(t("n_left", n=slot.remaining))
    return slot


DEFAULT_REPORT_AGING_WEEKS = 8


def _bakery_settings_row(db: Session) -> BakerySetting:
    row = db.query(BakerySetting).filter(BakerySetting.id == 1).one_or_none()
    if row is None:
        row = BakerySetting(id=1)
        db.add(row)
        db.flush()
    return row


def bake_capacity(db: Session) -> int:
    """Weekly loaf cap. An admin value replaces the SLOT_CAPACITY default."""
    row = db.query(BakerySetting).filter(BakerySetting.id == 1).one_or_none()
    if row is not None and row.slot_capacity is not None:
        return row.slot_capacity
    return get_settings().slot_capacity


def report_aging_weeks(db: Session) -> int:
    """How many weeks before the open delivery to include in report date pickers."""
    row = db.query(BakerySetting).filter(BakerySetting.id == 1).one_or_none()
    if row is not None and row.report_aging_weeks is not None:
        return row.report_aging_weeks
    return DEFAULT_REPORT_AGING_WEEKS


def set_bake_capacity(db: Session, raw: str) -> int:
    try:
        amount = int(str(raw).strip())
    except ValueError as exc:
        raise CheckoutError(t("admin_bad_capacity")) from exc
    if amount < 0 or amount > 999:
        raise CheckoutError(t("admin_bad_capacity"))
    row = _bakery_settings_row(db)
    row.slot_capacity = amount
    db.commit()
    return amount


def set_report_aging_weeks(db: Session, raw: str) -> int:
    try:
        weeks = int(str(raw).strip())
    except ValueError as exc:
        raise CheckoutError(t("admin_bad_aging")) from exc
    if weeks < 0 or weeks > 260:
        raise CheckoutError(t("admin_bad_aging"))
    row = _bakery_settings_row(db)
    row.report_aging_weeks = weeks
    db.commit()
    return weeks


def list_slots(db: Session, now: datetime | None = None, lang: str = "en", week: str = "coming") -> list[DeliverySlot]:
    order_by, delivery = cycle_for(week, now)
    reserved = reserved_quantities(db, [delivery])
    capacity = bake_capacity(db)
    remaining = max(capacity - reserved.get(delivery, 0), 0)
    return [DeliverySlot(delivery, remaining, capacity, lang, order_by)]


def find_slot(db: Session, day: date | None) -> DeliverySlot:
    if day is None:
        raise CheckoutError(t("choose_morning"))
    now = bakery_now()
    for slot in list_slots(db, now, week="coming"):
        if slot.date == day:
            return slot
    raise CheckoutError(t("choose_morning"))


def require_slot(db: Session, day: date) -> DeliverySlot:
    slot = find_slot(db, day)
    if not slot.available:
        raise CheckoutError(t("fully_booked"))
    return slot
