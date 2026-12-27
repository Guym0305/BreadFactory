from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.i18n import get_lang, t
from app.models.bakery import Customer, Order, OrderItem, OrderStatus, Product, User
from app.seed import sort_catalog
from app.services.auth import hash_password
from app.services.errors import CheckoutError
from app.services.product_pictures import normalize_product_image_url
from app.services.places import DELIVERY_CITIES, address_form_fields
from app.services.slots import cycle_for, report_aging_weeks
from app.services.variants import clean_variant, line_title


EDITABLE_ORDER_STATUSES = {
    OrderStatus.PENDING_PAYMENT.value,
    OrderStatus.PAID.value,
    OrderStatus.CANCELLED.value,
    OrderStatus.DELIVERED.value,
}


def list_orders(db: Session, *, delivery: date | None = None, limit: int = 100) -> list[Order]:
    query = (
        db.query(Order)
        .options(joinedload(Order.customer), joinedload(Order.items).joinedload(OrderItem.product))
        .order_by(Order.delivery_date.desc(), Order.id.desc())
    )
    if delivery is not None:
        start = datetime.combine(delivery, time.min)
        end = datetime.combine(delivery + timedelta(days=1), time.min)
        query = query.filter(Order.delivery_date >= start, Order.delivery_date < end)
    return query.limit(limit).all()


def get_admin_order(db: Session, order_id: int) -> Order:
    order = (
        db.query(Order)
        .options(joinedload(Order.customer), joinedload(Order.items).joinedload(OrderItem.product))
        .filter(Order.id == order_id)
        .one_or_none()
    )
    if order is None:
        raise CheckoutError(t("order_not_found"), status_code=404)
    return order


def _parse_money(raw: str) -> float:
    try:
        amount = float(raw)
    except ValueError as exc:
        raise CheckoutError(t("admin_bad_price")) from exc
    if amount < 0 or amount > 10_000:
        raise CheckoutError(t("admin_bad_price"))
    return amount


def _parse_quantity(raw: str) -> int:
    try:
        quantity = int(str(raw).strip())
    except ValueError as exc:
        raise CheckoutError(t("whole_number")) from exc
    if quantity < 1 or quantity > 99:
        raise CheckoutError(t("whole_number"))
    return quantity


def _apply_order_lines(db: Session, order: Order, lines: list[dict[str, Any]]) -> None:
    """Replace order items from admin form rows and refresh total_amount."""
    existing = {item.id: item for item in order.items}
    keep_ids: set[int] = set()
    total = 0.0
    for row in lines:
        if row.get("remove"):
            continue
        product_id = int(row["product_id"])
        product = db.query(Product).filter(Product.id == product_id).one_or_none()
        if product is None:
            raise CheckoutError(t("choose_from_bake"))
        quantity = _parse_quantity(str(row["quantity"]))
        unit_price = _parse_money(str(row["unit_price"]))
        item_id = row.get("id")
        if item_id:
            item = existing.get(int(item_id))
            if item is None or item.order_id != order.id:
                raise CheckoutError(t("admin_bad_line"))
            item.product_id = product_id
            item.quantity = quantity
            item.unit_price = unit_price
            if row.get("set_variant"):
                item.variant = clean_variant(product, row.get("variant"))
            keep_ids.add(item.id)
        else:
            item = OrderItem(
                order_id=order.id,
                product_id=product_id,
                quantity=quantity,
                unit_price=unit_price,
                variant=clean_variant(product, row.get("variant")),
            )
            db.add(item)
            db.flush()
            keep_ids.add(item.id)
        total += quantity * unit_price
    if not keep_ids or total <= 0:
        raise CheckoutError(t("choose_loaf"))
    for item_id, item in existing.items():
        if item_id not in keep_ids:
            db.delete(item)
    order.total_amount = round(total, 2)


def update_order(
    db: Session,
    order_id: int,
    *,
    status: str,
    notes: str,
    payment_method: str,
    payment_other: str,
    lines: list[dict[str, Any]] | None = None,
) -> Order:
    order = get_admin_order(db, order_id)
    cleaned_status = status.strip().upper()
    if cleaned_status not in EDITABLE_ORDER_STATUSES:
        raise CheckoutError(t("admin_bad_status"))
    order.status = OrderStatus(cleaned_status)
    order.notes = notes.strip() or None
    method = payment_method.strip().lower()
    order.payment_method = method or None
    other = payment_other.strip()
    if method == "other":
        if not other:
            raise CheckoutError(t("enter_payment_other"))
        if len(other) > 120:
            raise CheckoutError(t("payment_other_long"))
        order.payment_other = other
    else:
        order.payment_other = None
    if lines is not None:
        _apply_order_lines(db, order, lines)
    db.commit()
    from app.services.delivery_doc_backup import schedule_delivery_doc_sync

    schedule_delivery_doc_sync(order.delivery_date)
    return get_admin_order(db, order.id)


def list_products(db: Session) -> list[Product]:
    return sort_catalog(db.query(Product).filter(Product.is_removed.is_(False)).all())


def get_admin_product(db: Session, product_id: int) -> Product:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.is_removed.is_(False))
        .one_or_none()
    )
    if product is None:
        raise CheckoutError(t("admin_product_missing"), status_code=404)
    return product


def _cleaned_product_fields(
    *,
    name_en: str,
    name_he: str,
    description_en: str,
    description_he: str,
    ingredients_en: str,
    ingredients_he: str,
    price: str,
    image_url: str,
    is_active: bool,
    delivery_limit: str = "",
    counts_toward_capacity: bool = True,
    is_frozen: bool = False,
    is_chilled: bool = False,
) -> dict[str, Any]:
    cleaned_en = name_en.strip()
    cleaned_he = name_he.strip()
    if not cleaned_en and not cleaned_he:
        raise CheckoutError(t("admin_product_name"))
    try:
        amount = float(price)
    except ValueError as exc:
        raise CheckoutError(t("admin_bad_price")) from exc
    if amount < 0 or amount > 10_000:
        raise CheckoutError(t("admin_bad_price"))
    limit_text = str(delivery_limit).strip()
    if limit_text == "":
        limit = None
    else:
        try:
            limit = int(limit_text)
        except ValueError as exc:
            raise CheckoutError(t("admin_bad_limit")) from exc
        if limit < 0 or limit > 999:
            raise CheckoutError(t("admin_bad_limit"))
    description_en_clean = description_en.strip() or None
    description_he_clean = description_he.strip() or None
    ingredients_en_clean = ingredients_en.strip() or None
    ingredients_he_clean = ingredients_he.strip() or None
    return {
        "name_en": cleaned_en or None,
        "name_he": cleaned_he or None,
        "name": cleaned_en or cleaned_he,
        "description_en": description_en_clean,
        "description_he": description_he_clean,
        "description": description_en_clean or description_he_clean,
        "ingredients_en": ingredients_en_clean,
        "ingredients_he": ingredients_he_clean,
        "ingredients": ingredients_en_clean or ingredients_he_clean,
        "price": amount,
        "image_url": normalize_product_image_url(image_url),
        "is_active": is_active,
        "delivery_limit": limit,
        "counts_toward_capacity": counts_toward_capacity,
        "is_frozen": is_frozen,
        "is_chilled": is_chilled,
    }


def update_product(db: Session, product_id: int, **fields: Any) -> Product:
    product = get_admin_product(db, product_id)
    for key, value in _cleaned_product_fields(**fields).items():
        setattr(product, key, value)
    db.commit()
    db.refresh(product)
    return product


def reorder_products(db: Session, product_ids: list[int]) -> None:
    """Save the shop order. Every visible product must appear exactly once."""
    products = db.query(Product).filter(Product.is_removed.is_(False)).all()
    by_id = {product.id: product for product in products}
    if len(product_ids) != len(by_id) or set(product_ids) != set(by_id):
        raise CheckoutError(t("admin_bad_product_order"))
    for index, product_id in enumerate(product_ids):
        by_id[product_id].sort_order = index
    db.commit()


def create_product(db: Session, **fields: Any) -> Product:
    product = Product(**_cleaned_product_fields(**fields), is_removed=False)
    current = db.query(func.max(Product.sort_order)).scalar()
    product.sort_order = 0 if current is None else int(current) + 1
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def remove_product(db: Session, product_id: int) -> str:
    """Hide a product from the shop and the admin list. Past orders keep its name."""
    product = get_admin_product(db, product_id)
    label = product.name_he or product.name_en or product.name
    product.is_removed = True
    product.is_active = False
    db.commit()
    return label


def list_users(db: Session) -> list[User]:
    return (
        db.query(User)
        .options(joinedload(User.customer))
        .order_by(User.is_admin.desc(), User.username)
        .all()
    )


def _get_user(db: Session, user_id: int) -> User:
    user = db.query(User).options(joinedload(User.customer)).filter(User.id == user_id).one_or_none()
    if user is None:
        raise CheckoutError(t("admin_user_missing"), status_code=404)
    return user


def _admin_count(db: Session) -> int:
    return db.query(User).filter(User.is_admin.is_(True)).count()


def reset_user_password(db: Session, user_id: int, password: str) -> User:
    user = _get_user(db, user_id)
    if user.is_guest:
        raise CheckoutError(t("admin_guest_password"))
    if len(password) < 6 or len(password) > 100:
        raise CheckoutError(t("password_invalid"))
    user.password_hash = hash_password(password)
    db.commit()
    db.refresh(user)
    return user


def set_user_admin(db: Session, user_id: int, *, make_admin: bool, actor: User) -> User:
    user = _get_user(db, user_id)
    if user.is_guest and make_admin:
        raise CheckoutError(t("admin_guest_admin"))
    if user.is_admin and not make_admin:
        if user.id == actor.id:
            raise CheckoutError(t("admin_cannot_demote_self"))
        if _admin_count(db) <= 1:
            raise CheckoutError(t("admin_last_admin"))
    user.is_admin = make_admin
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int, *, actor: User) -> str:
    user = _get_user(db, user_id)
    if user.id == actor.id:
        raise CheckoutError(t("admin_cannot_delete_self"))
    if user.is_admin and _admin_count(db) <= 1:
        raise CheckoutError(t("admin_last_admin"))
    username = user.username
    customer = user.customer
    customer_id = user.customer_id
    db.delete(user)
    db.flush()
    if customer_id is not None:
        order_count = db.query(Order.id).filter(Order.customer_id == customer_id).count()
        if order_count == 0 and customer is not None:
            db.delete(customer)
    db.commit()
    return username


def delivery_orders(db: Session, delivery: date) -> list[Order]:
    return list_orders(db, delivery=delivery, limit=500)


def delivery_orders_for_days(db: Session, days: list[date]) -> list[Order]:
    if not days:
        return []
    if len(days) == 1:
        return delivery_orders(db, days[0])
    by_id: dict[int, Order] = {}
    for day in days:
        for order in delivery_orders(db, day):
            by_id[order.id] = order
    return list(by_id.values())


# Route order for the printed Friday sheet. Pickup points fold into the same town.
_PRINT_CITY_IDS = (
    "mevaseret-zion",
    "beit-nekofa",
    "kiryat-anavim",
    "har-adar",
    "maale-hahamisha",
    "yad-hashmona",
    "neve-ilan",
    "shoresh",
    "shoeva",
)
_CITY_RANK = {city_id: index for index, city_id in enumerate(_PRINT_CITY_IDS)}
_CITY_BY_ID = {place.id: place for place in DELIVERY_CITIES}
_PICKUP_TO_CITY = {
    "mevaseret-harotem": "mevaseret-zion",
    "kiryat-anavim-pickup": "kiryat-anavim",
    "neve-ilan-etz-harimon": "neve-ilan",
    "yehuda-winery": "shoresh",
}
_OTHER_CITY = "other"


def _sheet_city(address: str) -> str:
    fields = address_form_fields(address or "")
    if fields.get("fulfillment") == "pickup":
        return _PICKUP_TO_CITY.get(fields.get("pickup_point") or "", _OTHER_CITY)
    city_id = fields.get("delivery_city") or ""
    if city_id in _CITY_RANK:
        return city_id
    return _OTHER_CITY


def _sheet_address(address: str) -> str:
    text = (address or "").strip()
    if not text or text == "-":
        return "—"
    fields = address_form_fields(text)
    if fields.get("fulfillment") == "delivery":
        return fields.get("street_address") or text
    for marker in ("איסוף עצמי · ", "Pickup · "):
        if text.startswith(marker):
            return text[len(marker) :] or text
    return text


def _keep_rank(product: Product | None) -> int:
    """Frozen first, then refrigerated, then everything else."""
    if product is not None and product.is_frozen:
        return 0
    if product is not None and product.is_chilled:
        return 1
    return 2


def _needs_cold(product: Product | None) -> bool:
    return product is not None and (bool(product.is_frozen) or bool(product.is_chilled))


def _sheet_items(order: Order, lang: str) -> list[OrderItem]:
    def sort_key(item: OrderItem) -> tuple:
        product = item.product
        if product is None:
            name = ""
        elif lang == "he":
            name = product.name_he or product.name_en or product.name or ""
        else:
            name = product.name_en or product.name_he or product.name or ""
        return (_keep_rank(product), name, item.id or 0)

    return sorted(list(order.items or []), key=sort_key)


def delivery_sheet(orders: list[Order], lang: str | None = None) -> list[dict[str, Any]]:
    """Orders for one Friday, by town, then customer. Frozen lines come first."""
    chosen = lang or get_lang()
    buckets: dict[str, list[dict[str, Any]]] = {}
    for order in orders:
        status = getattr(order.status, "value", order.status)
        if status == OrderStatus.CANCELLED.value:
            continue
        customer = order.customer
        city_id = _sheet_city(customer.address if customer is not None else "")
        lines = _sheet_items(order, chosen)
        buckets.setdefault(city_id, []).append(
            {
                "order": order,
                "lines": lines,
                "cold": [item for item in lines if _needs_cold(item.product)],
                "name": (customer.full_name if customer is not None else "") or "—",
                "phone": (customer.phone if customer is not None else "") or "—",
                "alt_phone": (order.alt_phone or "").strip(),
                "address": _sheet_address(customer.address if customer is not None else ""),
            }
        )

    groups: list[dict[str, Any]] = []
    extra = [city_id for city_id in buckets if city_id not in _CITY_RANK]
    for city_id in list(_PRINT_CITY_IDS) + extra:
        rows = buckets.get(city_id)
        if not rows:
            continue
        rows.sort(key=lambda row: (row["name"].casefold(), row["order"].id or 0))
        place = _CITY_BY_ID.get(city_id)
        if place is None:
            label = "אחר" if chosen == "he" else "Other"
        else:
            label = place.label(chosen)
        groups.append({"city": label, "rows": rows})
    return groups


def packing_totals(orders: list[Order], lang: str | None = None) -> list[dict[str, Any]]:
    """Pieces to pack for one Friday. Frozen products come first."""
    chosen = lang or get_lang()
    totals: dict[tuple[int, str], dict[str, Any]] = {}
    for order in orders:
        status = getattr(order.status, "value", order.status)
        if status == OrderStatus.CANCELLED.value:
            continue
        for item in list(order.items or []):
            product = item.product
            variant = item.variant or ""
            key = (product.id if product is not None else 0, variant)
            row = totals.get(key)
            if row is None:
                row = {
                    "name": line_title(product, item.variant, chosen),
                    "quantity": 0,
                    "frozen": bool(product is not None and product.is_frozen),
                    "chilled": bool(product is not None and product.is_chilled and not product.is_frozen),
                    "rank": product.sort_order if product is not None else 10_000,
                    "variant": variant,
                }
                totals[key] = row
            row["quantity"] += int(item.quantity or 0)
    rows = [row for row in totals.values() if row["quantity"]]
    rows.sort(key=lambda row: ((0 if row["frozen"] else 1 if row["chilled"] else 2), row["rank"], row["variant"], row["name"]))
    return rows


def bake_groups(totals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Split the bake totals into room temperature, chilled, and frozen."""
    groups = (
        ("room", [row for row in totals if not row["frozen"] and not row["chilled"]]),
        ("chilled", [row for row in totals if row["chilled"]]),
        ("frozen", [row for row in totals if row["frozen"]]),
    )
    return [{"kind": kind, "rows": rows} for kind, rows in groups if rows]


def bag_groups(orders: list[Order], lang: str | None = None) -> list[dict[str, Any]]:
    """One bag per order, grouped by the delivery route, split by storage."""
    groups = delivery_sheet(orders, lang)
    for group in groups:
        for row in group["rows"]:
            lines = row["lines"]
            row["room"] = [item for item in lines if not _needs_cold(item.product)]
            row["chilled"] = [
                item for item in lines if item.product is not None and item.product.is_chilled and not item.product.is_frozen
            ]
            row["frozen"] = [item for item in lines if item.product is not None and item.product.is_frozen]
            row["packed"] = bool(row["order"].bags_packed)
            row["notes"] = (row["order"].notes or "").strip()
    return groups


def delivery_run(orders: list[Order], lang: str | None = None) -> list[dict[str, Any]]:
    """Delivery stops in the printed route order, with chilled and frozen counts."""
    groups = delivery_sheet(orders, lang)
    for group in groups:
        for row in group["rows"]:
            lines = row["lines"]
            row["chilled"] = [
                item
                for item in lines
                if item.product is not None and item.product.is_chilled and not item.product.is_frozen
            ]
            row["frozen"] = [item for item in lines if item.product is not None and item.product.is_frozen]
            row["done"] = bool(row["order"].delivery_done)
            row["notes"] = (row["order"].notes or "").strip()
            fields = address_form_fields(row["order"].customer.address if row["order"].customer is not None else "")
            row["pickup"] = fields.get("fulfillment") == "pickup"
    return groups


def set_work_flag(db: Session, order_id: int, field: str, value: bool) -> Order:
    if field not in {"bags_packed", "delivery_done"}:
        raise CheckoutError(t("order_not_found"), status_code=404)
    order = get_admin_order(db, order_id)
    setattr(order, field, value)
    db.commit()
    return order


def delivery_dates(db: Session) -> list[date]:
    """Open delivery Friday plus non-cancelled order dates within the report aging window."""
    coming = cycle_for("coming")[1]
    oldest = coming - timedelta(weeks=report_aging_weeks(db))
    days: set[date] = {coming}
    rows = (
        db.query(Order.delivery_date)
        .filter(Order.status != OrderStatus.CANCELLED)
        .distinct()
        .all()
    )
    for (value,) in rows:
        day = value.date() if isinstance(value, datetime) else value
        if day >= oldest:
            days.add(day)
    return sorted(days)


def product_label(product: Product | None, lang: str) -> str:
    if product is None:
        return "—"
    if lang == "he":
        return product.name_he or product.name_en or product.name
    return product.name_en or product.name_he or product.name


def cold_short_name(product: Product | None, lang: str | None = None) -> str:
    """Short delivery-list name for a chilled or frozen product, at most two words."""
    chosen = lang or get_lang()
    if product is None:
        return "—"
    blob = " ".join(part for part in (product.name_he, product.name_en, product.name) if part).casefold()
    if "פיצה" in blob or "pizza" in blob:
        return "פיצה" if chosen == "he" else "Pizza"
    if "חאצפורי" in blob or "חצאפורי" in blob or "khachapuri" in blob:
        return "חאצפורי" if chosen == "he" else "Khachapuri"
    if "גזר" in blob or "carrot" in blob:
        return "עוגת גזר" if chosen == "he" else "Carrot cake"
    words = product_label(product, chosen).replace("-", " ").split()
    return " ".join(words[:2]) if words else product_label(product, chosen)
