import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-cart-isolation.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-cart-isolation.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.main import app


def register(client: TestClient, username: str, phone: str) -> None:
    response = client.post(
        "/register",
        data={
            "username": username,
            "password": "secret12",
            "full_name": username,
            "phone": phone,
            "email": f"{username}@example.com",
            "fulfillment": "pickup",
            "pickup_point": "mevaseret-harotem",
            "lang": "en",
            "next": "/",
        },
        follow_redirects=False,
    )
    if response.status_code != 303:
        raise SystemExit(f"{username} registration failed")


def main() -> None:
    with TestClient(app) as visitor:
        products = visitor.get("/api/v1/products").json()
        product_id = products[0]["id"]
        day = visitor.get("/api/v1/slots?lang=en").json()[0]["date"]
        added = visitor.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(product_id),
                "quantity": "1",
                "next": "/",
            },
            follow_redirects=False,
        )
        if added.status_code != 303 or "/login" in added.headers.get("location", ""):
            raise SystemExit("anonymous add should stay on the shop")
        cart_page = visitor.get("/cart?lang=en", follow_redirects=False)
        if cart_page.status_code != 200 or 'class="cart-count">1<' not in cart_page.text:
            raise SystemExit("anonymous cart should hold the loaf")
        home = visitor.get("/", follow_redirects=False)
        if home.status_code != 200:
            raise SystemExit("anonymous shop should show the menu")
    with TestClient(app) as client:
        register(client, "cart_one", "0507222001")
        products = client.get("/api/v1/products").json()
        product_id = products[0]["id"]
        day = client.get("/api/v1/slots?lang=en").json()[0]["date"]
        client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(product_id),
                "quantity": "2",
                "next": "/",
            },
            follow_redirects=False,
        )
        home = client.get("/").text
        if 'class="cart-count">2<' not in home:
            raise SystemExit("customer cart should hold two loaves")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        register(client, "cart_two", "0507222002")
        cart_page = client.get("/cart?lang=en").text
        if "Browse this week's bake" not in cart_page:
            raise SystemExit("cart must not follow another user")
        if 'class="cart-count">2<' in cart_page:
            raise SystemExit("previous user's cart count leaked")
    print("cart isolation ok")


if __name__ == "__main__":
    main()
