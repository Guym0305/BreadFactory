"""Email the bakery and the customer when an order is placed.

Skipped when outbound mail is not configured. A send failure is logged and
does not undo the order.
"""

from __future__ import annotations

import base64
import logging
import smtplib
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from email.utils import formataddr

from sqlalchemy.orm import joinedload

from app.config import Settings, get_settings
from app.database import SessionLocal
from app.i18n import set_lang
from app.models.bakery import Order, OrderItem
from app.services.auth import PLACEHOLDER_EMAIL_SUFFIX
from app.services.google_drive import google_credentials
from app.services.variants import line_title
from app.templating import delivery_label, money, payment_label

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="order-mail")


def order_mail_status() -> str:
    """Human-readable reason mail is on/off (no secrets). For startup logs."""
    settings = get_settings()
    if settings.google_oauth_configured and settings.order_mail_prefer_gmail_api:
        via = "Gmail API (OAuth)"
    elif settings.outbound_mail_enabled:
        via = settings.smtp_host.strip() or "SMTP"
    else:
        via = None

    parts: list[str] = []
    if settings.order_mail_enabled:
        parts.append(f"bakery → {settings.order_notify_email.strip()}")
    if settings.outbound_mail_enabled:
        parts.append("customer confirmations on")
    if parts and via:
        return "on (" + "; ".join(parts) + f") via {via}"
    missing: list[str] = []
    if not settings.outbound_mail_enabled:
        if not settings.google_oauth_configured and not settings.smtp_host.strip():
            missing.append("SMTP_HOST or Google OAuth")
        if not (settings.smtp_from.strip() or settings.smtp_username.strip()):
            missing.append("SMTP_FROM or SMTP_USERNAME")
        if not settings.smtp_password.strip():
            missing.append("SMTP_PASSWORD")
    elif not settings.order_notify_email.strip():
        missing.append("ORDER_NOTIFY_EMAIL (bakery only; customer mail still works)")
    if missing:
        return "off (missing: " + ", ".join(missing) + ")"
    return "off"


def schedule_order_email(order_id: int, *, lang: str = "he") -> None:
    """Queue bakery and customer notices for one saved order."""
    settings = get_settings()
    notify_bakery = settings.order_mail_enabled
    notify_customer = settings.outbound_mail_enabled
    if not notify_bakery and not notify_customer:
        logger.warning("Order email skipped for order id %s: %s", order_id, order_mail_status())
        return
    logger.info(
        "Order email queued for order id %s (bakery=%s customer=%s, %s)",
        order_id,
        notify_bakery,
        notify_customer,
        order_mail_status(),
    )
    _executor.submit(_send_safe, order_id, lang)


def _send_safe(order_id: int, lang: str) -> None:
    try:
        send_order_emails(order_id, lang=lang)
    except Exception:
        logger.exception("Order email failed for order id %s", order_id)


def _load_order(order_id: int) -> Order | None:
    db = SessionLocal()
    try:
        return (
            db.query(Order)
            .options(joinedload(Order.customer), joinedload(Order.items).joinedload(OrderItem.product))
            .filter(Order.id == order_id)
            .one_or_none()
        )
    finally:
        db.close()


def send_order_emails(order_id: int, *, lang: str = "he") -> None:
    settings = get_settings()
    order = _load_order(order_id)
    if order is None:
        logger.warning("Order email skipped: order id %s was not found", order_id)
        return
    order_number = order.order_number
    messages: list[EmailMessage] = []
    if settings.order_mail_enabled:
        messages.append(compose_bakery_order_email(order, settings))
    customer_to = _customer_recipient(order)
    if settings.outbound_mail_enabled and customer_to:
        messages.append(compose_customer_order_email(order, settings, lang=lang, to=customer_to))
    elif settings.outbound_mail_enabled and not customer_to:
        logger.info("Customer order email skipped for %s: no valid recipient", order_number)
    for message in messages:
        _deliver(message, settings)
    if messages:
        logger.info("Order email sent for %s (%s message(s))", order_number, len(messages))


def send_order_email(order_id: int) -> None:
    """Back-compat: bakery notice only."""
    settings = get_settings()
    if not settings.order_mail_enabled:
        return
    order = _load_order(order_id)
    if order is None:
        logger.warning("Order email skipped: order id %s was not found", order_id)
        return
    message = compose_bakery_order_email(order, settings)
    _deliver(message, settings)
    logger.info("Order email sent for %s", order.order_number)


def _customer_recipient(order: Order) -> str | None:
    customer = order.customer
    if customer is None:
        return None
    email = (customer.email or "").strip()
    if not email or email.lower().endswith(PLACEHOLDER_EMAIL_SUFFIX):
        return None
    return email


def _email_envelope(
    settings: Settings,
    *,
    to: str,
    subject: str,
    body: str,
    reply_to: str | None = None,
) -> EmailMessage:
    sender = settings.smtp_from.strip() or settings.smtp_username.strip()
    display = settings.order_mail_from_name.strip() or "Lehem Bahar"
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((display, sender))
    message["To"] = to.strip()
    if reply_to or sender:
        message["Reply-To"] = (reply_to or sender).strip()
    message.set_content(body, charset="utf-8")
    return message


def compose_bakery_order_email(order: Order, settings: Settings) -> EmailMessage:
    set_lang("he")
    customer = order.customer
    lines = ["הזמנה חדשה נכנסה לאתר.", ""]
    lines.append(f"מספר: {order.order_number}")
    lines.append(f"משלוח: {delivery_label(order.delivery_date, 'he')}")
    if customer is not None:
        lines.append(f"לקוח: {customer.full_name}")
        lines.append(f"טלפון: {customer.phone}")
        if (order.alt_phone or "").strip():
            lines.append(f"טלפון נוסף: {order.alt_phone.strip()}")
        lines.append(f"דוא״ל: {customer.email}")
        lines.append(f"כתובת: {customer.address}")
    paid = payment_label(order.payment_method, order.payment_other)
    if paid:
        lines.append(f"תשלום: {paid}")
    if (order.notes or "").strip():
        lines.append(f"הערות: {order.notes.strip()}")
    lines.append("")
    lines.append("מה הוזמן")
    for item in order.items:
        title = line_title(item.product, item.variant, "he")
        line_total = money(item.quantity * item.unit_price)
        lines.append(f"{title} × {item.quantity} — {line_total}")
    lines.append("")
    lines.append(f"סה״כ: {money(order.total_amount)}")
    base = settings.public_base_url.rstrip("/")
    lines.append("")
    lines.append(f"לצפייה: {base}/admin/orders/{order.id}?lang=he")

    sender = settings.smtp_from.strip() or settings.smtp_username.strip()
    return _email_envelope(
        settings,
        to=settings.order_notify_email.strip(),
        subject=f"הזמנה חדשה {order.order_number}",
        body="\n".join(lines),
        reply_to=sender or None,
    )


def compose_customer_order_email(
    order: Order,
    settings: Settings,
    *,
    lang: str,
    to: str,
) -> EmailMessage:
    lang = "he" if lang == "he" else "en"
    set_lang(lang)
    customer = order.customer
    name = customer.full_name if customer is not None else ""
    if lang == "he":
        lines = [f"שלום {name},", "", "קיבלנו את ההזמנה שלך. פרטים:"]
        subject = f"אישור הזמנה {order.order_number} — לחם בהר"
    else:
        lines = [f"Hello {name},", "", "We received your order. Details:"]
        subject = f"Order confirmation {order.order_number} — Lehem Bahar"

    lines.append("")
    lines.append(f"{'מספר הזמנה' if lang == 'he' else 'Order number'}: {order.order_number}")
    lines.append(
        f"{'משלוח' if lang == 'he' else 'Delivery'}: {delivery_label(order.delivery_date, lang)}"
    )
    if customer is not None:
        lines.append(f"{'כתובת' if lang == 'he' else 'Address'}: {customer.address}")
        if (order.alt_phone or "").strip():
            label = "טלפון נוסף" if lang == "he" else "Additional phone"
            lines.append(f"{label}: {order.alt_phone.strip()}")
    paid = payment_label(order.payment_method, order.payment_other)
    if paid:
        lines.append(f"{'תשלום' if lang == 'he' else 'Payment'}: {paid}")
    if (order.notes or "").strip():
        lines.append(f"{'הערות' if lang == 'he' else 'Notes'}: {order.notes.strip()}")
    lines.append("")
    lines.append("מה הוזמן" if lang == "he" else "Your order")
    for item in order.items:
        title = line_title(item.product, item.variant, lang)
        line_total = money(item.quantity * item.unit_price)
        lines.append(f"{title} × {item.quantity} — {line_total}")
    lines.append("")
    lines.append(f"{'סה״כ' if lang == 'he' else 'Total'}: {money(order.total_amount)}")
    base = settings.public_base_url.rstrip("/")
    lines.append("")
    if lang == "he":
        lines.append(f"לצפייה בהזמנות שלך: {base}/orders?lang=he")
        lines.append("")
        lines.append("תודה שבחרתם בלחם בהר.")
    else:
        lines.append(f"View your orders: {base}/orders?lang=en")
        lines.append("")
        lines.append("Thank you for ordering from Lehem Bahar.")

    bakery_inbox = settings.order_notify_email.strip()
    return _email_envelope(
        settings,
        to=to,
        subject=subject,
        body="\n".join(lines),
        reply_to=bakery_inbox or None,
    )


# Back-compat alias for tests
compose_order_email = compose_bakery_order_email


def _deliver(message: EmailMessage, settings: Settings) -> None:
    if settings.google_oauth_configured and settings.order_mail_prefer_gmail_api:
        try:
            _deliver_gmail_api(message)
            logger.info("Order email delivered via Gmail API")
            return
        except Exception as exc:
            logger.warning("Gmail API send failed (%s), trying SMTP", exc.__class__.__name__, exc_info=True)

    host = settings.smtp_host.strip()
    port = settings.smtp_port
    username = settings.smtp_username.strip()
    password = settings.smtp_password.replace(" ", "").strip()
    attempts: list[tuple[str, int]] = [(host, port)]
    if host.lower() == "smtp.gmail.com" and port == 587:
        attempts.append((host, 465))

    last_error: Exception | None = None
    for attempt_host, attempt_port in attempts:
        try:
            _smtp_send(
                attempt_host,
                attempt_port,
                username=username,
                password=password,
                message=message,
            )
            if (attempt_host, attempt_port) != (host, port):
                logger.info("Order email delivered via SMTP port %s", attempt_port)
            return
        except Exception as exc:
            last_error = exc
            logger.warning(
                "SMTP send via %s:%s failed (%s)",
                attempt_host,
                attempt_port,
                exc.__class__.__name__,
            )
    if last_error is not None:
        logger.error(
            "Order SMTP login failed for %s (tried %s). Use a Google App Password for that "
            "account, or re-run scripts/google_oauth_setup.py signed in as the sender and "
            "update GOOGLE_OAUTH_REFRESH_TOKEN (enable Gmail API in the GCP project).",
            username or "(no SMTP_USERNAME)",
            ", ".join(f"{h}:{p}" for h, p in attempts),
        )
        raise last_error


def _deliver_gmail_api(message: EmailMessage) -> None:
    from googleapiclient.discovery import build

    service = build(
        "gmail",
        "v1",
        credentials=google_credentials(gmail_send=True),
        cache_discovery=False,
    )
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    service.users().messages().send(userId="me", body={"raw": raw}).execute()


def _smtp_send(
    host: str,
    port: int,
    *,
    username: str,
    password: str,
    message: EmailMessage,
    timeout: int = 30,
) -> None:
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=timeout) as smtp:
            if username:
                smtp.login(username, password)
            smtp.send_message(message)
        return

    with smtplib.SMTP(host, port, timeout=timeout) as smtp:
        smtp.ehlo()
        if port != 25:
            smtp.starttls()
            smtp.ehlo()
        if username:
            smtp.login(username, password)
        smtp.send_message(message)