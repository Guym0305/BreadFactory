"""Order emails stay off until configured, and the message lists the order."""

import os
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

os.environ["DATABASE_URL"] = "sqlite:///./data/bakery.db"
os.environ["ORDER_NOTIFY_EMAIL"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["SMTP_USERNAME"] = ""
os.environ["SMTP_PASSWORD"] = ""
os.environ["SMTP_FROM"] = ""

from app.config import Settings, get_settings

get_settings.cache_clear()

from app.services.order_mail import (
    compose_bakery_order_email,
    compose_customer_order_email,
    compose_order_email,
    schedule_order_email,
)


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def sample_order():
    product = SimpleNamespace(name_he="לחם מחמצת", name="Loaf", name_en="Sourdough")
    item = SimpleNamespace(product=product, variant=None, quantity=2, unit_price=30)
    customer = SimpleNamespace(
        full_name="נועה לוי",
        phone="0501111111",
        email="noa@example.com",
        address="רחוב הרצל 12",
    )
    return SimpleNamespace(
        id=7,
        order_number="BAKE-20261218-123",
        delivery_date=datetime(2026, 12, 18, 8, 0),
        total_amount=60,
        notes="ליד הדלת",
        payment_method="bit",
        payment_other=None,
        alt_phone="0502222222",
        customer=customer,
        items=[item],
    )


def main() -> None:
    expect(not get_settings().order_mail_enabled, "mail should stay off without an address")
    schedule_order_email(1)

    settings = Settings(
        order_notify_email="bakery@example.com",
        smtp_host="smtp.example.com",
        smtp_username="sender@example.com",
        smtp_password="secret",
        smtp_from="sender@example.com",
        public_base_url="http://127.0.0.1:8000",
    )
    message = compose_order_email(sample_order(), settings)
    body = message.get_content()
    expect(message["To"] == "bakery@example.com", message["To"])
    expect(message["Subject"] == "הזמנה חדשה BAKE-20261218-123", message["Subject"])
    expect("Reply-To" in message and message["Reply-To"] == "sender@example.com", "reply goes to the bakery sender")
    expect("נועה לוי" in body, "customer name missing")
    expect("0502222222" in body, "additional phone missing")
    expect("לחם מחמצת × 2" in body, "product line missing")
    expect("₪60" in body, "total missing")
    expect("ליד הדלת" in body, "notes missing")
    expect("/admin/orders/7?lang=he" in body, "admin link missing")

    customer_he = compose_customer_order_email(
        sample_order(),
        settings,
        lang="he",
        to="noa@example.com",
    )
    customer_body = customer_he.get_content()
    expect(customer_he["To"] == "noa@example.com", customer_he["To"])
    expect("אישור הזמנה BAKE-20261218-123" in customer_he["Subject"], customer_he["Subject"])
    expect(customer_he["Reply-To"] == "bakery@example.com", "customer reply goes to bakery inbox")
    expect("שלום נועה לוי" in customer_body, "Hebrew greeting missing")
    expect("לחם מחמצת × 2" in customer_body, "Hebrew product line missing")
    expect("/orders?lang=he" in customer_body, "Hebrew orders link missing")

    customer_en = compose_customer_order_email(
        sample_order(),
        settings,
        lang="en",
        to="noa@example.com",
    )
    en_body = customer_en.get_content()
    expect("Order confirmation BAKE-20261218-123" in customer_en["Subject"], customer_en["Subject"])
    expect("Hello נועה לוי" in en_body, "English greeting missing")
    expect("/orders?lang=en" in en_body, "English orders link missing")

    expect(compose_bakery_order_email is compose_order_email, "compose_order_email alias")
    print("order mail ok")


if __name__ == "__main__":
    main()
