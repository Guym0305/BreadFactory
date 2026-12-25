"""Email the bakery when a customer places an order.

Skipped when ORDER_NOTIFY_EMAIL or SMTP is unset. A send failure is logged
and does not undo the order.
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
from app.services.google_drive import google_credentials
from app.i18n import set_lang
from app.models.bakery import Order, OrderItem
from app.services.variants import line_title
from app.templating import delivery_label, money, payment_label

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="order-mail")


def order_mail_status() -> str:
    """Human-readable reason mail is on/off (no secrets). For startup logs."""
    settings = get_settings()
    if settings.order_mail_enabled:
        if settings.google_oauth_configured and settings.order_mail_prefer_gmail_api:
            via = "Gmail API (OAuth)"
        else:
            via = settings.smtp_host.strip() or "SMTP"
        return f"on → {settings.order_notify_email.strip()} via {via}"
    missing: list[str] = []
    if not settings.order_notify_email.strip():
        missing.append("ORDER_NOTIFY_EMAIL")
    if not settings.google_oauth_configured and not settings.smtp_host.strip():
        missing.append("SMTP_HOST or Google OAuth")
    if not (settings.smtp_from.strip() or settings.smtp_username.strip()):
        missing.append("SMTP_FROM or SMTP_USERNAME")
    if not settings.smtp_password.strip():
        missing.append("SMTP_PASSWORD")
    if missing:
        return "off (missing: " + ", ".join(missing) + ")"
    return "off"


def schedule_order_email(order_id: int) -> None:
    """Queue a notice for one saved order (no-op until mail is configured)."""
    settings = get_settings()
    if not settings.order_mail_enabled:
        logger.warning("Order email skipped for order id %s: %s", order_id, order_mail_status())
        return
    logger.info("Order email queued for order id %s (%s)", order_id, order_mail_status())
    _executor.submit(_send_safe, order_id)


def _send_safe(order_id: int) -> None:
    try:
        send_order_email(order_id)
    except Exception:
        logger.exception("Order email failed for order id %s", order_id)


def send_order_email(order_id: int) -> None:
    settings = get_settings()
    if not settings.order_mail_enabled:
        return
    db = SessionLocal()
    try:
        order = (
            db.query(Order)
            .options(joinedload(Order.customer), joinedload(Order.items).joinedload(OrderItem.product))
            .filter(Order.id == order_id)
            .one_or_none()
        )
        if order is None:
            logger.warning("Order email skipped: order id %s was not found", order_id)
            return
        message = compose_order_email(order, settings)
        order_number = order.order_number
    finally:
        db.close()
    _deliver(message, settings)
    logger.info("Order email sent for %s", order_number)


def compose_order_email(order: Order, settings: Settings) -> EmailMessage:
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
    message = EmailMessage()
    message["Subject"] = f"הזמנה חדשה {order.order_number}"
    display = settings.order_mail_from_name.strip() or "Lehem Bahar"
    message["From"] = formataddr((display, sender))
    message["To"] = settings.order_notify_email.strip()
    if sender:
        message["Reply-To"] = sender
    message.set_content("\n".join(lines), charset="utf-8")
    return message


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
