import os
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-reports.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-reports.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["ADMIN_USERNAME"] = "Admin"
os.environ["ADMIN_PASSWORD"] = "bakery-admin-pass"
os.environ["SESSION_SECRET"] = "test-session-secret"

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.bakery import Customer, Order, OrderItem, OrderStatus, Product, User
from app.services.reports import bounds_for, build_report, customer_key, months_before


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    today = date(2026, 12, 7)
    expect(months_before(today, 2) == date(2026, 10, 7), "two months before 7 Dec is 7 Oct")
    last_preset, last_start, last_end = bounds_for("last", today, None, None)
    expect(
        last_preset == "last" and last_start == date(2026, 11, 29) and last_end == date(2026, 12, 5),
        "last week should be the previous Sunday through Saturday",
    )

    guest_a = Customer(
        full_name="A", phone="050-111-1111", email="a@example.com", address="-", is_guest=True
    )
    guest_a.user = User(username="a", customer=guest_a)
    guest_b = Customer(
        full_name="B", phone="0501111111", email="b@example.com", address="-", is_guest=True
    )
    guest_b.user = User(username="b", customer=guest_b)
    expect(customer_key(guest_a) == customer_key(guest_b), "guest orders with the same phone should match")
    account = Customer(
        full_name="C", phone="0501111111", email="c@example.com", address="-", is_guest=False
    )
    account.id = 9
    account.user = User(username="c", customer=account)
    expect(customer_key(account) == ("account", "9"), "an account is not grouped only by phone")

    with TestClient(app):
        pass
    db = SessionLocal()
    try:
        loaf = db.query(Product).filter(Product.name_en == "Classic Country Sourdough").one()
        cookie = db.query(Product).filter(Product.name_en == "Giant Brown-Butter Chocolate Chip Cookie").one()
        guest = Customer(
            full_name="אורח אחד",
            phone="0525550101",
            email="guest-report@example.com",
            address="משלוח · הר אדר, 1",
            is_guest=True,
        )
        db.add(guest)
        db.flush()
        db.add(User(username="guest_report", customer_id=guest.id))
        regular = Customer(
            full_name="לקוחה קבועה",
            phone="0525550102",
            email="regular-report@example.com",
            address="משלוח · הר אדר, 2",
            is_guest=False,
        )
        db.add(regular)
        db.flush()
        db.add(User(username="regular_report", customer_id=regular.id))
        db.commit()

        def add(customer, day, total, lines, status=OrderStatus.PAID):
            order = Order(
                customer_id=customer.id,
                order_number=f"RPT-{day.strftime('%Y%m%d')}-{customer.id}-{int(total)}-{status.value}",
                status=status,
                delivery_date=datetime(day.year, day.month, day.day, 8, 0),
                total_amount=total,
            )
            db.add(order)
            db.flush()
            for product, quantity, price in lines:
                db.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        quantity=quantity,
                        unit_price=price,
                    )
                )
            db.commit()

        add(guest, date(2026, 11, 6), 100, [(loaf, 2, 40), (cookie, 1, 20)])
        add(guest, date(2026, 11, 13), 50, [(loaf, 1, 50)], OrderStatus.CANCELLED)
        add(guest, date(2026, 12, 11), 80, [(loaf, 1, 80)])
        add(regular, date(2026, 6, 5), 30, [(loaf, 1, 30)])
        add(regular, date(2026, 7, 3), 30, [(loaf, 1, 30)])
        add(regular, date(2026, 8, 7), 30, [(loaf, 1, 30)])
        loaf.price = 99
        db.commit()
        loaf_id = loaf.id
        cookie_id = cookie.id
    finally:
        db.close()

    db = SessionLocal()
    try:
        november = build_report(
            db,
            tab="revenue",
            preset="custom",
            start=date(2026, 11, 1),
            end=date(2026, 11, 30),
            sort="qty",
            product_id=loaf_id,
            who="all",
            lang="he",
            today=today,
            delivery_days=[date(2026, 11, 6)],
        )
        expect(november["revenue"]["orders"] == 1, "cancelled orders should stay out of the chosen delivery day")
        expect(november["revenue"]["total"] == 100, "revenue should use the saved order total")
        expect(november["revenue"]["average"] == 100, "average should be the total divided by orders")
        expect(november["revenue"]["fridays"][0]["products"] == 3, "product count should include every item")
        products = {row["product_id"]: row for row in november["products"]}
        expect(products[loaf_id]["quantity"] == 2, "sold quantity should come from the order line")
        expect(products[loaf_id]["revenue"] == 80, "product revenue should keep the price from the order")
        expect(products[cookie_id]["revenue"] == 20, "cookie revenue missing")
        expect(november["products"][0]["product_id"] == loaf_id, "default sort should be quantity")
        by_money = build_report(
            db,
            tab="products",
            preset="custom",
            start=date(2026, 11, 1),
            end=date(2026, 11, 30),
            sort="revenue",
            product_id=None,
            who="all",
            lang="he",
            today=today,
            delivery_days=[date(2026, 11, 6)],
        )
        expect(by_money["products"][0]["revenue"] >= by_money["products"][1]["revenue"], "revenue sort failed")
        expect(november["product_fridays"][0]["quantity"] == 2, "Friday breakdown should use the saved quantity")

        both_days = [date(2026, 11, 6), date(2026, 12, 11)]
        combined = build_report(
            db,
            tab="revenue",
            preset="month",
            start=None,
            end=None,
            sort="qty",
            product_id=None,
            who="all",
            lang="he",
            today=today,
            delivery_days=both_days,
        )
        expect(combined["revenue"]["orders"] == 2, "two delivery days should include two orders")
        expect(combined["revenue"]["total"] == 180, "multi-day revenue total")
        expect(len(combined["revenue"]["fridays"]) == 2, "revenue breakdown should list each delivery day")
        by_product = build_report(
            db,
            tab="products",
            preset="month",
            start=None,
            end=None,
            sort="qty",
            product_id=loaf_id,
            who="all",
            lang="he",
            today=today,
            delivery_days=both_days,
        )
        loaf_row = next(row for row in by_product["products"] if row["product_id"] == loaf_id)
        expect(loaf_row["quantity"] == 3, "products report should sum quantities across delivery days")
        expect(len(by_product["product_fridays"]) == 2, "product-by-day should list each delivery")

        customers = build_report(
            db,
            tab="customers",
            preset="month",
            start=None,
            end=None,
            sort="qty",
            product_id=None,
            who="all",
            lang="he",
            today=today,
        )["customers"]
        by_name = {row["name"]: row for row in customers}
        expect(by_name["אורח אחד"]["orders"] == 1, "guest should not include the future or cancelled order")
        expect(by_name["אורח אחד"]["guest"] is True, "guest should be marked by phone")
        expect(by_name["לקוחה קבועה"]["lapsed"] is True, "three old deliveries should be a lapsed regular")
        lapsed = build_report(
            db,
            tab="customers",
            preset="month",
            start=None,
            end=None,
            sort="qty",
            product_id=None,
            who="lapsed",
            lang="he",
            today=today,
        )["customers"]
        expect(len(lapsed) == 1 and lapsed[0]["name"] == "לקוחה קבועה", "lapsed filter should keep only that customer")
    finally:
        db.close()

    with TestClient(app) as client:
        client.post(
            "/login",
            data={"username": "Admin", "password": "bakery-admin-pass", "lang": "he", "next": "/admin/reports"},
            follow_redirects=False,
        )
        menu = client.get("/admin/reports?lang=he")
        expect(menu.status_code == 200, "reports menu missing")
        expect("report-menu" in menu.text and "רשימה לאפייה" in menu.text, "report menu missing")
        revenue = client.get("/admin/reports?lang=he&tab=revenue&date=2026-11-06")
        expect(revenue.status_code == 200 and "₪100" in revenue.text, "November revenue missing from the page")
        multi = client.get(
            "/admin/reports?lang=he&tab=revenue&date=2026-11-06&date=2026-12-11",
        )
        expect(multi.status_code == 200, "multi-date revenue page missing")
        expect("₪180" in multi.text, "multi-date revenue should sum November and December deliveries")
        bake_multi = client.get(
            "/admin/reports?lang=he&tab=bake&date=2026-11-06&date=2026-12-11",
        )
        expect(bake_multi.status_code == 200, "multi-date bake list missing")
        expect("3" in bake_multi.text, "multi-date bake list should total three loaves across dates")
        products_multi = client.get(
            "/admin/reports?lang=he&tab=products&date=2026-11-06&date=2026-12-11",
        )
        expect(products_multi.status_code == 200, "multi-date products report missing")
        expect("בחרו לפחות תאריך משלוח אחד" not in products_multi.text, "products should not ask for dates")
        bags_multi = client.get(
            "/admin/reports?lang=he&tab=bags&date=2026-11-06&date=2026-12-11",
        )
        expect(bags_multi.status_code == 200, "multi-date bag list missing")
        route_multi = client.get(
            "/admin/reports?lang=he&tab=route&date=2026-11-06&date=2026-12-11",
        )
        expect(route_multi.status_code == 200, "multi-date route list missing")
        comma_dates = client.get("/admin/reports?lang=he&tab=revenue&date=2026-11-06,2026-12-11")
        expect(comma_dates.status_code == 200 and "₪180" in comma_dates.text, "comma-separated dates should work")
        bake_empty = client.get("/admin/reports?lang=he&tab=bake")
        expect("בחרו לפחות תאריך משלוח אחד" in bake_empty.text, "bake should ask for dates")
        unknown_tab = client.get("/admin/reports?lang=he&tab=orders")
        expect(unknown_tab.status_code == 200 and "בחרו דוח" in unknown_tab.text, "unknown tab should show menu")
        empty_rev = client.get("/admin/reports?lang=he&tab=revenue")
        expect("בחרו לפחות תאריך משלוח אחד" in empty_rev.text, "revenue should ask for a delivery date")
        customers = client.get("/admin/reports?lang=he&tab=customers")
        expect(customers.status_code == 200 and "טווח" not in customers.text, "customers should not show date range")
        people = client.get("/admin/reports?lang=he&tab=customers&who=lapsed")
        expect("קבוע · מעל חודשיים ללא הזמנה" in people.text, "lapsed status missing")
        expect("לקוחה קבועה" in people.text, "lapsed customer missing")
    print("reports ok")


if __name__ == "__main__":
    main()
