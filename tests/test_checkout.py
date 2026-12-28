import hashlib
import hmac
import os
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-checkout.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-checkout.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["SLOT_CAPACITY"] = "2"
os.environ["GROW_API_KEY"] = ""
os.environ["GROW_WEBHOOK_SECRET"] = ""
os.environ["PUBLIC_BASE_URL"] = "http://127.0.0.1:8000"
os.environ["SESSION_SECRET"] = "test-session-secret"
os.environ["ADMIN_USERNAME"] = "Admin"
os.environ["ADMIN_PASSWORD"] = "bakery-admin-pass"
os.environ["SMTP_HOST"] = ""  # Test orders must never send real mail.

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.bakery import Customer, Order, Product, User
from app.services.errors import CheckoutError
from app.services.payments import mask_card, verify_webhook_signature


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def customer(phone: str, day: str, product_id: int, quantity: int, method: str = "bit") -> dict:
    payload = {
        "full_name": "Noa Levi",
        "phone": phone,
        "email": "noa@example.com",
        "address": "12 Herzl Street, Tel Aviv",
        "notes": "",
        "payment_method": method,
        "delivery_date": day,
        "lines": [{"product_id": product_id, "quantity": quantity}],
    }
    if method == "other":
        payload["payment_other"] = "Check on delivery"
    return payload


def become_guest(client: TestClient) -> None:
    response = client.post("/guest", data={"lang": "en", "next": "/"}, follow_redirects=False)
    expect(response.status_code == 303, f"guest login failed: {response.status_code}")


def main() -> None:
    body = b"status=SUCCESS"
    try:
        verify_webhook_signature(body, "nope", "secret", True)
        raise SystemExit("bad signature was accepted")
    except CheckoutError as exc:
        expect(exc.status_code == 401, "bad signature should be rejected")
    digest = hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    verify_webhook_signature(body, digest, "secret", True)
    expect(mask_card("4580123412341234") == "****1234", "full card numbers must be masked")

    with TestClient(app) as client:
        opened = client.get("/?lang=en", follow_redirects=False)
        expect(opened.status_code == 200, "catalog should open without an account")
        expect("Shop this week's bake" in opened.text or "This week's bake" in opened.text or "Menu" in opened.text, "unsigned menu page missing")
        locked_orders = client.get("/orders?lang=en", follow_redirects=False)
        expect(locked_orders.status_code == 303, "order history should require login")
        expect("/login" in locked_orders.headers["location"], locked_orders.headers["location"])
        login_page = client.get("/login?lang=en")
        expect(login_page.status_code == 200, "login page missing")
        expect("Sign in" in login_page.text, "sign-in link missing")
        expect("Back to the menu" in login_page.text, "menu link missing")
        expect("Continue as Guest" in login_page.text, "guest checkout missing")
        expect("Create account" in login_page.text, "register form missing")
        expect("country-classic.jpg" in login_page.text, "login photo missing")
        expect("Pickup" in login_page.text, "pickup choice missing")
        expect("Har Adar" in login_page.text, "delivery towns missing")
        expect("Yehuda Winery in Moshav Shoresh" in login_page.text, "pickup points missing")
        browse = client.get("/cart?lang=en", follow_redirects=False)
        expect(browse.status_code == 200, "cart should open for a guest")
        about_guest = client.get("/about?lang=en", follow_redirects=False)
        expect(about_guest.status_code == 200, "about should be public for guests")
        privacy = client.get("/privacy?lang=en", follow_redirects=False)
        expect(privacy.status_code == 200, "privacy policy should be public")
        expect("Privacy policy" in privacy.text, "english privacy copy missing")
        expect("Google Drive" in privacy.text, "privacy policy should mention Google Drive")
        expect("/privacy?lang=en" in login_page.text, "login page should link to the privacy policy")
        client.cookies.set("bf_lang", "he")
        privacy_he = client.get("/privacy")
        expect(privacy_he.status_code == 200, "hebrew privacy policy should be public")
        expect("מדיניות פרטיות" in privacy_he.text, "hebrew privacy copy missing")

        become_guest(client)
        home = client.get("/?lang=en")
        expect(home.status_code == 200, f"home status {home.status_code}")
        expect("When can you order?" in home.text, "home is missing the Wednesday deadline")
        expect("When does it arrive?" in home.text, "home is missing the Friday delivery")
        expect("Cart" in home.text, "cart link is missing")
        expect("My Orders" in home.text, "order history link is missing")
        expect("לחם בהר" in home.text, "the business name should lead the english page")
        expect("hero-loaf.jpg" in home.text, "the home page is missing its loaf photo")
        expect("/static/images/catalog/spelt-100.jpg" in home.text, "catalog product photo missing")
        expect("100% Whole Spelt Sourdough" in home.text, "new catalog product missing")
        expect("Playfair+Display" in home.text, "serif face is not loaded")
        expect('lang="en"' in home.text, "english page is missing its language")
        expect("Guest" in home.text, "guest account chip missing")
        expect("About us" in home.text, "about link missing")
        expect("/privacy?lang=en" in home.text, "home page should link to the privacy policy")
        expect("Payment by Grow" not in home.text, "Grow payment copy should be gone")
        expect('dir="ltr"' in home.text, "english page should read left to right")
        expect("/static/images/logo-mark.png" in home.text, "bakery logo missing from the catalog")

        about = client.get("/about?lang=en")
        expect(about.status_code == 200, "about page missing")
        expect("home boutique bakery" in about.text, "about copy missing")
        expect("https://www.instagram.com/lehem.bahar/" in about.text, "instagram link missing")
        about_he = client.get("/about")
        expect("מאפיית בוטיק ביתית" in about_he.text, "hebrew about copy missing")
        expect("https://www.instagram.com/lehem.bahar/" in about_he.text, "hebrew instagram link missing")

        from app.config import get_settings

        os.environ["SESSION_EPOCH"] = "test-revision-after-deploy"
        get_settings.cache_clear()
        after_deploy = client.get("/orders?lang=en", follow_redirects=False)
        expect(after_deploy.status_code == 303, "new deploy should clear the prior session")
        expect("/login" in after_deploy.headers["location"], after_deploy.headers["location"])
        cleared_home = client.get("/?lang=en")
        expect("account-chip" not in cleared_home.text, "cleared session still shows an account")
        os.environ.pop("SESSION_EPOCH", None)
        get_settings.cache_clear()
        become_guest(client)

        hebrew_home = client.get("/?lang=he")
        expect("מתי מזמינים?" in hebrew_home.text, "hebrew home is missing the order deadline")
        expect("מתי מקבלים את המשלוח?" in hebrew_home.text, "hebrew home is missing the delivery label")
        expect("סל" in hebrew_home.text, "hebrew cart link is missing")
        expect("ההזמנות שלי" in hebrew_home.text, "hebrew order history link is missing")
        expect('lang="he"' in hebrew_home.text, "hebrew page is missing its language")
        expect('dir="rtl"' in hebrew_home.text, "hebrew page should read right to left")

        css = client.get("/static/css/style.css")
        expect("#fdfbf7" in css.text, "parchment background is missing")
        expect(".pay-method-grid" in css.text, "payment method styles are missing")
        expect(".login-panels" in css.text, "login styles are missing")
        expect(".loaves" in css.text and "grid-template-columns: 1fr 1fr" in css.text, "products should sit two in a row")

        slots = client.get("/api/v1/slots?lang=en").json()
        products = client.get("/api/v1/products").json()
        expect(len(products) == 14, "expected fourteen catalog products")
        expect(len(slots) == 1, "the screen should offer one delivery week")
        day = slots[0]["date"]
        delivery = date.fromisoformat(day)
        deadline = date.fromisoformat(slots[0]["order_by"])
        expect(delivery.weekday() == 4, "delivery should be a Friday")
        expect(deadline.weekday() == 2, "last ordering should be a Wednesday")
        expect(deadline < delivery, "ordering should close before delivery")
        product_id = products[0]["id"]
        expect(slots[0]["remaining"] == 2, "capacity was not applied")

        following = client.get("/api/v1/slots?week=next&lang=en").json()
        expect(
            date.fromisoformat(following[0]["date"]) - delivery == timedelta(days=7),
            "next week should be the Friday after the coming delivery",
        )
        next_page = client.get("/?week=next&lang=en")
        expect(day in next_page.text, "order page should stay on the open Friday")

        catalog = SessionLocal()
        try:
            cookie_row = catalog.query(Product).filter(Product.name_en.like("%Cookie%")).one()
            expect(cookie_row.counts_toward_capacity is False, "cookies should not count toward capacity")
        finally:
            catalog.close()
        chosen = client.get(f"/?date={day}&lang=en")
        expect("Country Sourdough" in chosen.text, "gallery did not open for the coming Friday")
        expect("Not counted in the general capacity." not in chosen.text, "capacity note should stay off the menu")
        expect("Add to cart" in chosen.text, "add to cart is missing")
        expect("20% whole flour, no commercial yeast." in chosen.text, "challah description missing")
        expect('name="variant"' in chosen.text, "challah version choice missing")
        expect(">Vegan<" in chosen.text, "vegan challah option missing")
        expect("Cart" in chosen.text, "cart link is missing")
        product_name = products[0]["name_en"]
        added = client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(product_id),
                "quantity": "1",
                "next": f"/?date={day}&lang=en",
            },
        )
        expect(added.status_code == 200, "add to cart did not return to the bake")
        expect("banner-cart-added" in added.text and "Added to your cart." in added.text, "added confirmation missing")
        expect("1 unit in your cart" in added.text, "cart quantity missing on the product")
        expect('class="cart-count">1<' in added.text, "header cart count missing")
        limited = SessionLocal()
        try:
            row = limited.query(Product).filter(Product.id == product_id).one()
            row.delivery_limit = 1
            limited.commit()
        finally:
            limited.close()
        over_limit = client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(product_id),
                "quantity": "1",
                "next": f"/?date={day}&lang=en",
            },
        )
        expect(over_limit.status_code == 400, "product limit was ignored")
        expect("nothing was added to your cart" in over_limit.text.lower(), "product limit message missing")
        cleared = SessionLocal()
        try:
            row = cleared.query(Product).filter(Product.id == product_id).one()
            row.delivery_limit = None
            cleared.commit()
        finally:
            cleared.close()
        bulk_limit = SessionLocal()
        try:
            cookie_row = bulk_limit.query(Product).filter(Product.name_en.like("%Cookie%")).one()
            cookie_row.delivery_limit = 2
            bulk_limit.commit()
            cookie_id = cookie_row.id
        finally:
            bulk_limit.close()
        bulk_add = client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(cookie_id),
                "quantity": "21",
                "next": f"/?date={day}&lang=en",
            },
        )
        expect(bulk_add.status_code == 400, "bulk add above per-delivery limit was accepted")
        expect("nothing was added to your cart" in bulk_add.text.lower(), "bulk limit message missing")
        expect("2 units" not in bulk_add.text.lower(), "bulk limit should not tell the customer how many remain")
        bulk_cleanup = SessionLocal()
        try:
            cookie_row = bulk_cleanup.query(Product).filter(Product.id == cookie_id).one()
            cookie_row.delivery_limit = None
            bulk_cleanup.commit()
        finally:
            bulk_cleanup.close()
        cart_page = client.get("/cart?lang=en")
        expect("Place order" in cart_page.text, "order form is missing")
        expect("Payment method" in cart_page.text, "payment method picker is missing")
        expect("Har Adar" in cart_page.text, "cart delivery towns missing")
        expect("/static/images/payment/bit.svg" in cart_page.text, "Bit icon is missing")
        expect("/static/images/payment/paybox.svg" in cart_page.text, "PayBox icon is missing")
        expect(product_name in cart_page.text, "cart line missing")
        second_name = products[1]["name_en"]
        added_more = client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(products[1]["id"]),
                "quantity": "1",
                "next": f"/?date={day}&lang=en",
            },
        )
        expect(added_more.status_code == 200, "second loaf was not added")
        expect('class="cart-count">2<' in added_more.text, "second loaf replaced the first")
        cart_page = client.get("/cart?lang=en")
        expect(product_name in cart_page.text, "first loaf missing after a second add")
        expect(second_name in cart_page.text, "second loaf missing from the cart")
        from app.services.slots import missed_deadline_notice

        expect("someone needs to be home" in cart_page.text, "home note missing from the cart")
        expect("11:00–13:00" in cart_page.text, "delivery hours missing from the cart")
        expect("Following Friday" not in cart_page.text, "following Friday should not be offered")
        if missed_deadline_notice():
            expect("Next Friday" in cart_page.text, "closed week should name next Friday")
            expect("The deadline for this Friday has passed." in cart_page.text, "missed-deadline warning missing")
        else:
            expect("Next Friday" not in cart_page.text, "next-Friday notice should stay down")
            expect("The deadline for this Friday has passed." not in cart_page.text, "missed-deadline warning stayed up")
        hebrew_bake = client.get(f"/?date={day}&lang=he")
        expect("לחם מחמצת כוסמין מלא 100%" in hebrew_bake.text, "hebrew product title is missing")
        expect("חלה מחמצת" in hebrew_bake.text, "hebrew challah title is missing")
        expect("20% קמח מלא, ללא שמרים תעשתיים." in hebrew_bake.text, "hebrew challah description missing")
        expect("יחידה אחת בסל" in hebrew_bake.text, "hebrew cart quantity missing")
        expect("לא נספר במכסה הכללית." not in hebrew_bake.text, "hebrew capacity note should stay off the menu")
        hebrew_cart = client.get("/cart?lang=he")
        expect("אמצעי תשלום" in hebrew_cart.text, "hebrew payment picker is missing")
        expect(products[0]["name_he"] in hebrew_cart.text, "hebrew cart line missing")
        removed = client.post(
            "/cart/remove",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(product_id),
                "qty_" + str(product_id): "1",
                "qty_" + str(products[1]["id"]): "1",
            },
        )
        removed = client.post(
            "/cart/remove",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(products[1]["id"]),
                "qty_" + str(products[1]["id"]): "1",
            },
        )
        expect(removed.status_code == 200, "remove from cart failed")
        expect("Your cart is empty" in removed.text, "empty cart copy missing")
        expect('class="cart-count"' not in removed.text, "removed loaf still counted")

        challah = next(item for item in products if item["name_en"] == "Sourdough Challah")
        vegan = client.post(
            "/cart/add",
            data={
                "lang": "he",
                "delivery_date": day,
                "product_id": str(challah["id"]),
                "quantity": "1",
                "variant": "vegan",
                "next": "/?lang=he",
            },
        )
        expect(vegan.status_code == 200, "vegan challah was not added")
        regular = client.post(
            "/cart/add",
            data={
                "lang": "he",
                "delivery_date": day,
                "product_id": str(challah["id"]),
                "quantity": "1",
                "variant": "regular",
                "next": "/?lang=he",
            },
        )
        expect(regular.status_code == 200, "regular challah was not added")
        expect('class="cart-count">2<' in regular.text, "the two challah versions should count as two loaves")
        challah_cart = client.get("/cart?lang=he")
        expect("חלה מחמצת" in challah_cart.text, "challah missing from the cart")
        expect("טבעונית" in challah_cart.text, "vegan challah missing from the cart")
        expect("רגילה" in challah_cart.text, "regular challah missing from the cart")
        expect(f"qty_{challah['id']}_vegan" in challah_cart.text, "vegan challah should be its own cart line")
        expect(f"qty_{challah['id']}_regular" in challah_cart.text, "regular challah should be its own cart line")
        client.post(
            "/cart/remove",
            data={
                "lang": "he",
                "delivery_date": day,
                "remove_line": f"{challah['id']}@vegan",
                f"qty_{challah['id']}_vegan": "1",
                f"qty_{challah['id']}_regular": "1",
            },
        )
        cleared_challah = client.post(
            "/cart/remove",
            data={
                "lang": "he",
                "delivery_date": day,
                "remove_line": f"{challah['id']}@regular",
                f"qty_{challah['id']}_regular": "1",
            },
        )
        expect("הסל ריק" in cleared_challah.text, "challah versions were not removed")

        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        rejected = client.post(
            "/api/v1/orders",
            json=customer("0501234567", day, product_id, 1),
            headers={"Origin": "https://evil.example"},
        )
        expect(rejected.status_code in (401, 403), "cross-site or anonymous order was accepted")

        become_guest(client)
        cloud_form = {
            "delivery_date": day,
            "qty_" + str(product_id): "1",
            "full_name": "",
            "phone": "0507000998",
            "email": "cloud.form@example.com",
            "fulfillment": "pickup",
            "pickup_point": "mevaseret-harotem",
            "payment_method": "cash",
            "lang": "en",
        }
        behind_https = client.post(
            "/checkout",
            data=cloud_form,
            headers={"Origin": "https://testserver", "X-Forwarded-Proto": "https"},
        )
        expect(behind_https.status_code == 400, "https checkout behind a proxy was rejected")
        expect("another site" not in behind_https.text, "the public https site was treated as another site")
        expect("Enter a name." in behind_https.text, "validation should still run after the origin check")
        plain_https = client.post(
            "/checkout",
            data=cloud_form,
            headers={"Origin": "https://testserver"},
        )
        expect("another site" in plain_https.text, "https origin on a direct http connection should be refused")

        invalid = client.post(
            "/checkout",
            data={
                "delivery_date": day,
                "qty_" + str(product_id): "1",
                "full_name": "",
                "phone": "0507000997",
                "email": "blank.name@example.com",
                "fulfillment": "pickup",
                "pickup_point": "mevaseret-harotem",
                "payment_method": "cash",
                "lang": "en",
            },
        )
        expect(invalid.status_code == 400, "blank name was accepted")
        expect("Enter a name." in invalid.text, "validation message missing")

        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        missing_auth = client.post("/api/v1/orders", json=customer("0505555555", day, product_id, 1))
        expect(missing_auth.status_code == 401, "anonymous API order was accepted")

        become_guest(client)
        created = client.post("/api/v1/orders", json=customer("0501111111", day, product_id, 1, "paybox"))
        expect(created.status_code == 200, created.text)
        body = created.json()
        order_number = body["order_number"]
        expect(order_number.startswith("BAKE-"), order_number)
        expect(body["status"] == "PAID", body["status"])
        expect(body["payment_method"] == "paybox", body["payment_method"])
        expect(body.get("payment_url", "") == "", "hosted payment URL should not be created")

        db = SessionLocal()
        try:
            stored = db.query(Order).filter_by(order_number=order_number).one()
            guest = (
                db.query(User)
                .join(Customer)
                .filter(Customer.is_guest.is_(True))
                .order_by(User.id.desc())
                .first()
            )
            expect(guest is not None, "guest user missing")
            expect(stored.customer_id == guest.customer_id, "order should use the signed-in customer")
            expect(stored.payment_method == "paybox", stored.payment_method)
            expect(stored.payment_url is None, "payment_url should stay empty")
            admin = db.query(User).filter_by(username="Admin").one()
            expect(admin.is_admin is True, "admin flag missing")
        finally:
            db.close()

        success = client.get(f"/order-success?order_id={order_number}&lang=en")
        expect("Order confirmed" in success.text, "confirmation copy missing")
        expect(f"Already rushing to bake order: {order_number}" in success.text, "confirmation headline missing")
        expect("PayBox" in success.text, "selected payment method missing from confirmation")
        expect("Noa Levi" in success.text, "customer name missing from confirmation")
        expect("My Orders" in success.text, "confirmation should link to order history")

        history = client.get("/orders?lang=en")
        expect(history.status_code == 200, "order history missing")
        expect("No orders yet." not in history.text, "history hid the order that was just placed")
        expect(order_number in history.text, "order number missing from history")
        expect(product_name in history.text, "ordered loaf missing from history")
        expect("Paid" not in history.text, "paid status should stay off the order history")
        expect("Order again" in history.text, "reorder action missing")
        hebrew_history = client.get("/orders?lang=he")
        expect("ההזמנות שלי" in hebrew_history.text, "hebrew history heading missing")
        expect("הזמנה חוזרת" in hebrew_history.text, "hebrew reorder action missing")
        expect(products[0]["name_he"] in hebrew_history.text, "hebrew history line missing")
        reordered = client.post(
            f"/orders/{order_number}/reorder",
            data={"lang": "en"},
            follow_redirects=False,
        )
        expect(reordered.status_code == 303, "reorder did not return to the cart")
        expect("/cart" in reordered.headers["location"], reordered.headers["location"])
        copied = client.get(reordered.headers["location"])
        expect("This past order is now in your cart." in copied.text, "reorder confirmation missing")
        expect(product_name in copied.text, "reordered loaf missing from the cart")

        other = client.post(
            "/checkout",
            data={
                "delivery_date": day,
                "qty_" + str(product_id): "1",
                "full_name": "Dana Cohen",
                "phone": "0502222222",
                "email": "dana@example.com",
                "address": "8 Allenby Street, Tel Aviv",
                "payment_method": "other",
                "payment_other": "Friends and family",
                "lang": "en",
            },
            follow_redirects=False,
        )
        expect(other.status_code == 303, "form checkout did not redirect")
        expect("/order-success" in other.headers["location"], other.headers["location"])
        other_page = client.get(other.headers["location"])
        expect("Order confirmed" in other_page.text, "guest form checkout did not confirm the order")
        expect("Already rushing to bake order:" in other_page.text, "guest confirmation headline missing")
        expect("Dana Cohen" in other_page.text, "guest customer name missing from confirmation")
        expect("Friends and family" in other_page.text, "other payment text missing")
        expect("8 Allenby Street, Tel Aviv" in other_page.text, "guest delivery address missing")

        blocked = client.post("/api/v1/orders", json=customer("0503333333", day, product_id, 1))
        expect(blocked.status_code == 400, "capacity was exceeded")
        cookie = next(item for item in products if "Cookie" in item["name_en"])
        cookie_order = client.post(
            "/api/v1/orders",
            json={
                **customer("0504444444", day, cookie["id"], 3),
                "email": "cookie@example.com",
                "full_name": "Cookie Buyer",
            },
        )
        expect(cookie_order.status_code == 200, cookie_order.text)
        after_cookie = client.get("/api/v1/slots?lang=en").json()
        expect(after_cookie[0]["remaining"] == 0, "a cookie order consumed bake capacity")
        sold_out_page = client.get(f"/?lang=en&date={day}")
        expect("Sold out" in sold_out_page.text, "sold-out label missing when the bake is full")
        expect("loaves left" not in sold_out_page.text, "remaining loaf count is still shown")
        expect("Add to cart" in sold_out_page.text, "items outside the bake should stay orderable")
        hebrew_full = client.get(f"/?lang=he&date={day}")
        expect("נגמר המלאי" in hebrew_full.text, "hebrew sold-out label missing")
        expect("נותרו" not in hebrew_full.text, "hebrew remaining count is still shown")
        full_reorder = client.post(f"/orders/{order_number}/reorder", data={"lang": "en"})
        expect(full_reorder.status_code == 400, "a full bake accepted another counted loaf")
        expect("This delivery is full." in full_reorder.text, "full bake message missing")
        cookie_number = cookie_order.json()["order_number"]
        cookie_again = client.post(
            f"/orders/{cookie_number}/reorder",
            data={"lang": "en"},
            follow_redirects=False,
        )
        expect(cookie_again.status_code == 303, "cookie reorder should ignore the full bake")
        cookie_cart = client.get(cookie_again.headers["location"])
        expect("Giant Brown-Butter Chocolate Chip Cookie" in cookie_cart.text, "reordered cookie missing")
        expect('class="cart-count">3<' in cookie_cart.text, "cookie reorder count missing")
        cleared = client.post(
            "/cart/remove",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(cookie["id"]),
                "qty_" + str(cookie["id"]): "3",
            },
            follow_redirects=False,
        )
        expect(cleared.status_code == 303, "reordered cookie was not removed")

        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        become_guest(client)
        hidden = client.get("/orders?lang=en")
        expect(order_number not in hidden.text, "another customer saw this order")
        expect("No orders yet." in hidden.text, "a new guest should start with an empty history")
        stolen = client.post(f"/orders/{order_number}/reorder", data={"lang": "en"})
        expect(stolen.status_code == 404, "another customer copied this order")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        missing_town = client.post(
            "/register",
            data={
                "username": "no_town",
                "password": "secret12",
                "full_name": "No Town",
                "phone": "0508888888",
                "email": "no.town@example.com",
                "fulfillment": "delivery",
                "lang": "en",
                "next": "/",
            },
        )
        expect(missing_town.status_code == 400, "registration without a town was accepted")
        expect("Choose a town we deliver to." in missing_town.text, "town error missing")
        registered = client.post(
            "/register",
            data={
                "username": "baker_noa",
                "password": "secret12",
                "full_name": "Noa Baker",
                "phone": "0506666666",
                "email": "noa.baker@example.com",
                "fulfillment": "delivery",
                "delivery_city": "neve-ilan",
                "street_address": "5 Bread Lane",
                "lang": "en",
                "next": "/",
            },
            follow_redirects=False,
        )
        expect(registered.status_code == 303, "registration did not redirect")
        signed_in = client.get("/?week=next&lang=en")
        expect("baker_noa" in signed_in.text, "registered username missing from header")
        client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(cookie["id"]),
                "quantity": "1",
                "next": "/",
            },
        )
        details = client.get("/cart?lang=en")
        expect('value="Noa Baker"' in details.text, "registered customer name was not prefilled")
        expect('value="0506666666"' in details.text, "registered customer phone was not prefilled")
        expect('value="neve-ilan" selected' in details.text, "registered delivery town was not prefilled")
        expect("5 Bread Lane" in details.text, "registered street was not prefilled")

        db = SessionLocal()
        try:
            linked = db.query(User).filter_by(username="baker_noa").one()
            expect(linked.customer_id is not None, "registered user missing customer link")
            expect(linked.customer.full_name == "Noa Baker", linked.customer.full_name)
            expect(linked.customer.phone == "0506666666", linked.customer.phone)
            expect(linked.customer.email == "noa.baker@example.com", linked.customer.email)
        finally:
            db.close()

        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        duplicate = client.post(
            "/register",
            data={
                "username": "other_noa",
                "password": "secret12",
                "full_name": "Other Noa",
                "phone": "0506666666",
                "email": "other.noa@example.com",
                "fulfillment": "delivery",
                "delivery_city": "har-adar",
                "street_address": "9 Other Street",
                "lang": "en",
                "next": "/",
            },
        )
        expect(duplicate.status_code == 400, "duplicate customer phone was accepted")
        expect("phone number already belongs" in duplicate.text, "duplicate phone message missing")

        bad_login = client.post(
            "/login",
            data={"username": "baker_noa", "password": "wrong-pass", "lang": "en", "next": "/"},
        )
        expect(bad_login.status_code == 400, "bad password was accepted")
        expect("Wrong username or password." in bad_login.text, "login error message missing")
        expect("banner-error" in bad_login.text, "login error should use error styling")

        client.post("/logout", data={"lang": "he"}, follow_redirects=False)
        hebrew_user = client.post(
            "/register",
            data={
                "username": "גיא_01",
                "password": "secret12",
                "full_name": "גיא מ",
                "phone": "0507777777",
                "email": "guy.he@example.com",
                "fulfillment": "pickup",
                "pickup_point": "mevaseret-harotem",
                "lang": "he",
                "next": "/",
            },
            follow_redirects=False,
        )
        expect(hebrew_user.status_code == 303, "Hebrew username registration failed")
        hebrew_home = client.get("/?lang=he")
        expect("גיא_01" in hebrew_home.text, "Hebrew username missing from header")
        hebrew_account = client.get("/account?lang=he")
        expect('value="pickup"' in hebrew_account.text and "checked" in hebrew_account.text, "pickup choice was not saved")
        expect('value="mevaseret-harotem" selected' in hebrew_account.text, "pickup point was not saved")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)

        good_login = client.post(
            "/login",
            data={"username": "baker_noa", "password": "secret12", "lang": "en", "next": "/"},
            follow_redirects=False,
        )
        expect(good_login.status_code == 303, "good login did not redirect")
        returned = client.get("/?week=next&lang=en")
        expect("Wonderful to see you again, baker_noa" in returned.text, "welcome message missing")
        returned_cart = client.get("/cart?lang=en")
        expect('value="Noa Baker"' in returned_cart.text, "returning user lost saved customer details")
        expect('value="noa.baker@example.com"' in returned_cart.text, "returning user lost saved email")
        account_page = client.get("/account?lang=en")
        expect(account_page.status_code == 200, "account page missing")
        expect("Change password" in account_page.text, "password form missing")
        wrong_password = client.post(
            "/account/password",
            data={
                "lang": "en",
                "current_password": "not-the-password",
                "new_password": "secret99",
                "confirm_password": "secret99",
            },
        )
        expect(wrong_password.status_code == 400, "wrong current password was accepted")
        expect("The current password is wrong." in wrong_password.text, "current password error missing")
        mismatch = client.post(
            "/account/password",
            data={
                "lang": "en",
                "current_password": "secret12",
                "new_password": "secret99",
                "confirm_password": "secret98",
            },
        )
        expect(mismatch.status_code == 400, "mismatched passwords were accepted")
        expect("The new passwords do not match." in mismatch.text, "password mismatch error missing")
        changed = client.post(
            "/account/password",
            data={
                "lang": "en",
                "current_password": "secret12",
                "new_password": "secret99",
                "confirm_password": "secret99",
            },
            follow_redirects=False,
        )
        expect(changed.status_code == 303, "password change failed")
        expect("password=1" in changed.headers["location"], changed.headers["location"])
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        changed_login = client.post(
            "/login",
            data={"username": "baker_noa", "password": "secret99", "lang": "en", "next": "/"},
            follow_redirects=False,
        )
        expect(changed_login.status_code == 303, "login with the new password failed")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)

        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        admin_login = client.post(
            "/login",
            data={"username": "Admin", "password": "bakery-admin-pass", "lang": "en", "next": "/"},
            follow_redirects=False,
        )
        expect(admin_login.status_code == 303, "admin login failed")
        expect("/admin" in admin_login.headers["location"], admin_login.headers["location"])
        home_as_admin = client.get("/?lang=en", follow_redirects=False)
        expect(home_as_admin.status_code == 302, "admin should not see the regular home")
        expect("/admin" in home_as_admin.headers["location"], home_as_admin.headers["location"])
        admin_page = client.get("/admin?lang=en")
        expect(admin_page.status_code == 200, "admin page missing")
        expect("Bakery desk" in admin_page.text, "admin desk copy missing")
        expect("Reports and work lists" in admin_page.text, "reports action missing")
        expect("Products" in admin_page.text, "products action missing")
        expect("Customers" in admin_page.text, "customers action missing")
        expect("/admin/orders" not in admin_page.text, "orders link should live under reports")

        orders_page = client.get("/admin/orders?lang=en")
        expect(orders_page.status_code == 200, "orders page missing")
        expect("BAKE-" in orders_page.text, "expected seeded orders on admin list")

        products_page = client.get("/admin/update-content?lang=en")
        expect(products_page.status_code == 200, "products page missing")
        expect("Edit" in products_page.text, "product edit link missing")
        expect("New product" in products_page.text, "new product link missing")
        expect("Weekly capacity" in products_page.text, "weekly capacity field missing")
        expect("Delete" in products_page.text, "delete product control missing")
        first_product = SessionLocal()
        try:
            product_id = first_product.query(Product).order_by(Product.id).first().id
        finally:
            first_product.close()
        product_edit = client.get(f"/admin/products/{product_id}?lang=en")
        expect(product_edit.status_code == 200, "product edit missing")
        expect("shared by all customers" in product_edit.text, "shared product limit field missing")
        expect("Include in the general capacity" in product_edit.text, "capacity flag missing")
        expect("Frozen product" in product_edit.text, "frozen flag missing")
        expect("Chilled product" in product_edit.text, "chilled flag missing")
        saved_product = client.post(
            f"/admin/products/{product_id}",
            data={
                "lang": "en",
                "name_en": "Admin Updated Loaf",
                "name_he": "כיכר מעודכנת",
                "description_en": "Updated by admin",
                "description_he": "עודכן על ידי מנהל",
                "ingredients_en": "flour water",
                "ingredients_he": "קמח מים",
                "price": "42.50",
                "fermentation_hours": "30",
                "image_url": "",
                "is_active": "1",
                "delivery_limit": "6",
                "counts_toward_capacity": "1",
            },
            follow_redirects=False,
        )
        expect(saved_product.status_code == 303, "product save failed")
        saved_check = SessionLocal()
        try:
            saved_row = saved_check.query(Product).filter(Product.id == product_id).one()
            expect(saved_row.delivery_limit == 6, "delivery limit was not saved")
            expect(saved_row.counts_toward_capacity is True, "capacity flag was cleared")
            expect(saved_row.is_frozen is False, "frozen flag was set without being checked")
            expect(saved_row.is_chilled is False, "chilled flag was set without being checked")
        finally:
            saved_check.close()

        created = client.post(
            "/admin/products",
            data={
                "lang": "en",
                "name_en": "Temporary Rye",
                "name_he": "שיפון זמני",
                "description_en": "",
                "description_he": "",
                "ingredients_en": "",
                "ingredients_he": "",
                "price": "18",
                "fermentation_hours": "0",
                "image_url": "",
                "is_active": "1",
                "counts_toward_capacity": "1",
            },
            follow_redirects=False,
        )
        expect(created.status_code == 303, "product create failed")
        created_path = created.headers["location"]
        expect("/admin/products/" in created_path, created_path)
        removed = client.post(
            created_path.split("?")[0] + "/delete",
            data={"lang": "en"},
            follow_redirects=False,
        )
        expect(removed.status_code == 303, "product delete failed")
        expect("deleted=1" in removed.headers["location"], removed.headers["location"])
        after_delete = client.get("/admin/update-content?deleted=1&lang=en")
        expect("Temporary Rye" not in after_delete.text, "deleted product still listed")
        expect("The product was removed from the menu." in after_delete.text, "delete notice missing")

        capacity_saved = client.post(
            "/admin/capacity",
            data={"lang": "en", "slot_capacity": "2", "report_aging_weeks": "8"},
            follow_redirects=False,
        )
        expect(capacity_saved.status_code == 303, "capacity save failed")
        capacity_page = client.get("/admin/update-content?capacity=1&lang=en")
        expect("Weekly capacity updated." in capacity_page.text, "capacity notice missing")
        capacity_bad = client.post(
            "/admin/capacity",
            data={"lang": "en", "slot_capacity": "lots", "report_aging_weeks": "8"},
            follow_redirects=False,
        )
        expect(capacity_bad.status_code == 400, "bad capacity was accepted")
        expect("whole number" in capacity_bad.text, "capacity error missing")

        users_page = client.get("/admin/change-password?lang=en")
        expect(users_page.status_code == 200, "users page missing")
        expect("baker_noa" in users_page.text, "registered user missing from admin list")
        db = SessionLocal()
        try:
            baker = db.query(User).filter_by(username="baker_noa").one()
            baker_id = baker.id
        finally:
            db.close()
        reset = client.post(
            f"/admin/users/{baker_id}/password",
            data={"lang": "en", "password": "newpass99"},
            follow_redirects=False,
        )
        expect(reset.status_code == 303, "password reset failed")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        relogin = client.post(
            "/login",
            data={"username": "baker_noa", "password": "newpass99", "lang": "en", "next": "/"},
            follow_redirects=False,
        )
        expect(relogin.status_code == 303, "login with reset password failed")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        admin_again = client.post(
            "/login",
            data={"username": "Admin", "password": "bakery-admin-pass", "lang": "en", "next": "/"},
            follow_redirects=False,
        )
        expect(admin_again.status_code == 303, "admin re-login failed")

        delivery_page = client.get("/admin/delivery-list?lang=en")
        expect(delivery_page.status_code == 200, "delivery list missing")
        expect("Delivery list" in delivery_page.text, "delivery heading missing")

        db = SessionLocal()
        try:
            order = db.query(Order).order_by(Order.id).first()
            expect(order is not None, "missing order for admin line edit")
            order_id = order.id
            item = order.items[0]
            item_id = item.id
            item_product_id = item.product_id
            item_price = item.unit_price
            baker = db.query(User).filter_by(username="baker_noa").one()
            baker_id = baker.id
            hebrew = db.query(User).filter_by(username="גיא_01").one()
            hebrew_id = hebrew.id
        finally:
            db.close()

        order_page = client.get(f"/admin/orders/{order_id}?lang=en")
        expect(order_page.status_code == 200, "order page missing")
        expect("Edit" in order_page.text and "Order lines" not in order_page.text, "order page should show the contents before editing")
        order_edit = client.get(f"/admin/orders/{order_id}?edit=1&lang=en")
        expect(order_edit.status_code == 200, "order edit page missing")
        expect("Order lines" in order_edit.text, "order line editor missing")
        from urllib.parse import urlencode

        saved_order = client.post(
            f"/admin/orders/{order_id}",
            content=urlencode(
                [
                    ("lang", "en"),
                    ("status", "PAID"),
                    ("payment_method", "bit"),
                    ("payment_other", ""),
                    ("notes", "Admin adjusted"),
                    ("item_id", str(item_id)),
                    ("item_product_id", str(item_product_id)),
                    ("item_quantity", "3"),
                    ("item_unit_price", f"{item_price:.2f}"),
                    ("new_product_id", str(product_id)),
                    ("new_quantity", "1"),
                    ("new_unit_price", ""),
                ]
            ),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            follow_redirects=False,
        )
        expect(saved_order.status_code == 303, "order line save failed")
        db = SessionLocal()
        try:
            updated = db.query(Order).filter_by(id=order_id).one()
            expect(updated.status.value == "PAID", "order status not updated")
            expect(len(updated.items) == 2, "expected existing + new order line")
            expect(sum(item.quantity for item in updated.items) == 4, "order quantities wrong")
        finally:
            db.close()

        promote = client.post(
            f"/admin/users/{baker_id}/role",
            data={"lang": "en", "is_admin": "1"},
            follow_redirects=False,
        )
        expect(promote.status_code == 303, "promote to admin failed")
        db = SessionLocal()
        try:
            expect(db.query(User).filter_by(id=baker_id).one().is_admin is True, "baker was not promoted")
        finally:
            db.close()
        demote = client.post(
            f"/admin/users/{baker_id}/role",
            data={"lang": "en"},
            follow_redirects=False,
        )
        expect(demote.status_code == 303, "demote admin failed")

        removed = client.post(
            f"/admin/users/{hebrew_id}/delete",
            data={"lang": "en"},
            follow_redirects=False,
        )
        expect(removed.status_code == 303, "user delete failed")
        db = SessionLocal()
        try:
            expect(db.query(User).filter_by(username="גיא_01").one_or_none() is None, "hebrew user still present")
        finally:
            db.close()

        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        cookie = next(item for item in products if "Cookie" in item["name_en"])
        anon = client.post(
            "/checkout",
            data={
                "delivery_date": day,
                "qty_" + str(cookie["id"]): "1",
                "full_name": "Anon Buyer",
                "phone": "0502010101",
                "email": "anon@example.com",
                "fulfillment": "delivery",
                "delivery_city": "har-adar",
                "street_address": "1 Hill Road",
                "payment_method": "cash",
                "lang": "en",
            },
            follow_redirects=False,
        )
        expect(anon.status_code == 303, "anonymous checkout did not place the order")
        expect("/order-success" in anon.headers["location"], anon.headers["location"])
        confirmed = client.get(anon.headers["location"])
        expect("Anon Buyer" in confirmed.text, "anonymous order name missing")
        expect("Delivery · Har Adar, 1 Hill Road" in confirmed.text, "anonymous delivery address missing")
        expect("Guest" in confirmed.text, "checkout should sign in the new guest")
        anon_orders = client.get("/orders?lang=en")
        expect(anon_orders.status_code == 200, "guest created at checkout cannot see the order")
        expect(cookie["name_en"] in anon_orders.text, "anonymous order missing from history")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        admin_gate = client.get("/admin?lang=en", follow_redirects=False)
        expect(admin_gate.status_code == 303, "admin desk should still ask for a sign-in")
        expect("/login" in admin_gate.headers["location"], admin_gate.headers["location"])

        become_guest(client)
        client.post(
            "/cart/add",
            data={
                "lang": "en",
                "delivery_date": day,
                "product_id": str(cookie["id"]),
                "quantity": "2",
                "next": f"/?date={day}&lang=en",
            },
            follow_redirects=False,
        )
        filled = client.get(f"/?date={day}&lang=en")
        expect('class="cart-count">2<' in filled.text, "guest cart should hold two loaves")
        client.post("/logout", data={"lang": "en"}, follow_redirects=False)
        become_guest(client)
        after_switch = client.get("/cart?lang=en")
        expect("Browse this week's bake" in after_switch.text, "cart must not follow another user")
        expect('class="cart-count">2<' not in after_switch.text, "previous user's cart count leaked")

    print("order flow ok")


if __name__ == "__main__":
    main()
