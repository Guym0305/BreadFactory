import secrets

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models.bakery import Customer, Order, OrderItem, OrderStatus, User
from app.schemas.order import CheckoutIn, OrderCreated
from app.i18n import t
from app.services.auth import assert_customer_credentials_available
from app.services.errors import CheckoutError
from app.services.cart import lines_from_form
from app.services.orders import serialize_order
from app.services.places import registration_address
from app.services.slots import assert_cart_fits, delivery_datetime
from app.services.variants import clean_variant


def parse_checkout(data: dict) -> CheckoutIn:
    try:
        return CheckoutIn.model_validate(data)
    except ValidationError as exc:
        raise CheckoutError(_validation_message(exc)) from exc


def checkout_from_form(form) -> CheckoutIn:
    lines = [
        {"product_id": product_id, "quantity": quantity, "variant": variant or None}
        for (product_id, variant), quantity in lines_from_form(form).items()
    ]

    fulfillment = str(form.get("fulfillment") or "").strip()
    if fulfillment:
        address = registration_address(
            fulfillment,
            str(form.get("delivery_city") or ""),
            str(form.get("pickup_point") or ""),
            str(form.get("street_address") or ""),
        )
    elif str(form.get("address") or "").strip():
        address = str(form.get("address") or "")
    else:
        raise CheckoutError(t("choose_fulfillment"))

    return parse_checkout(
        {
            "full_name": form.get("full_name", ""),
            "phone": form.get("phone", ""),
            "email": form.get("email", ""),
            "address": address,
            "alt_phone": form.get("alt_phone", "") if fulfillment == "delivery" else "",
            "notes": form.get("notes", ""),
            "payment_method": form.get("payment_method", ""),
            "payment_other": form.get("payment_other", ""),
            "delivery_date": form.get("delivery_date", ""),
            "lines": lines,
        }
    )


def create_checkout(db: Session, data: CheckoutIn, user: User | None = None) -> Order:
    chosen = _priced_lines(db, data)
    totals: dict[int, int] = {}
    for product, quantity, _variant in chosen:
        totals[product.id] = totals.get(product.id, 0) + quantity
    assert_cart_fits(db, data.delivery_date, totals)

    if user is not None:
        customer = db.query(Customer).filter(Customer.id == user.customer_id).one_or_none()
        if customer is None:
            raise CheckoutError(t("login_required"), 401)
        assert_customer_credentials_available(
            db,
            phone=data.phone,
            email=data.email,
            exclude_customer_id=customer.id,
        )
        customer.full_name = data.full_name
        customer.phone = data.phone
        customer.email = data.email
        customer.address = data.address
    else:
        assert_customer_credentials_available(db, phone=data.phone, email=data.email)
        customer = Customer(
            full_name=data.full_name,
            phone=data.phone,
            email=data.email,
            address=data.address,
            is_guest=True,
        )
        db.add(customer)
        db.flush()

    total = round(sum(product.price * quantity for product, quantity, _variant in chosen), 2)
    order = Order(
        customer_id=customer.id,
        order_number=_order_number(db, data.delivery_date),
        status=OrderStatus.PAID,
        delivery_date=delivery_datetime(data.delivery_date),
        total_amount=total,
        notes=data.notes,
        payment_method=data.payment_method,
        payment_other=data.payment_other,
        payment_url=None,
        alt_phone=data.alt_phone,
    )
    db.add(order)
    db.flush()
    for product, quantity, variant in chosen:
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=quantity,
                unit_price=round(product.price, 2),
                variant=variant,
            )
        )
    db.commit()
    db.refresh(order)
    db.refresh(customer)
    from app.i18n import get_lang
    from app.services.delivery_doc_backup import schedule_delivery_doc_sync
    from app.services.order_mail import schedule_order_email

    schedule_delivery_doc_sync(order.delivery_date)
    schedule_order_email(order.id, lang=get_lang())
    return order


def created_payload(order: Order) -> OrderCreated:
    body = serialize_order(order).model_dump()
    body["payment_url"] = ""
    return OrderCreated.model_validate(body)


def _priced_lines(db: Session, data: CheckoutIn):
    from app.models.bakery import Product

    product_ids = [line.product_id for line in data.lines]
    products = {
        product.id: product
        for product in db.query(Product).filter(Product.id.in_(product_ids), Product.is_active.is_(True))
    }
    chosen = []
    for line in data.lines:
        product = products.get(line.product_id)
        if product is None:
            raise CheckoutError(t("unavailable"))
        chosen.append((product, line.quantity, clean_variant(product, line.variant)))
    return chosen


def _order_number(db: Session, day) -> str:
    prefix = f"BAKE-{day.strftime('%Y%m%d')}-"
    for _ in range(8):
        candidate = f"{prefix}{secrets.randbelow(900) + 100}"
        exists = db.query(Order.id).filter(Order.order_number == candidate).first()
        if exists is None:
            return candidate
    raise CheckoutError(t("order_number"), 503)


def _validation_message(exc: ValidationError) -> str:
    error = exc.errors()[0]
    message = str(error.get("msg", "Check the order and try again."))
    prefix = "Value error, "
    if message.startswith(prefix):
        message = message[len(prefix) :]
    return message
