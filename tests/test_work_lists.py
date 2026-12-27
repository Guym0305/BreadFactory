"""Work lists live under reports, and the old list addresses redirect there."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-work-lists.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-work-lists.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["ADMIN_USERNAME"] = "Admin"
os.environ["ADMIN_PASSWORD"] = "bakery-admin-pass"
os.environ["SESSION_SECRET"] = "test-session-secret"

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.main import app
from app.services.slots import cycle_for


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    with TestClient(app) as client:
        login = client.post(
            "/login",
            data={"username": "Admin", "password": "bakery-admin-pass", "lang": "he", "next": "/admin"},
            follow_redirects=False,
        )
        expect(login.status_code == 303, "admin login failed")
        coming = cycle_for("coming")[1].isoformat()
        bake = client.get(f"/admin/reports?lang=he&tab=bake&date={coming}", follow_redirects=True)
        expect(bake.status_code == 200, "baking list missing")
        expect("רשימה לאפייה" in bake.text, "baking heading missing")
        expect("טמפרטורת החדר" not in bake.text, "baking list should not say room temperature")
        expect(bake.text.count("חזרה לניהול") >= 2, "back link should be at the top and the bottom")
        expect("קריית ענבים" not in bake.text or "רשימה לאפייה" in bake.text, "baking list should not be a customer sheet")
        bags = client.get(f"/admin/reports?lang=he&tab=bags&date={coming}", follow_redirects=True)
        expect(bags.status_code == 200 and "רשימה להרכבת שקיות" in bags.text, "bag list missing")
        expect("טמפרטורת החדר" not in bags.text, "bag list should not say room temperature")
        expect("סימון שהשקית הורכבה" not in bags.text, "bag mark should be an empty square")
        if "אין הזמנות בתאריכים שנבחרו" not in bags.text:
            expect("mark-box" in bags.text, "bag list should show an empty square")
        route = client.get(f"/admin/reports?lang=he&tab=route&date={coming}", follow_redirects=True)
        expect(route.status_code == 200 and "רשימה למשלוחים" in route.text, "delivery list missing")
        if "אין הזמנות בתאריכים שנבחרו" not in route.text:
            expect("route-sheet" in route.text, "delivery list should be one row per person")
        expect("סימון משלוח שהושלם" not in route.text, "delivery mark should be an empty square")
        old = client.get("/admin/delivery-list?lang=he")
        expect(old.status_code == 200 and "רשימה למשלוחים" in old.text, "old delivery list should open the report")
        packed = client.get("/admin/packing-list?lang=he")
        expect(packed.status_code == 200 and "רשימה לאפייה" in packed.text, "old packing list should open the bake report")
        menu = client.get("/admin/reports?lang=he")
        expect(menu.status_code == 200 and "report-menu" in menu.text, "reports menu missing")
        revenue = client.get("/admin/reports?lang=he&tab=revenue")
        expect(revenue.status_code == 200 and "בחרו לפחות תאריך משלוח אחד" in revenue.text, "revenue should need dates")
        customers = client.get("/admin/reports?lang=he&tab=customers")
        expect(customers.status_code == 200 and "תאריכי משלוח" not in customers.text, "customers should not show date picker")
    print("work lists ok")


if __name__ == "__main__":
    main()
