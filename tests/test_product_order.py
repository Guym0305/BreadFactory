"""Shop order follows the sequence saved from the admin product list."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-product-order.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-product-order.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["SESSION_SECRET"] = "test-session-secret"
os.environ["ADMIN_USERNAME"] = "Admin"
os.environ["ADMIN_PASSWORD"] = "bakery-admin-pass"
os.environ["GROW_API_KEY"] = ""

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.main import app


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    with TestClient(app) as client:
        login = client.post(
            "/login",
            data={"username": "Admin", "password": "bakery-admin-pass", "lang": "en", "next": "/admin/update-content"},
            follow_redirects=False,
        )
        expect(login.status_code == 303, f"admin login failed: {login.status_code}")

        page = client.get("/admin/update-content?lang=en")
        expect(page.status_code == 200, "products page should open")
        expect('id="product-order"' in page.text, "products page should include the order list")
        expect("order-grip" in page.text, "each product should have a drag grip")

        catalog = client.get("/api/v1/products")
        expect(catalog.status_code == 200, "catalog should load")
        products = catalog.json()
        expect(len(products) >= 2, "need at least two products")
        original = [item["id"] for item in products]
        names = {item["id"]: item["name_en"] for item in products}
        swapped = [original[1], original[0], *original[2:]]

        saved = client.post(
            "/admin/products/order",
            data={"lang": "en", "product_id": [str(product_id) for product_id in swapped]},
            headers={"Accept": "application/json"},
        )
        expect(saved.status_code == 200, f"reorder failed: {saved.status_code} {saved.text}")

        again = client.get("/api/v1/products").json()
        expect([item["id"] for item in again] == swapped, "catalog should follow the saved order")

        rejected = client.post(
            "/admin/products/order",
            data={"lang": "en", "product_id": [str(original[0])]},
            headers={"Accept": "application/json"},
        )
        expect(rejected.status_code == 400, "a partial order should be rejected")
        still = [item["id"] for item in client.get("/api/v1/products").json()]
        expect(still == swapped, "a rejected save should leave the order unchanged")

        client.cookies.clear()
        client.post(
            "/register",
            data={
                "username": "order_shopper",
                "password": "secret12",
                "full_name": "Order Shopper",
                "phone": "0507111222",
                "email": "order.shopper@example.com",
                "fulfillment": "pickup",
                "pickup_point": "mevaseret-harotem",
                "lang": "en",
                "next": "/",
            },
            follow_redirects=False,
        )
        shop = client.get("/?lang=en")
        expect(shop.status_code == 200, "shop should open")
        first = shop.text.find(f"<h3>{names[swapped[0]]}</h3>")
        second = shop.text.find(f"<h3>{names[swapped[1]]}</h3>")
        expect(first != -1 and second != -1 and first < second, "main page should show the new order")

    print("product order ok")


if __name__ == "__main__":
    main()
