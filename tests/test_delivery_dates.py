"""Admin report delivery pickers: non-cancelled orders and aging window."""

import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-delivery-dates.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-delivery-dates.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["SESSION_SECRET"] = "test-session-secret"

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.bakery import BakerySetting, Customer, Order, OrderItem, OrderStatus, Product
from app.services.admin import delivery_dates
from app.services.slots import cycle_for, set_report_aging_weeks


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    with TestClient(app):
        pass
    db = SessionLocal()
    try:
        coming = cycle_for("coming")[1]
        old_day = coming - timedelta(weeks=20)
        recent_day = coming - timedelta(weeks=2)

        customer = Customer(
            full_name="Test",
            phone="0501234567",
            email="dd@example.com",
            address="-",
            is_guest=True,
        )
        db.add(customer)
        db.flush()
        product = db.query(Product).first()

        def add_order(day: date, status: OrderStatus) -> None:
            order = Order(
                customer_id=customer.id,
                order_number=f"DD-{day.isoformat()}-{status.value}",
                status=status,
                delivery_date=datetime(day.year, day.month, day.day, 8, 0),
                total_amount=10,
            )
            db.add(order)
            db.flush()
            if product is not None:
                db.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        quantity=1,
                        unit_price=10,
                    )
                )

        add_order(old_day, OrderStatus.PAID)
        add_order(recent_day, OrderStatus.PAID)
        future = coming + timedelta(days=7)
        add_order(future, OrderStatus.CANCELLED)
        db.commit()

        set_report_aging_weeks(db, "4")
        days = delivery_dates(db)
        expect(coming in days, "open delivery Friday should always appear")
        expect(recent_day in days, "recent non-cancelled delivery should appear")
        expect(old_day not in days, "delivery older than aging threshold should be hidden")
        expect(future not in days, "cancelled delivery should not appear in the picker")
        row = db.query(BakerySetting).filter(BakerySetting.id == 1).one()
        expect(row.report_aging_weeks == 4, "aging weeks should persist")
    finally:
        db.close()
    print("delivery dates ok")


if __name__ == "__main__":
    main()