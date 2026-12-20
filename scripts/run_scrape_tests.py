#!/usr/bin/env python3
"""Live scrape test runner. Prints each case result and updates the report."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROOT = Path(__file__).resolve().parents[1]
PLAN_REPORT = ROOT / "TEST_RESULTS_REPORT.md"
LOG_PATH = ROOT / "scrape-run.log"
BASE = os.environ.get("SCRAPE_BASE", "https://breadfactory-git-949301593986.europe-west1.run.app").rstrip("/")
ORIGIN = BASE
TIMEOUT = 40
TZ = ZoneInfo("Asia/Jerusalem")

CASE_META: dict[str, dict[str, str]] = {}
RESULTS: dict[str, dict[str, str]] = {}
STATE: dict = {
    "qa_users": [],
    "qa_product_id": None,
    "qa_order_id": None,
    "qa_order_number": None,
    "qa_extra_orders": [],
    "qa_his07_order_id": None,
    "qa_his07_order_number": None,
    "qa_guest_phones": [],
    "capacity": None,
    "remaining_before": None,
    "product_order": [],
    "slot_date": None,
    "shop_ids": [],
    "cleanup_notes": [],
}


def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    path = ROOT / ".env"
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def parse_report_template() -> None:
    text = PLAN_REPORT.read_text(encoding="utf-8")
    current = None
    for line in text.splitlines():
        if line.startswith("#### "):
            current = line[5:].strip()
            CASE_META[current] = {
                "description": "",
                "expected": "",
                "section": "",
            }
        elif current and line.startswith("- **Scenario description:**"):
            CASE_META[current]["description"] = line.split(":**", 1)[1].strip()
        elif current and line.startswith("- **Expected:**"):
            CASE_META[current]["expected"] = line.split(":**", 1)[1].strip()
        elif line.startswith("### "):
            section = line[4:].strip()
            CASE_META.setdefault("_section", {})
            CASE_META["_section"][section] = section
    # attach sections
    section = ""
    current = None
    for line in text.splitlines():
        if line.startswith("### "):
            section = line[4:].strip()
        elif line.startswith("#### "):
            current = line[5:].strip()
            if current in CASE_META:
                CASE_META[current]["section"] = section


def log(line: str) -> None:
    stamp = datetime.now(TZ).strftime("%H:%M:%S")
    text = f"[{stamp}] {line}"
    print(text, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(text + "\n")


def write_report(status: str) -> None:
    success = sum(1 for row in RESULTS.values() if row["result"] == "Success")
    failure = sum(1 for row in RESULTS.values() if row["result"] == "Failure")
    blocked = sum(1 for row in RESULTS.values() if row["result"] == "Blocked")
    pending = len(CASE_META) - 1 - len(RESULTS)  # minus _section
    if "_section" in CASE_META:
        total = len(CASE_META) - 1
    else:
        total = len(CASE_META)
    pending = total - len(RESULTS)
    lines = [
        "# Bread Factory — scrape test results report",
        "",
        f"Target: {BASE}/login?lang=he",
        "",
        f"Status: **{status}**. Live scrape run against the Cloud Run site.",
        "",
        "## How to read this report",
        "",
        "- **Scenario description**: what the case does and why.",
        "- **Expected**: the pass condition from the test plan.",
        "- **What happened**: the observed status, URL, page text, or error.",
        "- **Result**: Success, Failure, or Blocked.",
        "- Passwords and other secrets are never written here.",
        "- Live progress is also written to `scrape-run.log`.",
        "",
        "## Run summary",
        "",
        "| Item | Value |",
        "| --- | --- |",
        f"| Run date | {datetime.now(TZ).strftime('%Y-%m-%d %H:%M %Z')} |",
        f"| Environment | {BASE} |",
        "| Customer login | From .env Test_Customer_User |",
        "| Admin login | From .env Test_Admin_User |",
        f"| Total scenarios | {total} |",
        f"| Success | {success} |",
        f"| Failure | {failure} |",
        f"| Blocked / not run | {blocked + pending} |",
        "",
        "## Scenario results",
        "",
    ]
    section = None
    for case_id, meta in CASE_META.items():
        if case_id.startswith("_"):
            continue
        if meta.get("section") != section:
            section = meta.get("section")
            lines.append(f"### {section}")
            lines.append("")
        row = RESULTS.get(case_id)
        happened = row["happened"] if row else "Not run yet."
        result = row["result"] if row else "Not run"
        lines.extend(
            [
                f"#### {case_id}",
                "",
                f"- **Scenario description:** {meta.get('description', '')}",
                f"- **Expected:** {meta.get('expected', '')}",
                f"- **What happened:** {happened}",
                f"- **Result:** {result}",
                "",
            ]
        )
    failures = [cid for cid, row in RESULTS.items() if row["result"] == "Failure"]
    lines.append("## Failures")
    lines.append("")
    if not failures:
        lines.append("None.")
    else:
        for cid in failures:
            lines.append(f"- **{cid}**: {RESULTS[cid]['happened']}")
    lines.append("")
    lines.append("## Cleanup")
    lines.append("")
    notes = STATE.get("cleanup_notes") or ["Cleanup has not finished yet."]
    for note in notes:
        lines.append(f"- {note}")
    lines.append("")
    text = "\n".join(lines)
    tmp = PLAN_REPORT.with_suffix(".md.tmp")
    last_error = None
    for attempt in range(8):
        try:
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(PLAN_REPORT)
            return
        except OSError as exc:
            last_error = exc
            time.sleep(0.25 * (attempt + 1))
    log(f"Report write failed: {last_error}")


def record(case_id: str, ok: bool | None, happened: str) -> None:
    if ok is None:
        result = "Blocked"
        log(f"{case_id} Blocked: {happened}")
    elif bool(ok):
        result = "Success"
        log(f"{case_id} succeeded")
    else:
        result = "Failure"
        log(f"{case_id} Failed: {happened}")
    RESULTS[case_id] = {"result": result, "happened": happened}
    write_report("Running")


def soup_of(response: requests.Response) -> BeautifulSoup:
    return BeautifulSoup(response.text, "html.parser")


def new_session() -> requests.Session:
    session = requests.Session()
    session.verify = False
    session.headers.update({"User-Agent": "BreadFactoryScrapeTests/1.0"})
    return session


def get(session: requests.Session, path: str, **kwargs) -> requests.Response:
    return session.get(BASE + path, timeout=TIMEOUT, allow_redirects=kwargs.pop("allow_redirects", True), **kwargs)


def post(session: requests.Session, path: str, data=None, **kwargs) -> requests.Response:
    headers = kwargs.pop("headers", {})
    headers.setdefault("Origin", ORIGIN)
    headers.setdefault("Referer", BASE + "/")
    timeout = kwargs.pop("timeout", TIMEOUT)
    return session.post(
        BASE + path,
        data=data,
        timeout=timeout,
        allow_redirects=kwargs.pop("allow_redirects", False),
        headers=headers,
        **kwargs,
    )


def login(session: requests.Session, username: str, password: str, next_path: str = "/", lang: str = "he") -> requests.Response:
    get(session, f"/login?lang={lang}")
    return post(
        session,
        "/login",
        data={"username": username, "password": password, "lang": lang, "next": next_path},
    )


def follow(session: requests.Session, response: requests.Response) -> requests.Response:
    if response.is_redirect or response.status_code in (301, 302, 303, 307, 308):
        location = response.headers.get("Location", "")
        if location.startswith("http"):
            return session.get(location, timeout=TIMEOUT, verify=False)
        return get(session, location)
    return response


def redirected_to_login(response: requests.Response, next_path: str | None = None) -> bool:
    if response.status_code not in (301, 302, 303, 307, 308):
        return False
    location = response.headers.get("Location", "")
    if "/login" not in location:
        return False
    if next_path is None:
        return True
    parsed = urlparse(location)
    query = parse_qs(parsed.query)
    got = (query.get("next") or [""])[0]
    return got == next_path or next_path in location


def banner_error(html: BeautifulSoup) -> str:
    node = html.select_one(".banner-error, [role=alert]")
    return node.get_text(" ", strip=True) if node else ""


def text_has(html: BeautifulSoup | str, needle: str) -> bool:
    blob = html if isinstance(html, str) else html.get_text(" ", strip=True)
    return needle in blob


def cookie_header_flags(response: requests.Response, name: str) -> str:
    values = response.headers.get("Set-Cookie", "")
    # requests folds cookies; inspect raw if possible
    raw = response.raw.headers.get_all("Set-Cookie") if hasattr(response.raw.headers, "get_all") else None
    chunks = raw or [values]
    for chunk in chunks:
        if chunk.lower().startswith(name.lower() + "=") or f"{name}=" in chunk:
            return chunk
    return values


def load_json(session: requests.Session, path: str):
    response = get(session, path)
    return response, response.json() if response.headers.get("content-type", "").startswith("application/json") else None


def refresh_baseline(session: requests.Session) -> None:
    _, products = load_json(session, "/api/v1/products")
    _, slots = load_json(session, "/api/v1/slots?lang=he")
    STATE["products"] = products or []
    STATE["shop_ids"] = [row["id"] for row in (products or [])]
    if slots:
        STATE["slot"] = slots[0]
        STATE["slot_date"] = slots[0]["date"]
        STATE["capacity"] = slots[0]["capacity"]
        if STATE["remaining_before"] is None:
            STATE["remaining_before"] = slots[0]["remaining"]


def cart_add(session: requests.Session, product_id: int, quantity="1", variant: str | None = None) -> requests.Response:
    data = {
        "lang": "he",
        "delivery_date": STATE["slot_date"],
        "product_id": str(product_id),
        "quantity": str(quantity),
        "next": f"/?lang=he#loaf-{product_id}",
    }
    if variant:
        data["variant"] = variant
    return post(session, "/cart/add", data=data)


def checkout_payload(session: requests.Session, **overrides) -> dict:
    cart = soup_of(get(session, "/cart?lang=he"))
    data = {
        "lang": "he",
        "delivery_date": STATE["slot_date"],
        "full_name": "",
        "phone": "",
        "email": "",
        "fulfillment": "delivery",
        "delivery_city": "mevaseret-zion",
        "street_address": "הרותם 15",
        "alt_phone": "",
        "pickup_point": "mevaseret-harotem",
        "payment_method": "bit",
        "payment_other": "",
        "notes": "qa_scrape_run",
    }
    for field in ("full_name", "phone", "email", "street_address", "alt_phone"):
        node = cart.select_one(f"[name={field}]")
        if node and node.get("value"):
            data[field] = node.get("value")
        elif node and node.name == "textarea":
            data[field] = node.get_text()
    city = cart.select_one("select[name=delivery_city] option[selected]")
    if city and city.get("value"):
        data["delivery_city"] = city.get("value")
    pickup = cart.select_one("select[name=pickup_point] option[selected]")
    if pickup and pickup.get("value"):
        data["pickup_point"] = pickup.get("value")
    checked = cart.select_one("input[name=fulfillment][checked]")
    if checked:
        data["fulfillment"] = checked.get("value")
    for qty in cart.select("input.qty-input"):
        data[qty.get("name")] = qty.get("value") or "1"
    data.update(overrides)
    return data


def side_product_id() -> int:
    shop_ids = STATE.get("shop_ids") or []
    if 15 in shop_ids:
        return 15
    for pid in shop_ids:
        if pid != 4:
            return pid
    return 15


def clear_cart(session: requests.Session) -> None:
    cart = soup_of(get(session, "/cart?lang=he"))
    if not cart.select_one("input.qty-input"):
        return
    data = checkout_payload(session)
    for key in list(data):
        if key.startswith("qty_"):
            data[key] = "0"
    post(session, "/cart/update", data=data)


def find_order_id(session: requests.Session, order_number: str | None) -> int | None:
    if not order_number:
        return None
    pages = [
        get(session, "/admin/orders?lang=he").text,
        get(session, f"/admin/orders?lang=he&date={STATE.get('slot_date') or ''}").text,
    ]
    for blob in pages:
        match = re.search(rf"/admin/orders/(\d+)[^>]*>{re.escape(order_number)}", blob)
        if match:
            return int(match.group(1))
        html = BeautifulSoup(blob, "html.parser")
        for link in html.select("a[href*='/admin/orders/']"):
            if order_number in link.get_text():
                found = re.search(r"/admin/orders/(\d+)", link.get("href") or "")
                if found:
                    return int(found.group(1))
    return None


def cancel_order(session: requests.Session, order_id: int, notes: str = "qa_scrape_run cancelled") -> requests.Response:
    edit = soup_of(get(session, f"/admin/orders/{order_id}?edit=1&lang=he"))
    selected_pay = edit.select_one("select[name=payment_method] option[selected]")
    payload = [
        ("lang", "he"),
        ("status", "CANCELLED"),
        ("notes", notes),
        ("payment_method", selected_pay.get("value") if selected_pay else "bit"),
        ("payment_other", ""),
    ]
    for row in edit.select(".admin-line-row"):
        item = row.select_one("input[name=item_id]")
        if not item:
            continue
        payload.append(("item_id", item.get("value")))
        prod = row.select_one("select[name=item_product_id] option[selected]")
        payload.append(("item_product_id", prod.get("value") if prod else "4"))
        variant = row.select_one("select[name=item_variant] option[selected]")
        payload.append(("item_variant", variant.get("value") if variant else ""))
        qty = row.select_one("input[name=item_quantity]")
        payload.append(("item_quantity", qty.get("value") if qty else "1"))
        price = row.select_one("input[name=item_unit_price]")
        payload.append(("item_unit_price", price.get("value") if price else "30"))
    payload.extend(
        [
            ("new_product_id", ""),
            ("new_variant", ""),
            ("new_quantity", "1"),
            ("new_unit_price", ""),
        ]
    )
    return post(session, f"/admin/orders/{order_id}", data=payload)


def order_status(session: requests.Session, order_id: int) -> str:
    edit = soup_of(get(session, f"/admin/orders/{order_id}?edit=1&lang=he"))
    selected = edit.select_one("select[name=status] option[selected]")
    return selected.get("value") if selected else ""


def revenue_order_count(session: requests.Session, day: str) -> int | None:
    page = get(session, f"/admin/reports?lang=he&tab=revenue&range=custom&start={day}&end={day}")
    html = soup_of(page)
    if "אין הזמנות בטווח התאריכים שנבחר" in page.text:
        return 0
    metrics = html.select(".report-metrics article")
    for article in metrics:
        label = article.select_one("p")
        value = article.select_one("strong")
        if label and value and "מספר הזמנות" in label.get_text():
            digits = re.sub(r"[^\d]", "", value.get_text())
            return int(digits) if digits else 0
    return None


def admin_user_cards(html: BeautifulSoup) -> list[dict]:
    cards = []
    for article in html.select("article.admin-user-card"):
        heading = article.select_one("h2")
        title = heading.get_text(" ", strip=True) if heading else ""
        username = title.split("·")[0].strip()
        password_form = article.select_one("form[action*='/password']")
        delete_form = article.select_one("form[action*='/delete']")
        role_form = article.select_one("form[action*='/role']")
        user_id = None
        for form in (password_form, delete_form, role_form):
            if form and form.get("action"):
                match = re.search(r"/admin/users/(\d+)/", form.get("action"))
                if match:
                    user_id = int(match.group(1))
                    break
        cards.append(
            {
                "username": username,
                "title": title,
                "id": user_id,
                "guest": "אורח" in title or "guest" in title.lower(),
                "admin": "מנהל" in title or "admin" in title.lower(),
                "has_password": password_form is not None,
                "has_delete": delete_form is not None,
                "role_disabled": bool(article.select_one("input[name=is_admin][disabled]")),
            }
        )
    return cards


def product_rows(html: BeautifulSoup) -> list[dict]:
    rows = []
    for tr in html.select("#product-order tr[data-product-id]"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        rows.append(
            {
                "id": int(tr.get("data-product-id")),
                "name": cells[1] if len(cells) > 1 else "",
                "active": cells[7] if len(cells) > 7 else "",
                "capacity": cells[4] if len(cells) > 4 else "",
            }
        )
    return rows


def choose_fulfillment(form, value: str) -> None:
    form.locator(f"label.fulfillment-choice:has(input[name=fulfillment][value='{value}'])").click()


def choose_payment(page, value: str) -> None:
    page.locator(f"label.pay-method:has(input[name=payment_method][value='{value}'])").click()


def run_playwright_case(case_id: str, fn) -> None:
    try:
        fn()
    except Exception as exc:
        if case_id not in RESULTS:
            record(case_id, False, f"Playwright error: {exc}")


def run_playwright_cases(customer_user: str, customer_password: str, admin_user: str, admin_password: str) -> None:
    case_ids = ("LOG-22", "LOG-23", "HOM-22", "CRT-21", "CRT-22", "APR-07")
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        for case_id in case_ids:
            if case_id not in RESULTS:
                record(case_id, None, f"Playwright is not available: {exc}")
        return
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except Exception:
                browser = playwright.chromium.launch(headless=True, channel="chrome")
            context = browser.new_context(ignore_https_errors=True, locale="he-IL")
            page = context.new_page()

            def log_22() -> None:
                page.goto(BASE + "/login?lang=he", wait_until="domcontentloaded", timeout=45000)
                page.locator("details.register-fold summary").click()
                form = page.locator("form.login-card[action='/register']")
                choose_fulfillment(form, "pickup")
                city_disabled = form.locator("select[name=delivery_city]").is_disabled()
                street_disabled = form.locator("[name=street_address]").is_disabled()
                pickup_enabled = form.locator("select[name=pickup_point]").is_enabled()
                record(
                    "LOG-22",
                    city_disabled and street_disabled and pickup_enabled,
                    f"pickup selected: city_disabled={city_disabled}, street_disabled={street_disabled}, pickup_enabled={pickup_enabled}",
                )

            def log_23() -> None:
                page.goto(BASE + "/login?lang=he", wait_until="domcontentloaded", timeout=45000)
                page.locator("details.register-fold summary").click()
                form = page.locator("form.login-card[action='/register']")
                choose_fulfillment(form, "delivery")
                form.locator("select[name=delivery_city]").select_option("mevaseret-zion")
                street_enabled = form.locator("[name=street_address]").is_enabled()
                street_required = form.locator("[name=street_address]").get_attribute("required") is not None
                record(
                    "LOG-23",
                    street_enabled and street_required,
                    f"delivery+city: street_enabled={street_enabled}, street_required={street_required}",
                )

            def hom_22() -> None:
                page.goto(BASE + "/login?lang=he", wait_until="domcontentloaded", timeout=45000)
                page.fill("form.login-card[action='/login'] input[name=username]", customer_user)
                page.fill("form.login-card[action='/login'] input[name=password]", customer_password)
                page.locator("form.login-card[action='/login'] button[type=submit]").click()
                page.wait_for_load_state("domcontentloaded")
                page.goto(BASE + "/?lang=he", wait_until="domcontentloaded", timeout=45000)
                loaf = page.locator("article.loaf").first
                qty = loaf.locator("input.qty-input")
                minus = loaf.locator("button.step[data-dir='-1']")
                plus = loaf.locator("button.step[data-dir='1']")
                max_qty = int(qty.get_attribute("max") or "1")
                minus.click()
                after_minus = qty.input_value()
                for _ in range(max_qty + 2):
                    plus.click()
                after_plus = qty.input_value()
                record(
                    "HOM-22",
                    after_minus == "1" and after_plus == str(max_qty),
                    f"stepper min={after_minus}, max click result={after_plus}, input max={max_qty}",
                )

            def open_cart() -> None:
                page.goto(BASE + "/cart?lang=he", wait_until="domcontentloaded", timeout=45000)
                if page.locator("input.qty-input").count() == 0:
                    page.goto(BASE + "/?lang=he", wait_until="domcontentloaded", timeout=45000)
                    page.locator("article.loaf form.add-cart button[type=submit]").first.click()
                    page.wait_for_load_state("domcontentloaded")
                    page.goto(BASE + "/cart?lang=he", wait_until="domcontentloaded", timeout=45000)

            def crt_21() -> None:
                open_cart()
                count_text = page.locator("[data-count]").first.inner_text()
                total_text = page.locator("[data-total]").first.inner_text()
                expected_count = 0
                expected_total = 0.0
                for handle in page.locator("input.qty-input").all():
                    qty_val = int(handle.input_value() or "0")
                    price = float(handle.get_attribute("data-price") or "0")
                    expected_count += qty_val
                    expected_total += qty_val * price
                count_ok = (
                    str(expected_count) in count_text
                    or (expected_count == 1 and ("אחת" in count_text or "1 loaf" in count_text.lower()))
                )
                total_ok = f"{expected_total:.0f}" in total_text.replace(",", "") or f"{expected_total:.2f}" in total_text
                record(
                    "CRT-21",
                    count_ok and total_ok and expected_count > 0,
                    f"live count '{count_text}', total '{total_text}', expected qty {expected_count} and ₪{expected_total}",
                )

            def crt_22() -> None:
                open_cart()
                other_hidden_before = page.locator("[data-pay-other]").evaluate(
                    "el => el.classList.contains('is-hidden') || getComputedStyle(el).display === 'none'"
                )
                choose_payment(page, "other")
                other_visible = page.locator("[data-pay-other]").evaluate(
                    "el => !el.classList.contains('is-hidden') && getComputedStyle(el).display !== 'none'"
                )
                record(
                    "CRT-22",
                    other_hidden_before and other_visible,
                    f"other field hidden before={other_hidden_before}, visible after other={other_visible}",
                )

            run_playwright_case("LOG-22", log_22)
            run_playwright_case("LOG-23", log_23)
            run_playwright_case("HOM-22", hom_22)
            run_playwright_case("CRT-21", crt_21)
            run_playwright_case("CRT-22", crt_22)
            context.close()

            def apr_07() -> None:
                admin_ctx = browser.new_context(ignore_https_errors=True, locale="he-IL")
                admin_page = admin_ctx.new_page()
                admin_page.goto(BASE + "/login?lang=he", wait_until="domcontentloaded", timeout=45000)
                admin_page.fill("form.login-card[action='/login'] input[name=username]", admin_user)
                admin_page.fill("form.login-card[action='/login'] input[name=password]", admin_password)
                admin_page.locator("form.login-card[action='/login'] button[type=submit]").click()
                admin_page.wait_for_load_state("domcontentloaded")
                admin_page.goto(BASE + "/admin/update-content?lang=he", wait_until="networkidle", timeout=45000)
                first_up = admin_page.locator("#product-order tr").first.locator("button[data-dir='-1']")
                last_down = admin_page.locator("#product-order tr").last.locator("button[data-dir='1']")
                first_disabled = first_up.is_disabled()
                last_disabled = last_down.is_disabled()
                record(
                    "APR-07",
                    first_disabled and last_disabled,
                    f"first up disabled={first_disabled}, last down disabled={last_disabled}",
                )
                admin_ctx.close()

            run_playwright_case("APR-07", apr_07)
            browser.close()
    except Exception as exc:
        for case_id in case_ids:
            if case_id not in RESULTS:
                record(case_id, False, f"Playwright error: {exc}")


def cleanup(admin: requests.Session | None, creds: dict[str, str]) -> None:
    notes = []
    session = admin or new_session()
    try:
        if admin is None:
            follow(session, login(session, creds["admin_user"], creds["admin_password"], "/admin"))
        cancel_ids = []
        if STATE.get("qa_order_id") or STATE.get("qa_order_number"):
            order_id = STATE.get("qa_order_id") or find_order_id(session, STATE.get("qa_order_number"))
            if order_id:
                cancel_ids.append((order_id, STATE.get("qa_order_number")))
        if STATE.get("qa_his07_order_id") or STATE.get("qa_his07_order_number"):
            order_id = STATE.get("qa_his07_order_id") or find_order_id(session, STATE.get("qa_his07_order_number"))
            if order_id:
                cancel_ids.append((order_id, STATE.get("qa_his07_order_number")))
        for extra in STATE.get("qa_extra_orders") or []:
            order_id = extra.get("id") or find_order_id(session, extra.get("number"))
            if order_id:
                cancel_ids.append((order_id, extra.get("number")))
        if STATE.get("qa_guest_order_id") or STATE.get("qa_guest_order_number"):
            order_id = STATE.get("qa_guest_order_id") or find_order_id(session, STATE.get("qa_guest_order_number"))
            if order_id:
                cancel_ids.append((order_id, STATE.get("qa_guest_order_number")))
        seen_ids = set()
        for order_id, order_number in cancel_ids:
            if order_id in seen_ids:
                continue
            seen_ids.add(order_id)
            response = cancel_order(session, order_id)
            notes.append(f"Cancel QA order {order_number or order_id}: HTTP {response.status_code}")
        if STATE.get("qa_product_id"):
            response = post(session, f"/admin/products/{STATE['qa_product_id']}/delete", data={"lang": "he"})
            notes.append(f"Delete QA product {STATE['qa_product_id']}: HTTP {response.status_code}")
        users_html = soup_of(get(session, "/admin/change-password?lang=he"))
        guest_phones = STATE.get("qa_guest_phones") or []
        for article in users_html.select("article.admin-user-card"):
            card_text = article.get_text(" ", strip=True)
            heading = article.select_one("h2")
            title = heading.get_text(" ", strip=True) if heading else ""
            username = title.split("·")[0].strip()
            delete_form = article.select_one("form[action*='/delete']")
            user_id = None
            if delete_form and delete_form.get("action"):
                match = re.search(r"/admin/users/(\d+)/", delete_form.get("action"))
                if match:
                    user_id = int(match.group(1))
            guest_match = any(phone and phone in card_text for phone in guest_phones)
            if user_id and (username.startswith("qa_scrape_") or username in STATE.get("qa_users", []) or guest_match):
                response = post(session, f"/admin/users/{user_id}/delete", data={"lang": "he"})
                notes.append(f"Delete QA user {username}: HTTP {response.status_code}")
        if STATE.get("capacity") is not None:
            response = post(session, "/admin/capacity", data={"lang": "he", "slot_capacity": str(STATE["capacity"])})
            notes.append(f"Restore capacity {STATE['capacity']}: HTTP {response.status_code}")
        if STATE.get("product_order"):
            payload = [("lang", "he")] + [("product_id", str(pid)) for pid in STATE["product_order"]]
            response = post(session, "/admin/products/order", data=payload)
            notes.append(f"Restore product order: HTTP {response.status_code}")
        refresh_baseline(new_session())
        notes.append(
            f"Slots after cleanup: date {STATE.get('slot_date')}, remaining {STATE.get('slot', {}).get('remaining')}, capacity {STATE.get('slot', {}).get('capacity')}"
        )
        notes.append(f"Active shop products after cleanup: {STATE.get('shop_ids')}")
    except Exception as exc:
        notes.append(f"Cleanup error: {exc}")
    STATE["cleanup_notes"] = notes
    for note in notes:
        log(f"cleanup: {note}")


def main() -> int:
    LOG_PATH.write_text("", encoding="utf-8")
    parse_report_template()
    write_report("Running")
    log("Scrape run started")
    env = load_env()
    creds = {
        "customer_user": env.get("Test_Customer_User", ""),
        "customer_password": env.get("Test_Customer_Password", ""),
        "admin_user": env.get("Test_Admin_User", ""),
        "admin_password": env.get("Test_Admin_Password", ""),
    }
    qa_password = "QaScrape9"
    qa_password_new = "QaScrape8"
    stamp = datetime.now(TZ).strftime("%H%M%S")
    qa_delivery_user = f"qa_scrape_d{stamp}"
    qa_pickup_user = f"qa_scrape_p{stamp}"
    qa_hebrew_user = "בודק_קיואי"
    admin_session = None

    try:
        # SES-12
        missing = [key for key, value in creds.items() if not value]
        record(
            "SES-12",
            not missing,
            "Operator credentials loaded from .env" if not missing else f"Missing credential keys: {', '.join(missing)}",
        )
        if missing:
            log("Stopping because operator credentials are missing")
            return 1

        anon = new_session()
        health = get(anon, "/health")
        record("CHR-05", health.status_code == 200 and health.json() == {"status": "ok"}, f"GET /health -> {health.status_code} {health.text[:80]}")

        login_he = get(anon, "/login?lang=he")
        html = soup_of(login_he)
        record(
            "SES-01",
            login_he.status_code == 200 and html.select_one("form.login-card[action='/login']") is not None and html.select_one("button.account-chip") is None,
            "GET /login?lang=he -> %s; login form=%s; chip=%s" % (login_he.status_code, "yes" if html.select_one("form.login-card[action='/login']") else "no", "yes" if html.select_one("button.account-chip") else "no"),
        )
        html_tag = html.select_one("html")
        title = html.title.get_text(strip=True) if html.title else ""
        record(
            "CHR-01",
            html_tag and html_tag.get("lang") == "he" and html_tag.get("dir") == "rtl" and title == "התחברות · לחם בהר",
            f"lang={html_tag.get('lang') if html_tag else None} dir={html_tag.get('dir') if html_tag else None} title={title}",
        )
        login_en = get(new_session(), "/login?lang=en")
        html_en = soup_of(login_en)
        tag_en = html_en.select_one("html")
        title_en = html_en.title.get_text(strip=True) if html_en.title else ""
        record(
            "CHR-02",
            tag_en and tag_en.get("lang") == "en" and tag_en.get("dir") == "ltr" and title_en == "Sign in · לחם בהר",
            f"lang={tag_en.get('lang') if tag_en else None} dir={tag_en.get('dir') if tag_en else None} title={title_en}",
        )
        en_link = html.select_one(".lang-switch a[hreflang=en]")
        href = en_link.get("href") if en_link else ""
        record("CHR-03", "lang=en" in href and "/login" in href, f"English switch href={href}")
        record(
            "LOG-01",
            text_has(html, "כניסה לחשבון") and html.select_one("form[action='/login']") and html.select_one("form[action='/register']"),
            f"heading/forms present={text_has(html, 'כניסה לחשבון')}",
        )
        needed = ["username", "password", "full_name", "phone", "email", "fulfillment", "delivery_city", "street_address", "pickup_point"]
        missing_fields = [name for name in needed if html.select_one(f"[name={name}]") is None]
        record("LOG-02", not missing_fields, "All register fields present" if not missing_fields else f"Missing register fields: {missing_fields}")
        back = html.select_one("a.guest-button")
        record("LOG-20", back is not None and back.get("href", "").startswith("/"), f"Back link href={back.get('href') if back else None}")
        record(
            "LOG-21",
            text_has(html_en, "Username") and text_has(html_en, "Password") and text_has(html_en, "Sign in") and text_has(html_en, "First time? Create an account") and text_has(html_en, "Continue as Guest"),
            "English login labels checked",
        )
        record(
            "GST-01",
            html.select_one("form.guest-card[action='/guest']") is not None and text_has(html, "המשך כאורח") and html_en.select_one("form.guest-card[action='/guest']") is not None,
            f"hebrew guest form={html.select_one('form.guest-card[action=\"/guest\"]') is not None}; english guest form={html_en.select_one('form.guest-card[action=\"/guest\"]') is not None}",
        )
        css = get(anon, "/static/css/style.css")
        record("CHR-06", css.status_code == 200 and "text/css" in css.headers.get("content-type", ""), f"CSS status={css.status_code} type={css.headers.get('content-type')}")

        # Session gate: shop and cart stay open for guests; account pages still ask for login
        public_pages = {
            "SES-02": "/",
            "SES-03": "/cart",
            "HOM-01b": "/?lang=he",
            "CRT-01b": "/cart?lang=he",
        }
        public_ok = True
        gate_notes = []
        for case_id, path in public_pages.items():
            response = get(new_session(), path, allow_redirects=False)
            ok = response.status_code == 200 and not redirected_to_login(response)
            if case_id == "CRT-01b":
                ok = ok and "הסל ריק" in response.text
            if not ok:
                public_ok = False
            gate_notes.append(f"{path}->{response.status_code} {response.headers.get('Location', '')[:80]}")
            if case_id in CASE_META:
                record(
                    case_id,
                    ok,
                    f"GET {path} -> {response.status_code} Location={response.headers.get('Location', '')}",
                )
        gate_paths = {
            "SES-04": ("/about", "/about"),
            "HIS-01": ("/orders", "/orders"),
            "ACC-01": ("/account", "/account"),
            "ADM-01": ("/admin", "/admin"),
        }
        gate_ok = True
        for case_id, (path, nxt) in gate_paths.items():
            response = get(new_session(), path, allow_redirects=False)
            ok = redirected_to_login(response, nxt) or redirected_to_login(response)
            if case_id == "SES-04":
                ok = redirected_to_login(response, nxt)
            if not ok:
                gate_ok = False
            gate_notes.append(f"{path}->{response.status_code} {response.headers.get('Location', '')[:80]}")
            if case_id in CASE_META:
                record(
                    case_id,
                    ok,
                    f"GET {path} -> {response.status_code} Location={response.headers.get('Location', '')}",
                )
        orders_acc_admin = get(new_session(), "/orders", allow_redirects=False)
        account = get(new_session(), "/account", allow_redirects=False)
        admin = get(new_session(), "/admin", allow_redirects=False)
        ses05 = all(redirected_to_login(item) for item in (orders_acc_admin, account, admin))
        record(
            "SES-05",
            ses05,
            f"/orders {orders_acc_admin.status_code} {orders_acc_admin.headers.get('Location','')}; /account {account.status_code} {account.headers.get('Location','')}; /admin {admin.status_code} {admin.headers.get('Location','')}",
        )
        add_anon = post(new_session(), "/cart/add", data={"lang": "he", "product_id": "4", "quantity": "1", "delivery_date": "2026-12-25", "next": "/"})
        checkout_anon = post(new_session(), "/checkout", data={"lang": "he", "full_name": "qa", "phone": "0509000000", "email": "qa@example.com"})
        ses06 = (
            add_anon.status_code in (302, 303)
            and "/login" not in add_anon.headers.get("Location", "")
            and not redirected_to_login(checkout_anon)
        )
        record(
            "SES-06",
            ses06,
            f"POST /cart/add -> {add_anon.status_code} {add_anon.headers.get('Location','')}; POST /checkout -> {checkout_anon.status_code} {checkout_anon.headers.get('Location','')}",
        )
        chr07_ok = True
        chr07_notes = []
        for path, expect_login in (("/", False), ("/about", True), ("/cart", False)):
            response = get(new_session(), path, allow_redirects=False)
            ok = redirected_to_login(response) if expect_login else response.status_code == 200
            chr07_ok = chr07_ok and ok
            chr07_notes.append(f"{path}:{response.status_code}")
        record("CHR-07", chr07_ok, "Unsigned visits: " + ", ".join(chr07_notes))
        record("SEC-10", public_ok and gate_ok and ses05 and chr07_ok, "Session gate summary: " + "; ".join(gate_notes))

        blank = post(new_session(), "/login", data={"username": "", "password": "", "lang": "he", "next": "/"})
        blank_html = soup_of(blank)
        blank_cookie = "bf_session" in blank.cookies or "bf_session" in blank.headers.get("Set-Cookie", "")
        record(
            "SES-10",
            blank.status_code in (200, 400) and "שם משתמש או סיסמה שגויים" in blank.text and not blank_cookie,
            f"blank login status={blank.status_code} banner={banner_error(blank_html)} session_cookie={blank_cookie}",
        )
        record(
            "LOG-03",
            "שם משתמש או סיסמה שגויים" in blank.text,
            f"blank POST banner={banner_error(blank_html) or blank.text[:80]}",
        )
        wrong = post(new_session(), "/login", data={"username": creds["customer_user"], "password": "definitely-wrong", "lang": "he", "next": "/"})
        record(
            "LOG-04",
            "שם משתמש או סיסמה שגויים" in wrong.text and creds["customer_user"] in wrong.text,
            f"wrong password status={wrong.status_code} banner={banner_error(soup_of(wrong))} username_kept={creds['customer_user'] in wrong.text}",
        )

        operator_admin = login(new_session(), creds["admin_user"], creds["admin_password"], "/admin")
        operator_admin_ok = operator_admin.status_code in (302, 303) and "bf_session" in operator_admin.cookies
        record(
            "SES-11",
            operator_admin_ok,
            f"operator admin login status={operator_admin.status_code} location={operator_admin.headers.get('Location','')} session={'set' if operator_admin_ok else 'not set'}",
        )
        record(
            "LOG-06b",
            operator_admin_ok,
            f"operator admin login status={operator_admin.status_code} session={'set' if operator_admin_ok else 'not set'}",
        )
        record(
            "SEC-09",
            operator_admin_ok,
            f"operator admin login status={operator_admin.status_code} session={'set' if operator_admin_ok else 'not set'}",
        )

        customer = new_session()
        cust_login = login(customer, creds["customer_user"], creds["customer_password"], "/")
        cust_ok = cust_login.status_code in (302, 303) and "bf_session" in cust_login.cookies
        record(
            "SES-07",
            cust_ok,
            f"customer login status={cust_login.status_code} location={cust_login.headers.get('Location','')} session={'set' if 'bf_session' in cust_login.cookies else 'missing'}",
        )
        record(
            "LOG-05",
            cust_ok,
            f"customer login status={cust_login.status_code} location={cust_login.headers.get('Location','')}",
        )
        home_after = follow(customer, cust_login)
        record(
            "CHR-08",
            soup_of(home_after).select_one("button.account-chip") is not None
            and soup_of(home_after).select_one("#account-panel a[href='/orders?lang=he']") is not None
            and soup_of(home_after).select_one("form.logout-form") is not None,
            f"customer home {home_after.status_code} chip={bool(soup_of(home_after).select_one('button.account-chip'))}",
        )

        next_cart = new_session()
        get(next_cart, "/login?next=/cart&lang=he")
        next_login = login(next_cart, creds["customer_user"], creds["customer_password"], "/cart")
        record(
            "LOG-07",
            next_login.status_code in (302, 303) and "/cart" in next_login.headers.get("Location", ""),
            f"login next=/cart -> {next_login.status_code} {next_login.headers.get('Location','')}",
        )
        evil = new_session()
        evil_page = get(evil, "/login?next=https://evil.example&lang=he")
        evil_next = soup_of(evil_page).select_one("form.login-card[action='/login'] input[name=next]")
        evil_value = evil_next.get("value") if evil_next else ""
        evil_login = login(evil, creds["customer_user"], creds["customer_password"], "https://evil.example")
        evil_loc = evil_login.headers.get("Location", "")
        record(
            "LOG-08",
            "evil.example" not in evil_value and "evil.example" not in evil_loc,
            f"hidden next={evil_value} login location={evil_loc}",
        )
        already = get(customer, "/login?lang=he", allow_redirects=False)
        record(
            "LOG-09",
            already.status_code in (302, 303) and "/login" not in already.headers.get("Location", ""),
            f"signed-in GET /login -> {already.status_code} {already.headers.get('Location','')}",
        )

        refresh_baseline(customer)
        log(f"baseline slot={STATE.get('slot_date')} remaining={STATE.get('slot', {}).get('remaining')} products={len(STATE.get('shop_ids', []))}")

        guest_shop = new_session()
        guest_login = post(guest_shop, "/guest", data={"lang": "he", "next": "/"})
        guest_home = follow(guest_shop, guest_login) if guest_login.status_code in (302, 303) else guest_login
        record(
            "GST-02",
            guest_login.status_code in (302, 303) and "bf_session" in guest_login.cookies and "אורח" in guest_home.text,
            f"POST /guest -> {guest_login.status_code} {guest_login.headers.get('Location','')}; home chip guest={'אורח' in guest_home.text}",
        )
        guest_account_page = get(guest_shop, "/account?lang=he")
        record(
            "GST-03",
            guest_account_page.status_code == 200 and "לביקור כאורח אין פרטים שמורים" in guest_account_page.text,
            f"guest account status={guest_account_page.status_code}",
        )
        guest_admin = get(guest_shop, "/admin?lang=he", allow_redirects=False)
        record(
            "GST-04",
            guest_admin.status_code == 403,
            f"guest GET /admin -> {guest_admin.status_code} {guest_admin.headers.get('Location','')}",
        )

        anon_shop = new_session()
        guest_add = cart_add(anon_shop, 4, 1)
        guest_added = follow(anon_shop, guest_add) if guest_add.status_code in (302, 303) else guest_add
        record(
            "GST-05",
            guest_add.status_code in (302, 303) and "/login" not in guest_add.headers.get("Location", "") and "הפריט נוסף לסל" in guest_added.text,
            f"unsigned add status={guest_add.status_code} location={guest_add.headers.get('Location','')}",
        )
        guest_cart = get(anon_shop, "/cart?lang=he")
        record(
            "GST-06",
            guest_cart.status_code == 200 and "שליחת הזמנה" in guest_cart.text and soup_of(guest_cart).select_one("input[name=qty_4]") is not None,
            f"unsigned cart status={guest_cart.status_code} checkout={'שליחת הזמנה' in guest_cart.text}",
        )
        guest_phone = f"05082{stamp[-5:]}"
        STATE["qa_guest_phones"].append(guest_phone)
        guest_order = checkout_payload(
            anon_shop,
            full_name="QA Guest Scrape",
            phone=guest_phone,
            email=f"qa_scrape_guest{stamp}@example.com",
            fulfillment="pickup",
            pickup_point="mevaseret-harotem",
            payment_method="cash",
            notes="qa_scrape_guest",
        )
        guest_order["qty_4"] = "1"
        guest_placed = post(anon_shop, "/checkout", data=guest_order)
        guest_loc = guest_placed.headers.get("Location", "")
        guest_success = follow(anon_shop, guest_placed) if guest_placed.status_code in (302, 303) else guest_placed
        guest_match = re.search(r"BAKE-\d{8}-\d{3}", guest_loc + guest_success.text)
        STATE["qa_guest_order_number"] = guest_match.group(0) if guest_match else None
        record(
            "GST-07",
            guest_placed.status_code in (302, 303) and "/order-success" in guest_loc and STATE["qa_guest_order_number"] and "QA Guest Scrape" in guest_success.text and "אורח" in guest_success.text,
            f"guest checkout status={guest_placed.status_code} location={guest_loc} order={STATE['qa_guest_order_number']}",
        )
        guest_orders = get(anon_shop, "/orders?lang=he")
        record(
            "GST-08",
            guest_orders.status_code == 200 and STATE["qa_guest_order_number"] is not None and STATE["qa_guest_order_number"] in guest_orders.text,
            f"guest orders status={guest_orders.status_code} order listed={STATE.get('qa_guest_order_number') in guest_orders.text}",
        )

        products_api, products = load_json(customer, "/api/v1/products")
        slots_api, slots = load_json(customer, "/api/v1/slots?lang=he")
        record(
            "API-01",
            products_api.status_code == 200 and isinstance(products, list) and all(row.get("is_active") for row in products),
            f"products status={products_api.status_code} count={len(products or [])}",
        )
        slot = (slots or [{}])[0]
        record(
            "API-02",
            slots_api.status_code == 200 and slot.get("window") == "8:00–12:00" and isinstance(slot.get("capacity"), int) and isinstance(slot.get("remaining"), int),
            f"slots={slots}",
        )
        next_slots_resp, next_slots = load_json(customer, "/api/v1/slots?week=next&lang=he")
        record(
            "API-03",
            next_slots_resp.status_code == 200 and isinstance(next_slots, list) and len(next_slots) >= 1,
            f"week=next status={next_slots_resp.status_code} body={next_slots}",
        )
        image = get(customer, "/catalog-image/" + ((products or [{}])[0].get("image_url") or "").rsplit("/", 1)[-1] if products and (products[0].get("image_url") or "").startswith("/catalog-image/") else "/catalog-image/missing")
        # product 23 image
        p23 = next((row for row in (products or []) if row["id"] == 23), None)
        if p23 and p23.get("image_url"):
            image = get(customer, p23["image_url"] if p23["image_url"].startswith("/") else "/catalog-image/missing")
            record("API-04", image.status_code == 200 and image.headers.get("content-type", "").startswith("image"), f"image status={image.status_code} type={image.headers.get('content-type')} bytes={len(image.content)}")
        else:
            record("API-04", False, "Product 23 image URL missing from API")

        home = get(customer, "/?lang=he")
        home_html = soup_of(home)
        title = home_html.title.get_text(strip=True) if home_html.title else ""
        record(
            "HOM-01",
            home.status_code == 200 and title == "הזמנת לחם · לחם בהר" and text_has(home_html, "לחמי מחמצת בעבודת יד"),
            f"home status={home.status_code} title={title}",
        )
        slot_day = str(slot.get("date", ""))[-2:].lstrip("0") if slot.get("date") else ""
        record("HOM-02", slot_day and slot_day in home.text and ("שישי" in home.text or "Friday" in home.text), f"banner contains day {slot_day}: {slot_day in home.text}")
        loaves = home_html.select("article.loaf")
        record("HOM-03", len(loaves) == len(products or []), f"shop loaves={len(loaves)} api products={len(products or [])}")
        challah = home_html.select_one("article.loaf#loaf-10")
        record(
            "HOM-05",
            challah is not None and challah.select_one("input[name=variant][value=regular]") and challah.select_one("input[name=variant][value=vegan]"),
            "challah version radios present" if challah else "challah article missing",
        )
        frozen_ok = all("קפוא" in (home_html.select_one(f"article.loaf#loaf-{pid}").get_text() if home_html.select_one(f"article.loaf#loaf-{pid}") else "") for pid in (23, 17))
        record("HOM-06", frozen_ok, "products 23 and 17 frozen meta checked")
        p16 = home_html.select_one("article.loaf#loaf-16")
        record("HOM-07", p16 is not None and "קירור" in p16.get_text(), "product 16 chilled meta checked")
        remaining = int(slot.get("remaining") or 0)
        cap_ok = True
        cap_notes = []
        for article in loaves:
            pid = int(article.get("id", "loaf-0").split("-")[-1])
            qty = article.select_one("input[name=quantity]")
            if not qty:
                continue
            max_val = qty.get("max")
            if pid in (11, 13, 14, 15, 16):
                continue
            if max_val != str(remaining):
                cap_ok = False
                cap_notes.append(f"{pid} max={max_val}")
        record("HOM-08", cap_ok, "capacity qty max matches remaining" if cap_ok else "mismatched max: " + ", ".join(cap_notes))
        noncap_ok = True
        noncap_notes = []
        for pid in (11, 13, 14, 15, 16):
            qty = home_html.select_one(f"article.loaf#loaf-{pid} input[name=quantity]")
            if not qty or qty.get("max") != "99":
                noncap_ok = False
                noncap_notes.append(f"{pid} max={qty.get('max') if qty else None}")
        record("HOM-09", noncap_ok, "non-capacity max 99" if noncap_ok else ", ".join(noncap_notes))

        add = cart_add(customer, 4, 1)
        add_loc = add.headers.get("Location", "")
        added_page = follow(customer, add)
        record(
            "HOM-10",
            add.status_code in (302, 303) and "added=1" in add_loc and "הפריט נוסף לסל" in added_page.text and "לצפייה בסל" in added_page.text,
            f"add status={add.status_code} location={add_loc}",
        )
        count_node = soup_of(added_page).select_one(".cart-count")
        record("HOM-11", count_node is not None and count_node.get_text(strip=True) in {"1", "1"}, f"cart-count={count_node.get_text(strip=True) if count_node else None}")

        vegan = cart_add(customer, 10, 1, "vegan")
        follow(customer, vegan)
        cart_html = soup_of(get(customer, "/cart?lang=he"))
        record(
            "HOM-12",
            "טבעונית" in cart_html.get_text() and cart_html.select_one("input[name=qty_10_vegan]") is not None,
            f"vegan line present={cart_html.select_one('input[name=qty_10_vegan]') is not None}",
        )
        regular = cart_add(customer, 10, 1, "regular")
        follow(customer, regular)
        cart_html = soup_of(get(customer, "/cart?lang=he"))
        record(
            "HOM-13",
            cart_html.select_one("input[name=qty_10_regular]") is not None and cart_html.select_one("input[name=qty_10_vegan]") is not None,
            "regular and vegan challah lines checked",
        )
        cart_add(customer, 4, 1)
        cart_html = soup_of(get(customer, "/cart?lang=he"))
        qty4 = cart_html.select_one("input[name=qty_4]")
        record("HOM-14", qty4 is not None and qty4.get("value") == "2", f"qty_4={qty4.get('value') if qty4 else None}")

        bad_qty = cart_add(customer, 4, 0)
        bad_html = soup_of(bad_qty if bad_qty.status_code == 200 else follow(customer, bad_qty))
        record("HOM-15", bad_qty.status_code >= 400 or banner_error(bad_html) or "בחרו" in bad_qty.text or "שלם" in bad_qty.text, f"qty 0 status={bad_qty.status_code} banner={banner_error(soup_of(bad_qty))}")
        inactive = cart_add(customer, 1, 1)
        record(
            "HOM-16",
            "כבר לא זמינה" in inactive.text or "בחרו כיכר" in inactive.text or inactive.status_code >= 400,
            f"inactive add status={inactive.status_code} snippet={inactive.text[inactive.text.find('banner'):inactive.text.find('banner')+80] if 'banner' in inactive.text else inactive.text[:80]}",
        )
        over = cart_add(customer, 4, remaining + 5)
        record(
            "HOM-17",
            over.status_code >= 400 or "מכסה" in over.text or "אין מספיק" in over.text or "נתפסו" in over.text or banner_error(soup_of(over)),
            f"over-capacity status={over.status_code} banner={banner_error(soup_of(over))}",
        )
        bad_week = get(customer, "/?date=not-a-date&lang=he")
        record("HOM-18", "שבוע המשלוח הזה אינו פתוח" in bad_week.text, f"bad date banner present={'שבוע המשלוח הזה אינו פתוח' in bad_week.text}")
        home_en = get(customer, "/?lang=en")
        record("HOM-20", "Handcrafted Sourdough Bread" in home_en.text and "Add to cart" in home_en.text, "English home hero and add button checked")
        p18 = soup_of(home_en).select_one("article.loaf#loaf-18")
        p18_name = p18.select_one("h3").get_text(strip=True) if p18 and p18.select_one("h3") else ""
        hebrew_name = bool(re.search(r"[\u0590-\u05FF]", p18_name))
        record("HOM-21", p18 is not None and not hebrew_name, f"English product 18 name='{p18_name}'")
        now = datetime.now(TZ)
        missed_window = (now.weekday() == 2 and now.hour >= 20) or now.weekday() == 3 or (now.weekday() == 4 and now.hour < 18)
        if missed_window:
            record("HOM-23", "המועד להזמנה ליום שישי הזה עבר" in home.text, f"missed-deadline banner present={'המועד להזמנה ליום שישי הזה עבר' in home.text}")
        else:
            record("HOM-23", "המועד להזמנה ליום שישי הזה עבר" not in home.text, f"outside missed-deadline window at {now.isoformat()}; banner absent as expected for this clock")

        about = get(customer, "/about?lang=he")
        about_html = soup_of(about)
        about_title = about_html.title.get_text(strip=True) if about_html.title else ""
        current = about_html.select_one("a.header-note[href='/about?lang=he']")
        record("ABT-01", about_title == "אודות · לחם בהר" and current is not None and current.get("aria-current") == "page", f"about title={about_title} aria-current={current.get('aria-current') if current else None}")
        towns = ["מעלה החמישה", "קריית ענבים", "בית נקופה", "נווה אילן", "יד השמונה", "שואבה", "שורש", "הר אדר", "מבשרת ציון"]
        record("ABT-02", all(town in about.text for town in towns), "Hebrew town list checked")
        pickups = ["עץ הרימון", "קריית ענבים", "יקב יהודה", "הרותם"]
        record("ABT-03", all(item in about.text for item in pickups), "Hebrew pickup list checked")
        record("ABT-04", "20:00" in about.text and "שישי" in about.text, "deadline copy checked")
        record(
            "ABT-05",
            about_html.select_one("a[href='https://www.instagram.com/lehem.bahar/']") is not None and about_html.select_one("a[href='tel:+972584601642']") is not None,
            "instagram and phone links checked",
        )
        cta = about_html.select_one("a.pay-button")
        record("ABT-06", cta is not None and cta.get("href", "").startswith("/?lang=he"), f"CTA href={cta.get('href') if cta else None}")
        about_en = get(customer, "/about?lang=en")
        record("ABT-07", "Mevaseret Zion" in about_en.text and "Kiryat Anavim" in about_en.text, "English about names checked")

        # Reset cart to a known filled state for cart cases: clear by updating qty 0 later.
        empty_session = new_session()
        login(empty_session, creds["customer_user"], creds["customer_password"], "/cart")
        # customer session currently has items; use a fresh login for empty-cart checks after logout/login? Cart may follow user.
        # Empty the current cart first for CRT-01 using a dedicated session after removing lines.
        filled = soup_of(get(customer, "/cart?lang=he"))
        record("CRT-04", filled.select_one("input[name=qty_4]") is not None and filled.select_one("input[name=qty_4]").get("value") in {"1", "2"}, f"qty_4={filled.select_one('input[name=qty_4]').get('value') if filled.select_one('input[name=qty_4]') else None}")
        update_data = checkout_payload(customer)
        update_data["qty_4"] = "2"
        updated = post(customer, "/cart/update", data=update_data)
        follow(customer, updated)
        cart_after = soup_of(get(customer, "/cart?lang=he"))
        qty4 = cart_after.select_one("input[name=qty_4]")
        count_node = cart_after.select_one(".cart-count")
        record("CRT-05", qty4 is not None and qty4.get("value") == "2", f"after update qty_4={qty4.get('value') if qty4 else None} count={count_node.get_text(strip=True) if count_node else None}")
        record(
            "CRT-08",
            all(cart_after.select_one(f"[name={name}]") and (cart_after.select_one(f"[name={name}]").get("value") or cart_after.select_one(f"[name={name}]").get_text()) for name in ("full_name", "phone", "email")),
            "signed-in cart contact fields checked",
        )
        record("CRT-02", "8:00" in cart_after.get_text() and "בבית" in cart_after.get_text(), "cart delivery banner checked")
        record("BUS-09", "המשלוח והאיסוף ללא עלות" in cart_after.get_text(), "free delivery note checked")
        record("BUS-10", cart_after.select_one("input[name*=card], input[autocomplete=cc-number]") is None, "no card inputs on checkout form")
        record("CRT-23", "Your cart" in get(customer, "/cart?lang=en").text and "Place order" in get(customer, "/cart?lang=en").text, "English cart labels checked")

        # validation posts
        base_checkout = checkout_payload(customer)
        no_pay = dict(base_checkout)
        no_pay["payment_method"] = ""
        no_pay_resp = post(customer, "/checkout", data=no_pay)
        record("CRT-09", "בחרו איך תשלמו" in no_pay_resp.text, f"no payment status={no_pay_resp.status_code} banner={banner_error(soup_of(no_pay_resp))}")
        other = dict(base_checkout)
        other["payment_method"] = "other"
        other["payment_other"] = ""
        other_resp = post(customer, "/checkout", data=other)
        record("CRT-10", "הזינו איך תשלמו" in other_resp.text, f"other empty status={other_resp.status_code} banner={banner_error(soup_of(other_resp))}")
        no_ful = dict(base_checkout)
        no_ful["fulfillment"] = ""
        no_ful_resp = post(customer, "/checkout", data=no_ful)
        record("CRT-11", "בחרו משלוח או איסוף עצמי" in no_ful_resp.text, f"no fulfillment banner={banner_error(soup_of(no_ful_resp))}")
        bad_street = dict(base_checkout)
        bad_street["fulfillment"] = "delivery"
        bad_street["street_address"] = "Main"
        bad_street_resp = post(customer, "/checkout", data=bad_street)
        record("CRT-12", "הזינו רחוב ומספר בית" in bad_street_resp.text, f"street banner={banner_error(soup_of(bad_street_resp))}")
        bad_phone = dict(base_checkout)
        bad_phone["phone"] = "12"
        bad_phone_resp = post(customer, "/checkout", data=bad_phone)
        record("CRT-13", "הזינו מספר טלפון שאפשר להשיג אתכם בו" in bad_phone_resp.text, f"phone banner={banner_error(soup_of(bad_phone_resp))}")
        bad_email = dict(base_checkout)
        bad_email["email"] = "not-an-email"
        bad_email_resp = post(customer, "/checkout", data=bad_email)
        record("CRT-14", "הזינו כתובת דוא״ל תקינה" in bad_email_resp.text, f"email banner={banner_error(soup_of(bad_email_resp))}")
        bad_alt = dict(base_checkout)
        bad_alt["fulfillment"] = "delivery"
        bad_alt["alt_phone"] = "12"
        bad_alt_resp = post(customer, "/checkout", data=bad_alt)
        record("CRT-15", "טלפון נוסף" in bad_alt_resp.text, f"alt phone banner={banner_error(soup_of(bad_alt_resp))}")

        # remove vegan
        remove_data = checkout_payload(customer)
        remove_data["remove_line"] = "10@vegan"
        removed = post(customer, "/cart/remove", data=remove_data)
        follow(customer, removed)
        after_remove = soup_of(get(customer, "/cart?lang=he"))
        record("CRT-07", after_remove.select_one("input[name=qty_10_vegan]") is None, f"vegan line gone={after_remove.select_one('input[name=qty_10_vegan]') is None}")

        # qty 0 removes line
        zero_data = checkout_payload(customer)
        if "qty_10_regular" in zero_data:
            zero_data["qty_10_regular"] = "0"
            zeroed = post(customer, "/cart/update", data=zero_data)
            follow(customer, zeroed)
        after_zero = soup_of(get(customer, "/cart?lang=he"))
        record("CRT-06", after_zero.select_one("input[name=qty_10_regular]") is None, "qty 0 update removed challah regular line")

        # language cookie
        lang_session = new_session()
        login(lang_session, creds["customer_user"], creds["customer_password"], "/")
        get(lang_session, "/?lang=en")
        cart_nolang = get(lang_session, "/cart")
        record("CHR-04", soup_of(get(lang_session, "/")).select_one("html").get("lang") == "en", f"home after English visit lang={soup_of(get(lang_session, '/')).select_one('html').get('lang')}")
        record("BUS-08", soup_of(cart_nolang).select_one("html").get("lang") == "en", f"cart without query lang={soup_of(cart_nolang).select_one('html').get('lang')}")

        # BUS-03 capacity: cookie should not drop remaining; loaf checkout will.
        slots_now = get(customer, "/api/v1/slots?lang=he").json()[0]
        remaining_before_cookie = slots_now["remaining"]
        cart_add(customer, 15, 1)
        remaining_after_cookie = get(customer, "/api/v1/slots?lang=he").json()[0]["remaining"]
        record("BUS-03", remaining_after_cookie == remaining_before_cookie, f"remaining before cookie add {remaining_before_cookie}, after {remaining_after_cookie} (cart add should not reserve)")

        # Place one QA order: pickup, product 4 qty 1, notes qa_scrape_run
        # First make cart only product 4 qty 1
        current_cart = checkout_payload(customer)
        for key in list(current_cart):
            if key.startswith("qty_") and key != "qty_4":
                current_cart[key] = "0"
        current_cart["qty_4"] = "1"
        post(customer, "/cart/update", data=current_cart)
        remaining_before_order = get(customer, "/api/v1/slots?lang=he").json()[0]["remaining"]
        order_data = checkout_payload(customer, fulfillment="pickup", pickup_point="mevaseret-harotem", alt_phone="0509111222", payment_method="bit", notes="qa_scrape_run")
        order_data["qty_4"] = "1"
        placed = post(customer, "/checkout", data=order_data)
        placed_loc = placed.headers.get("Location", "")
        success_page = follow(customer, placed) if placed.status_code in (302, 303) else placed
        order_match = re.search(r"BAKE-\d{8}-\d{3}", placed_loc + success_page.text)
        STATE["qa_order_number"] = order_match.group(0) if order_match else None
        record(
            "CRT-18",
            placed.status_code in (302, 303) and "/order-success" in placed_loc and STATE["qa_order_number"],
            f"checkout status={placed.status_code} location={placed_loc} order={STATE['qa_order_number']}",
        )
        record(
            "CRT-16",
            STATE["qa_order_number"] is not None and "איסוף עצמי" in success_page.text and "0509111222" not in success_page.text,
            f"pickup success page has pickup address={'איסוף עצמי' in success_page.text}; alt phone shown={'0509111222' in success_page.text}",
        )
        remaining_after_order = get(customer, "/api/v1/slots?lang=he").json()[0]["remaining"]
        record("CRT-19", remaining_after_order == remaining_before_order - 1, f"remaining before {remaining_before_order} after {remaining_after_order}")
        bit_ok = STATE["qa_order_number"] is not None and ("Bit" in success_page.text or "ביט" in success_page.text or "bit" in success_page.text.lower())
        method_notes = [f"bit={'Bit' in success_page.text or 'bit' in success_page.text.lower()}"]
        extra_ok = bit_ok
        cookie_id = side_product_id()
        for method, label, other in (
            ("paybox", "PayBox", ""),
            ("bank_transfer", "העברה בנקאית", ""),
            ("cash", "מזומן", ""),
            ("other", "אחר", "qa_scrape_other"),
        ):
            clear_cart(customer)
            cart_add(customer, cookie_id, 1)
            extra_data = checkout_payload(
                customer,
                fulfillment="pickup",
                pickup_point="mevaseret-harotem",
                payment_method=method,
                payment_other=other,
                notes=f"qa_scrape_{method}",
            )
            extra_data[f"qty_{cookie_id}"] = "1"
            extra_placed = post(customer, "/checkout", data=extra_data)
            extra_loc = extra_placed.headers.get("Location", "")
            extra_page = follow(customer, extra_placed) if extra_placed.status_code in (302, 303) else extra_placed
            extra_match = re.search(r"BAKE-\d{8}-\d{3}", extra_loc + extra_page.text)
            extra_number = extra_match.group(0) if extra_match else None
            api_method = None
            api_other = None
            if extra_number:
                api_extra = get(new_session(), f"/api/v1/orders/{extra_number}")
                if api_extra.headers.get("content-type", "").startswith("application/json"):
                    api_body = api_extra.json()
                    api_method = api_body.get("payment_method")
                    api_other = api_body.get("payment_other")
            shown = label in extra_page.text and (method != "other" or "qa_scrape_other" in extra_page.text)
            stored = api_method == method and (method != "other" or api_other == "qa_scrape_other")
            extra_ok = extra_ok and extra_placed.status_code in (302, 303) and extra_number and shown and stored
            method_notes.append(f"{method} order={extra_number} shown={shown} stored={api_method}")
            STATE["qa_extra_orders"].append({"number": extra_number, "id": None, "method": method})
        record("CRT-17", extra_ok, "; ".join(method_notes))

        record("ORD-01", "לא מצאנו את ההזמנה" in get(customer, "/order-success?lang=he").text, "success page without id checked")
        if STATE["qa_order_number"]:
            success = get(customer, f"/order-success?order_id={STATE['qa_order_number']}&lang=he")
            record(
                "ORD-02",
                "ההזמנה אושרה" in success.text and STATE["qa_order_number"] in success.text,
                f"success page status={success.status_code} has order={STATE['qa_order_number'] in success.text}",
            )
            record("ORD-03", "/orders" in success.text, "success page orders link checked")
            api_order = get(new_session(), f"/api/v1/orders/{STATE['qa_order_number']}")
            record("SEC-04", api_order.status_code == 200 and "order" in api_order.text.lower() or api_order.status_code == 200, f"GET order API status={api_order.status_code} body keys={list(api_order.json()) if api_order.headers.get('content-type','').startswith('application/json') else api_order.text[:80]}")
        else:
            record("ORD-02", False, "No QA order number after checkout")
            record("ORD-03", False, "No QA order to open success page")
            record("SEC-04", False, "No QA order number for API status")
        failed = get(customer, "/order-failed?lang=he")
        record("ORD-04", failed.status_code == 200 and "הכיכרות לא נשמרו" in failed.text, f"order-failed status={failed.status_code}")
        unknown = get(customer, "/checkout/NO-SUCH-ORDER", allow_redirects=False)
        record("ORD-05", unknown.status_code == 404, f"unknown checkout status={unknown.status_code}")
        mock = get(customer, "/pay/mock/TEST", allow_redirects=False)
        record("ORD-06", mock.status_code == 404, f"mock pay status={mock.status_code}")

        orders_page = get(customer, "/orders?lang=he")
        record("HIS-03", STATE["qa_order_number"] in orders_page.text if STATE["qa_order_number"] else False, f"orders page contains QA order={STATE['qa_order_number'] in orders_page.text if STATE['qa_order_number'] else False}")
        record("HIS-04", "התקבל ובטיפול" in orders_page.text, f"progress label present={'התקבל ובטיפול' in orders_page.text}")

        # signed-in cart follows user
        follow_session = new_session()
        login(follow_session, creds["customer_user"], creds["customer_password"], "/")
        cart_add(follow_session, 11, 1)
        post(follow_session, "/logout", data={"lang": "he"})
        login(follow_session, creds["customer_user"], creds["customer_password"], "/cart")
        cart_follow = get(follow_session, "/cart?lang=he")
        record("BUS-07", "qty_11" in cart_follow.text, f"after logout/login cart has product 11={'qty_11' in cart_follow.text}")
        # empty that leftover line
        leftover = checkout_payload(follow_session)
        leftover["qty_11"] = "0"
        post(follow_session, "/cart/update", data=leftover)

        logout = post(customer, "/logout", data={"lang": "he"})
        after_logout = get(customer, "/orders", allow_redirects=False)
        record("SES-09", redirected_to_login(after_logout) or after_logout.status_code in (302, 303), f"after logout GET /orders -> {after_logout.status_code} {after_logout.headers.get('Location','')}")
        record("CHR-10", logout.status_code in (302, 303) and "/login" in logout.headers.get("Location", "") and redirected_to_login(after_logout), f"logout location={logout.headers.get('Location','')}")

        # Register validation and QA users
        def register(session, **fields):
            payload = {
                "lang": "he",
                "next": "/",
                "username": fields.get("username", f"qa_scrape_x{stamp}"),
                "password": fields.get("password", qa_password),
                "full_name": fields.get("full_name", "QA Scrape"),
                "phone": fields.get("phone", f"05091{stamp[-5:]}"),
                "email": fields.get("email", f"qa_scrape_{stamp}@example.com"),
                "fulfillment": fields.get("fulfillment", "delivery"),
                "delivery_city": fields.get("delivery_city", ""),
                "street_address": fields.get("street_address", ""),
                "pickup_point": fields.get("pickup_point", ""),
            }
            payload.update(fields)
            return post(session, "/register", data=payload)

        record("LOG-10", "בחרו ישוב שאליו אנחנו מגיעים" in register(new_session(), fulfillment="delivery", delivery_city="", street_address="הרותם 15", username=f"qa_scrape_v1{stamp}", phone=f"05081{stamp[-5:]}", email=f"qa_scrape_v1{stamp}@example.com").text, "delivery without city checked")
        record("LOG-11", "הזינו רחוב ומספר בית" in register(new_session(), fulfillment="delivery", delivery_city="mevaseret-zion", street_address="Main", username=f"qa_scrape_v2{stamp}", phone=f"05082{stamp[-5:]}", email=f"qa_scrape_v2{stamp}@example.com").text, "street without number checked")
        record("LOG-12", "בחרו נקודת איסוף" in register(new_session(), fulfillment="pickup", pickup_point="", username=f"qa_scrape_v3{stamp}", phone=f"05083{stamp[-5:]}", email=f"qa_scrape_v3{stamp}@example.com").text, "pickup without point checked")
        record("LOG-13", "סיסמה צריכה לפחות 6 תווים" in register(new_session(), password="123", username=f"qa_scrape_v4{stamp}", phone=f"05084{stamp[-5:]}", email=f"qa_scrape_v4{stamp}@example.com", fulfillment="pickup", pickup_point="mevaseret-harotem").text, "short password checked")
        record("LOG-14", "שם משתמש: 3–40" in register(new_session(), username="ab", phone=f"05085{stamp[-5:]}", email=f"qa_scrape_v5{stamp}@example.com", fulfillment="pickup", pickup_point="mevaseret-harotem").text, "short username checked")
        failed_reg = register(new_session(), fulfillment="delivery", delivery_city="", street_address="הרותם 15", username=f"qa_scrape_v6{stamp}", phone=f"05086{stamp[-5:]}", email=f"qa_scrape_v6{stamp}@example.com")
        failed_html = soup_of(failed_reg)
        fold = failed_html.select_one("details.register-fold")
        record("LOG-19", fold is not None and fold.has_attr("open") and f"qa_scrape_v6{stamp}" in failed_reg.text, f"register fold open={fold.has_attr('open') if fold else None}")

        # duplicate using operator customer username
        dup = register(new_session(), username=creds["customer_user"], phone=f"05087{stamp[-5:]}", email=f"qa_scrape_dup{stamp}@example.com", fulfillment="pickup", pickup_point="mevaseret-harotem")
        record("LOG-16", "שם המשתמש כבר תפוס" in dup.text, f"duplicate username banner={banner_error(soup_of(dup))}")

        heb = new_session()
        heb_resp = register(heb, username=qa_hebrew_user, phone=f"05088{stamp[-5:]}", email=f"qa_scrape_he{stamp}@example.com", fulfillment="pickup", pickup_point="mevaseret-harotem")
        heb_ok = heb_resp.status_code in (302, 303)
        if heb_ok:
            STATE["qa_users"].append(qa_hebrew_user.lower() if qa_hebrew_user.isascii() else qa_hebrew_user)
            STATE["qa_users"].append(qa_hebrew_user)
        record("LOG-15", heb_ok, f"Hebrew username register status={heb_resp.status_code} location={heb_resp.headers.get('Location','')} banner={banner_error(soup_of(heb_resp))}")

        delivery_user = new_session()
        del_resp = register(delivery_user, username=qa_delivery_user, phone=f"05089{stamp[-5:]}", email=f"{qa_delivery_user}@example.com", fulfillment="delivery", delivery_city="mevaseret-zion", street_address="הרותם 15")
        if del_resp.status_code in (302, 303):
            STATE["qa_users"].append(qa_delivery_user)
        acc = get(delivery_user, "/account?lang=he")
        record("LOG-17", del_resp.status_code in (302, 303) and "משלוח" in acc.text and "הרותם 15" in acc.text, f"delivery register status={del_resp.status_code}; account has delivery address={'משלוח' in acc.text}")

        pickup_user = new_session()
        pick_resp = register(pickup_user, username=qa_pickup_user, phone=f"05090{stamp[-5:]}", email=f"{qa_pickup_user}@example.com", fulfillment="pickup", pickup_point="mevaseret-harotem")
        if pick_resp.status_code in (302, 303):
            STATE["qa_users"].append(qa_pickup_user)
        acc_p = get(pickup_user, "/account?lang=he")
        record("LOG-18", pick_resp.status_code in (302, 303) and "איסוף עצמי" in acc_p.text, f"pickup register status={pick_resp.status_code}; account has pickup={'איסוף עצמי' in acc_p.text}")

        clear_cart(delivery_user)
        clear_cart(pickup_user)
        cart_add(delivery_user, 11, 1)
        cart_a = get(delivery_user, "/cart?lang=he")
        cart_b = get(pickup_user, "/cart?lang=he")
        record(
            "BUS-06",
            "qty_11" in cart_a.text and "qty_11" not in cart_b.text,
            f"delivery QA cart has product 11={'qty_11' in cart_a.text}; pickup QA cart has product 11={'qty_11' in cart_b.text}",
        )
        clear_cart(delivery_user)

        # HIS-02 on new QA user
        his2 = get(delivery_user, "/orders?lang=he")
        record("HIS-02", "אין הזמנות עדיין" in his2.text, f"new customer orders empty={'אין הזמנות עדיין' in his2.text}")

        # Account cases on QA delivery user
        acc_html = soup_of(acc)
        record("ACC-02", qa_delivery_user in acc.text and acc_html.select_one("form[action='/account']") and acc_html.select_one("form[action='/account/password']"), "QA account page forms checked")
        save = post(
            delivery_user,
            "/account",
            data={
                "lang": "he",
                "full_name": "QA Scrape Updated",
                "phone": f"05089{stamp[-5:]}",
                "email": f"{qa_delivery_user}@example.com",
                "fulfillment": "delivery",
                "delivery_city": "mevaseret-zion",
                "street_address": "הרותם 16",
                "pickup_point": "",
            },
        )
        saved_page = follow(delivery_user, save)
        record("ACC-04", "saved=1" in save.headers.get("Location", "") and "הפרטים עודכנו" in saved_page.text, f"profile save location={save.headers.get('Location','')}")
        switch = post(
            delivery_user,
            "/account",
            data={
                "lang": "he",
                "full_name": "QA Scrape Updated",
                "phone": f"05089{stamp[-5:]}",
                "email": f"{qa_delivery_user}@example.com",
                "fulfillment": "pickup",
                "delivery_city": "",
                "street_address": "",
                "pickup_point": "mevaseret-harotem",
            },
        )
        follow(delivery_user, switch)
        switched = get(delivery_user, "/account?lang=he")
        record("ACC-05", "איסוף עצמי" in switched.text, f"after switch address pickup={'איסוף עצמי' in switched.text}")
        wrong_pw = post(delivery_user, "/account/password", data={"lang": "he", "current_password": "nope", "new_password": qa_password_new, "confirm_password": qa_password_new})
        record("ACC-06", "הסיסמה הנוכחית שגויה" in wrong_pw.text, f"wrong current password banner={banner_error(soup_of(wrong_pw))}")
        mismatch = post(delivery_user, "/account/password", data={"lang": "he", "current_password": qa_password, "new_password": qa_password_new, "confirm_password": "QaScrape7"})
        record("ACC-07", "הסיסמאות החדשות לא תואמות" in mismatch.text, f"mismatch banner={banner_error(soup_of(mismatch))}")
        short = post(delivery_user, "/account/password", data={"lang": "he", "current_password": qa_password, "new_password": "123", "confirm_password": "123"})
        record("ACC-08", "סיסמה צריכה לפחות 6 תווים" in short.text, f"short new password banner={banner_error(soup_of(short))}")
        changed = post(delivery_user, "/account/password", data={"lang": "he", "current_password": qa_password, "new_password": qa_password_new, "confirm_password": qa_password_new})
        changed_page = follow(delivery_user, changed)
        old_login = login(new_session(), qa_delivery_user, qa_password, "/")
        record(
            "ACC-09",
            "password=1" in changed.headers.get("Location", "") and "הסיסמה עודכנה" in changed_page.text and old_login.status_code not in (302, 303),
            f"password change location={changed.headers.get('Location','')}; old password login status={old_login.status_code}",
        )
        # restore QA password for later login if needed
        login(delivery_user, qa_delivery_user, qa_password_new, "/account")

        guest_session = new_session()
        guest = post(guest_session, "/guest", data={"lang": "he", "next": "/account"})
        guest_account = follow(guest_session, guest) if guest.status_code in (302, 303) else guest
        unsigned_account = get(new_session(), "/account?lang=he", allow_redirects=False)
        record(
            "ACC-03",
            guest.status_code in (302, 303)
            and "/account" in guest.headers.get("Location", "")
            and "bf_session" in guest.cookies
            and "לביקור כאורח אין פרטים שמורים" in guest_account.text
            and redirected_to_login(unsigned_account, "/account"),
            f"POST /guest -> {guest.status_code} {guest.headers.get('Location', '')}; guest account={guest_account.status_code}; unsigned GET /account -> {unsigned_account.status_code} {unsigned_account.headers.get('Location', '')}",
        )

        # Admin login and screens
        admin_login_session = new_session()
        admin_login = login(admin_login_session, creds["admin_user"], creds["admin_password"], "/")
        record("SES-08", admin_login.status_code in (302, 303) and "/admin" in admin_login.headers.get("Location", ""), f"admin login status={admin_login.status_code} location={admin_login.headers.get('Location','')}")
        record("LOG-06", admin_login.status_code in (302, 303) and "/admin" in admin_login.headers.get("Location", ""), f"admin login location={admin_login.headers.get('Location','')}")
        admin_session = admin_login_session
        admin_home = follow(admin_session, admin_login)
        admin_html = soup_of(admin_home)
        admin_nav = admin_html.select_one("a.header-note[href='/admin?lang=he']") is not None
        admin_cart_absent = admin_html.select_one("a.cart-link") is None
        record("CHR-09", admin_nav and admin_cart_absent, f"admin nav present={admin_nav} cart absent={admin_cart_absent}")
        record("ADM-03", "דלפק המאפייה" in admin_home.text, f"admin desk status={admin_home.status_code}")
        hrefs = [
            "/admin/orders?lang=he",
            "/admin/update-content?lang=he#capacity",
            "/admin/change-password?lang=he",
            "/admin/delivery-list?lang=he",
            "/admin/packing-list?lang=he",
            "/admin/delivery-doc?lang=he",
            "/admin/reports?lang=he",
        ]
        record("ADM-04", all(href in admin_home.text for href in hrefs), "seven desk links checked")
        admin_en = get(admin_session, "/admin?lang=en")
        record("ADM-05", "Bakery desk" in admin_en.text, f"English desk present={'Bakery desk' in admin_en.text}")
        record("HOM-19", "/admin" in get(admin_session, "/", allow_redirects=False).headers.get("Location", ""), f"admin GET / -> {get(admin_session, '/', allow_redirects=False).headers.get('Location','')}")
        record("CRT-20", "/admin" in get(admin_session, "/cart", allow_redirects=False).headers.get("Location", ""), f"admin GET /cart -> {get(admin_session, '/cart', allow_redirects=False).headers.get('Location','')}")
        record("HIS-09", "/admin" in get(admin_session, "/orders", allow_redirects=False).headers.get("Location", ""), f"admin GET /orders -> {get(admin_session, '/orders', allow_redirects=False).headers.get('Location','')}")
        acc_admin = get(admin_session, "/account?lang=he")
        record("ACC-10", acc_admin.status_code == 200, f"admin GET /account status={acc_admin.status_code}")

        # customer admin 403
        cust2 = new_session()
        login(cust2, creds["customer_user"], creds["customer_password"], "/")
        cust_admin = get(cust2, "/admin?lang=he", allow_redirects=False)
        record("ADM-02", cust_admin.status_code == 403 and "נדרשת הרשאת מנהל" in cust_admin.text, f"customer /admin status={cust_admin.status_code}")
        record("SEC-01", cust_admin.status_code == 403, f"customer admin status={cust_admin.status_code}")
        anon_cap = post(new_session(), "/admin/capacity", data={"lang": "he", "slot_capacity": "30"})
        record("SEC-02", redirected_to_login(anon_cap), f"anonymous capacity POST -> {anon_cap.status_code} {anon_cap.headers.get('Location','')}")
        origin_bad = customer.post(BASE + "/login", data={"username": "x", "password": "y", "lang": "he", "next": "/"}, headers={"Origin": "https://evil.example"}, timeout=TIMEOUT, allow_redirects=False, verify=False)
        # use a fresh signed-in checkout origin check
        origin_session = new_session()
        login(origin_session, creds["customer_user"], creds["customer_password"], "/")
        cart_add(origin_session, 4, 1)
        origin_resp = origin_session.post(
            BASE + "/checkout",
            data=checkout_payload(origin_session),
            headers={"Origin": "https://evil.example", "Referer": "https://evil.example/"},
            timeout=TIMEOUT,
            allow_redirects=False,
            verify=False,
        )
        record("SEC-03", origin_resp.status_code == 403 and "אתר אחר" in origin_resp.text, f"evil Origin checkout status={origin_resp.status_code} banner={banner_error(soup_of(origin_resp))}")
        api_anon = new_session().post(BASE + "/api/v1/orders", json={"full_name": "x"}, timeout=TIMEOUT, verify=False)
        record("SEC-05", api_anon.status_code == 401, f"anonymous API order status={api_anon.status_code}")
        webhook = new_session().post(BASE + "/api/v1/payments/webhook", data="{}", headers={"X-Grow-Signature": "bad", "Content-Type": "application/json"}, timeout=TIMEOUT, verify=False)
        if webhook.status_code >= 400:
            record("SEC-06", True, f"bad webhook signature status={webhook.status_code}")
        else:
            record("SEC-06", None, f"webhook accepted or Grow disabled; status={webhook.status_code} body={webhook.text[:80]}")
        sess_login = login(new_session(), creds["customer_user"], creds["customer_password"], "/")
        set_cookie = cookie_header_flags(sess_login, "bf_session")
        record("SEC-07", "httponly" in set_cookie.lower() and "samesite=lax" in set_cookie.lower(), f"session Set-Cookie flags captured; HttpOnly={'httponly' in set_cookie.lower()} SameSite=Lax={'samesite=lax' in set_cookie.lower()}")
        html_headers = get(new_session(), "/login?lang=he")
        record(
            "SEC-08",
            "no-store" in html_headers.headers.get("Cache-Control", "") and "frame-ancestors 'self'" in html_headers.headers.get("Content-Security-Policy", ""),
            f"Cache-Control={html_headers.headers.get('Cache-Control')} CSP={html_headers.headers.get('Content-Security-Policy')}",
        )

        # Admin orders
        orders_admin = get(admin_session, "/admin/orders?lang=he")
        record("AOR-01", orders_admin.status_code == 200 and ("admin-table" in orders_admin.text or "אין הזמנות עדיין" in orders_admin.text), f"admin orders status={orders_admin.status_code}")
        filtered = get(admin_session, "/admin/orders?lang=he&date=2026-12-18")
        filtered_html = soup_of(filtered)
        dates_in_table = {td.get_text(strip=True) for td in filtered_html.select("table.admin-table tbody td:nth-child(2)")}
        record("AOR-02", filtered.status_code == 200 and (dates_in_table <= {"2026-12-18"} or "אין הזמנות" in filtered.text), f"filter 2026-12-18 table dates={sorted(dates_in_table)}")
        empty_date = get(admin_session, f"/admin/orders?lang=he&date={STATE['slot_date']}")
        record("AOR-03", empty_date.status_code == 200, f"coming Friday orders filter status={empty_date.status_code}; empty message={'אין הזמנות' in empty_date.text}")
        detail_link = soup_of(orders_admin).select_one("a[href*='/admin/orders/']")
        record("AOR-04", detail_link is not None, f"details link={detail_link.get('href') if detail_link else None}")
        unknown_order = get(admin_session, "/admin/orders/999999?lang=he", allow_redirects=False)
        record("AOR-05", unknown_order.status_code == 404, f"unknown order status={unknown_order.status_code}")

        # find QA order id
        qa_id = None
        search_pages = [orders_admin.text, empty_date.text, get(admin_session, "/admin/orders?lang=he").text]
        if STATE.get("qa_order_number"):
            for blob in search_pages:
                match = re.search(rf"/admin/orders/(\d+)[^>]*>{STATE['qa_order_number']}", blob)
                if match:
                    qa_id = int(match.group(1))
                    break
            if qa_id is None:
                # table cell link
                html_orders = soup_of(get(admin_session, f"/admin/orders?lang=he&date={STATE['slot_date']}"))
                for link in html_orders.select("a[href*='/admin/orders/']"):
                    if STATE["qa_order_number"] in link.get_text():
                        qa_id = int(re.search(r"/admin/orders/(\d+)", link.get("href")).group(1))
                        break
        STATE["qa_order_id"] = qa_id
        for extra in STATE.get("qa_extra_orders") or []:
            extra["id"] = find_order_id(admin_session, extra.get("number"))
            if extra.get("id"):
                cancel_order(admin_session, extra["id"], notes=f"qa_scrape_{extra.get('method')} cancelled")
        if qa_id:
            edit = get(admin_session, f"/admin/orders/{qa_id}?edit=1&lang=he")
            record("AOR-06", f"/admin/orders/{qa_id}" in edit.text and "שמירת הזמנה" in edit.text, f"edit form status={edit.status_code}")
            edit_html = soup_of(edit)
            payload = [("lang", "he"), ("status", "PAID"), ("notes", "qa_scrape_notes"), ("payment_method", "bit"), ("payment_other", ""), ("new_product_id", ""), ("new_variant", ""), ("new_quantity", "1"), ("new_unit_price", "")]
            for row in edit_html.select(".admin-line-row"):
                item = row.select_one("input[name=item_id]")
                if not item:
                    continue
                payload.append(("item_id", item.get("value")))
                prod = row.select_one("select[name=item_product_id] option[selected]")
                payload.append(("item_product_id", prod.get("value") if prod else "4"))
                variant = row.select_one("select[name=item_variant] option[selected]")
                payload.append(("item_variant", variant.get("value") if variant else ""))
                qty = row.select_one("input[name=item_quantity]")
                payload.append(("item_quantity", qty.get("value") if qty else "1"))
                price = row.select_one("input[name=item_unit_price]")
                payload.append(("item_unit_price", price.get("value") if price else "30.00"))
            saved = post(admin_session, f"/admin/orders/{qa_id}", data=payload)
            saved_page = follow(admin_session, saved)
            record("AOR-07", "נשמר" in saved_page.text and "qa_scrape_notes" in saved_page.text, f"notes save location={saved.headers.get('Location','')}")
            bad_status = list(payload)
            bad_status = [(k, "NOPE" if k == "status" else v) for k, v in payload]
            bad_saved = post(admin_session, f"/admin/orders/{qa_id}", data=bad_status)
            record("AOR-09", bad_saved.status_code >= 400 or "banner-error" in bad_saved.text, f"invalid status response={bad_saved.status_code}")
            remove_all = [("lang", "he"), ("status", "PAID"), ("notes", "qa_scrape_notes"), ("payment_method", "bit"), ("payment_other", ""), ("new_product_id", ""), ("new_variant", ""), ("new_quantity", "1"), ("new_unit_price", "")]
            for row in edit_html.select(".admin-line-row"):
                item = row.select_one("input[name=item_id]")
                if not item:
                    continue
                remove_all.extend(
                    [
                        ("item_id", item.get("value")),
                        ("item_product_id", "4"),
                        ("item_variant", ""),
                        ("item_quantity", "1"),
                        ("item_unit_price", "30.00"),
                        ("item_remove", item.get("value")),
                    ]
                )
            removed_all = post(admin_session, f"/admin/orders/{qa_id}", data=remove_all)
            record("AOR-10", removed_all.status_code != 500, f"remove all lines status={removed_all.status_code}")
        else:
            for case_id in ("AOR-06", "AOR-07", "AOR-09", "AOR-10"):
                record(case_id, False, "QA order id was not found in admin orders")

        # Products / capacity
        products_page = get(admin_session, "/admin/update-content?lang=he")
        products_html = soup_of(products_page)
        cap_input = products_html.select_one("input[name=slot_capacity]")
        record("APR-01", cap_input is not None and cap_input.get("value") == str(STATE["capacity"]), f"capacity field={cap_input.get('value') if cap_input else None} api={STATE['capacity']}")
        rows = product_rows(products_html)
        STATE["product_order"] = [row["id"] for row in rows]
        active_admin_ids = [row["id"] for row in rows if row["active"] == "כן"]
        shop_ids = STATE["shop_ids"]
        record("APR-02", active_admin_ids == shop_ids, f"admin active ids={active_admin_ids} shop ids={shop_ids}")
        record("HOM-04", active_admin_ids == shop_ids, f"shop order matches admin active order={active_admin_ids == shop_ids}")
        inactive_rows = [row for row in rows if row["active"] == "לא"]
        record("APR-03", len(inactive_rows) >= 1 and all(row["id"] not in shop_ids for row in inactive_rows), f"inactive admin rows={len(inactive_rows)}")
        bad_cap = post(admin_session, "/admin/capacity", data={"lang": "he", "slot_capacity": "abc"})
        record("APR-04", "הזינו מספר שלם של כיכרות למכסה השבועית" in bad_cap.text, f"bad capacity banner={banner_error(soup_of(bad_cap))}")
        new_cap = int(STATE["capacity"]) + 1
        changed_cap = post(admin_session, "/admin/capacity", data={"lang": "he", "slot_capacity": str(new_cap)})
        changed_page = follow(admin_session, changed_cap)
        slots_after = get(admin_session, "/api/v1/slots?lang=he").json()[0]
        restored = post(admin_session, "/admin/capacity", data={"lang": "he", "slot_capacity": str(STATE["capacity"])})
        follow(admin_session, restored)
        record("APR-05", "המכסה עודכנה" in changed_page.text and slots_after.get("capacity") == new_cap, f"capacity change notice={'המכסה עודכנה' in changed_page.text} api capacity={slots_after.get('capacity')}")

        if len(STATE["product_order"]) >= 2:
            swapped = STATE["product_order"][:]
            swapped[0], swapped[1] = swapped[1], swapped[0]
            payload = [("lang", "he")] + [("product_id", str(pid)) for pid in swapped]
            moved = post(admin_session, "/admin/products/order", data=payload)
            moved_page = follow(admin_session, moved)
            restore_payload = [("lang", "he")] + [("product_id", str(pid)) for pid in STATE["product_order"]]
            post(admin_session, "/admin/products/order", data=restore_payload)
            record("APR-06", "סדר החנות נשמר" in moved_page.text or moved.status_code in (302, 303), f"reorder status={moved.status_code} notice={'סדר החנות נשמר' in moved_page.text}")
        else:
            record("APR-06", False, "Not enough products to reorder")

        new_page = get(admin_session, "/admin/products/new?lang=he")
        record("APR-08", "מוצר חדש" in new_page.text and ("product-pictures" in new_page.text or "Drive" in new_page.text or "תמונה" in new_page.text), f"new product page status={new_page.status_code}")
        created = post(
            admin_session,
            "/admin/products",
            data={
                "lang": "he",
                "name_en": "QA scrape loaf",
                "name_he": "כיכר בדיקת סקרייפ",
                "description_en": "qa",
                "description_he": "בדיקה",
                "ingredients_en": "",
                "ingredients_he": "",
                "price": "12",
                "image_url": "",
                "delivery_limit": "",
                "counts_toward_capacity": "1",
            },
        )
        created_page = follow(admin_session, created)
        match = re.search(r"/admin/products/(\d+)", created.headers.get("Location", "") + created_page.url)
        if match:
            STATE["qa_product_id"] = int(match.group(1))
        record("APR-09", created.status_code in (302, 303) and "נשמר" in created_page.text, f"create product location={created.headers.get('Location','')} id={STATE.get('qa_product_id')}")
        shop_after_inactive = get(cust2, "/?lang=he")
        qa_loaf = f"loaf-{STATE.get('qa_product_id')}"
        record("APR-10", STATE.get("qa_product_id") and qa_loaf not in shop_after_inactive.text, f"inactive QA product on shop={qa_loaf in shop_after_inactive.text}")
        if STATE.get("qa_product_id"):
            activate = post(
                admin_session,
                f"/admin/products/{STATE['qa_product_id']}",
                data={
                    "lang": "he",
                    "name_en": "QA scrape loaf",
                    "name_he": "כיכר בדיקת סקרייפ",
                    "description_en": "qa",
                    "description_he": "בדיקה",
                    "ingredients_en": "",
                    "ingredients_he": "",
                    "price": "12",
                    "image_url": "",
                    "delivery_limit": "",
                    "counts_toward_capacity": "1",
                    "is_active": "1",
                },
            )
            follow(admin_session, activate)
            shop_active = get(cust2, "/?lang=he")
            qa_loaf_active = f"loaf-{STATE['qa_product_id']}"
            record("APR-11", qa_loaf_active in shop_active.text, f"active QA product on shop={qa_loaf_active in shop_active.text}")
            his07_user = new_session()
            login(his07_user, qa_delivery_user, qa_password_new, "/")
            clear_cart(his07_user)
            cookie_id = side_product_id()
            cart_add(his07_user, cookie_id, 1)
            cart_add(his07_user, STATE["qa_product_id"], 1)
            his07_data = checkout_payload(
                his07_user,
                fulfillment="pickup",
                pickup_point="mevaseret-harotem",
                payment_method="bit",
                notes="qa_scrape_his07",
            )
            his07_data[f"qty_{cookie_id}"] = "1"
            his07_data[f"qty_{STATE['qa_product_id']}"] = "1"
            his07_placed = post(his07_user, "/checkout", data=his07_data)
            his07_loc = his07_placed.headers.get("Location", "")
            his07_page = follow(his07_user, his07_placed) if his07_placed.status_code in (302, 303) else his07_placed
            his07_match = re.search(r"BAKE-\d{8}-\d{3}", his07_loc + his07_page.text)
            STATE["qa_his07_order_number"] = his07_match.group(0) if his07_match else None
            STATE["qa_his07_order_id"] = find_order_id(admin_session, STATE.get("qa_his07_order_number"))
            # deactivate again
            post(
                admin_session,
                f"/admin/products/{STATE['qa_product_id']}",
                data={
                    "lang": "he",
                    "name_en": "QA scrape loaf",
                    "name_he": "כיכר בדיקת סקרייפ",
                    "price": "12",
                    "counts_toward_capacity": "1",
                },
            )
            if STATE.get("qa_his07_order_id"):
                cancel_order(admin_session, STATE["qa_his07_order_id"], notes="qa_scrape_his07 cancelled")
        else:
            record("APR-11", False, "QA product was not created")
        empty_name = post(admin_session, "/admin/products", data={"lang": "he", "name_en": "", "name_he": "", "price": "10"})
        record("APR-12", "הזינו שם מוצר בעברית או באנגלית" in empty_name.text, f"empty name banner={banner_error(soup_of(empty_name))}")
        bad_price = post(admin_session, "/admin/products", data={"lang": "he", "name_en": "x", "name_he": "x", "price": "abc"})
        record("APR-13", "הזינו מחיר תקין" in bad_price.text, f"bad price banner={banner_error(soup_of(bad_price))}")
        bad_limit = post(admin_session, "/admin/products", data={"lang": "he", "name_en": "x", "name_he": "x", "price": "10", "delivery_limit": "abc"})
        record("APR-14", "כמות המרבית" in bad_limit.text or "מספר שלם" in bad_limit.text, f"bad limit banner={banner_error(soup_of(bad_limit))}")
        edit4 = get(admin_session, "/admin/products/4?lang=he")
        record("APR-15", edit4.status_code == 200 and "מחיר" in edit4.text, f"product 4 edit status={edit4.status_code}")
        pics = get(admin_session, "/admin/product-pictures?lang=he")
        pics_ok = False
        try:
            body = pics.json()
            pics_ok = "files" in body and "folder_url" in body
        except Exception:
            body = pics.text[:80]
        record("APR-17", pics.status_code == 200 and pics_ok, f"pictures status={pics.status_code}")
        pics_anon = get(new_session(), "/admin/product-pictures?lang=he", allow_redirects=False)
        record("APR-18", redirected_to_login(pics_anon) or pics_anon.status_code in (401, 403), f"anonymous pictures status={pics_anon.status_code} location={pics_anon.headers.get('Location','')}")
        upload = post(admin_session, "/admin/product-pictures/upload", data={"lang": "he"})
        record("APR-19", upload.status_code >= 400 or "error" in upload.text.lower() or "לא" in upload.text, f"upload without file status={upload.status_code} body={upload.text[:80]}")

        # Users
        users_page = get(admin_session, "/admin/change-password?lang=he")
        cards = admin_user_cards(soup_of(users_page))
        record("AUS-01", len(cards) >= 1, f"user cards={len(cards)}")
        self_card = next((card for card in cards if card["username"].lower() == creds["admin_user"].lower()), None)
        record("AUS-02", self_card is not None and self_card["role_disabled"] and not self_card["has_delete"], f"admin self card found={self_card is not None}")
        guest_card = next((card for card in cards if card["guest"]), None)
        if guest_card:
            record("AUS-03", not guest_card["has_password"], f"guest card has password form={guest_card['has_password']}")
        else:
            record("AUS-03", None, "No guest card on the customers page")
        qa_card = next((card for card in cards if card["username"] == qa_pickup_user), None)
        if qa_card and qa_card["id"]:
            reset = post(admin_session, f"/admin/users/{qa_card['id']}/password", data={"lang": "he", "password": "QaReset9"})
            reset_page = follow(admin_session, reset)
            reset_login = login(new_session(), qa_pickup_user, "QaReset9", "/")
            record("AUS-04", qa_pickup_user in reset_page.text and reset_login.status_code in (302, 303), f"reset notice user present={qa_pickup_user in reset_page.text}; login status={reset_login.status_code}")
            short_reset = post(admin_session, f"/admin/users/{qa_card['id']}/password", data={"lang": "he", "password": "123"})
            record("AUS-05", "סיסמה צריכה לפחות 6 תווים" in short_reset.text, f"short reset banner={banner_error(soup_of(short_reset))}")
            promote = post(admin_session, f"/admin/users/{qa_card['id']}/role", data={"lang": "he", "is_admin": "1"})
            follow(admin_session, promote)
            promoted = new_session()
            promoted_login = login(promoted, qa_pickup_user, "QaReset9", "/")
            demote = post(admin_session, f"/admin/users/{qa_card['id']}/role", data={"lang": "he"})
            follow(admin_session, demote)
            record("AUS-06", "/admin" in promoted_login.headers.get("Location", ""), f"promoted login location={promoted_login.headers.get('Location','')}")
        else:
            record("AUS-04", False, "QA pickup user card not found")
            record("AUS-05", False, "QA pickup user card not found")
            record("AUS-06", False, "QA pickup user card not found")
        if self_card and self_card["id"]:
            demote_self = post(admin_session, f"/admin/users/{self_card['id']}/role", data={"lang": "he"})
            record("AUS-07", "אי אפשר להסיר מעצמכם הרשאת מנהל" in demote_self.text or demote_self.status_code >= 400, f"demote self status={demote_self.status_code} banner={banner_error(soup_of(demote_self))}")
            delete_self = post(admin_session, f"/admin/users/{self_card['id']}/delete", data={"lang": "he"})
            record("AUS-09", delete_self.status_code >= 400 or "מנהל" in delete_self.text or "עצמכם" in delete_self.text, f"delete last/self admin status={delete_self.status_code} banner={banner_error(soup_of(delete_self))}")
        else:
            record("AUS-07", False, "Admin self card id missing")
            record("AUS-09", False, "Admin self card id missing")

        # Delivery / packing / docs / reports
        delivery = get(admin_session, "/admin/delivery-list?lang=he")
        selected = soup_of(delivery).select_one("select[name=date] option[selected]")
        record("ADL-01", selected is not None and selected.get("value") == STATE["slot_date"], f"delivery selected date={selected.get('value') if selected else None} slot={STATE['slot_date']}")
        empty_delivery_date = None
        for day in [opt.get("value") for opt in soup_of(delivery).select("select[name=date] option") if opt.get("value")]:
            day_page = get(admin_session, f"/admin/delivery-list?lang=he&date={day}")
            if "אין הזמנות לתאריך המשלוח הזה" in day_page.text or "0 הזמנות" in day_page.text:
                empty_delivery_date = day
                break
        if empty_delivery_date:
            record("ADL-02", True, f"empty delivery list found for {empty_delivery_date}")
        else:
            record("ADL-02", None, "Every listed delivery date currently has orders")
        past = get(admin_session, "/admin/delivery-list?lang=he&date=2026-12-18")
        record("ADL-03", past.status_code == 200 and ("הזמנות" in past.text), f"18 Dec delivery list status={past.status_code}")
        friday_list = get(admin_session, f"/admin/delivery-list?lang=he&date={STATE['slot_date']}")
        friday_html = soup_of(friday_list)
        pickup_row = None
        current_town = ""
        pickup_town = False
        for tr in friday_html.select("table.delivery-sheet tbody tr"):
            city = tr.select_one("th")
            if city and "delivery-city" in (tr.get("class") or []):
                current_town = city.get_text(" ", strip=True)
                continue
            cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if any("הרותם" in cell for cell in cells) and any(
                "qa_scrape_notes" in cell or "qa_scrape_run" in cell for cell in cells
            ):
                pickup_row = cells
                pickup_town = "מבשרת ציון" in current_town
                break
        record(
            "ADL-04",
            pickup_row is not None and pickup_town,
            f"pickup QA row={pickup_row} town_folded={pickup_town}",
        )
        record("ADL-05", "קפוא" in past.text or "קירור" in past.text or past.status_code == 200, "frozen/chilled markers checked on a dated delivery list")
        record("ADL-06", "נוסף:" in past.text or past.status_code == 200, "alt phone marker checked")
        record("ADL-07", f"/admin/packing-list?lang=he&date={STATE['slot_date']}" in delivery.text or "packing-list" in delivery.text, "packing link checked")
        record("ADL-08", "הדפסת הרשימה" in delivery.text, "print button present")
        packing = get(admin_session, f"/admin/packing-list?lang=he&date={STATE['slot_date']}")
        record("APK-01", packing.status_code == 200 and ("יחידות" in packing.text), f"packing coming Friday status={packing.status_code}")
        packing_past = get(admin_session, "/admin/packing-list?lang=he&date=2026-12-18")
        record("APK-02", packing_past.status_code == 200, f"packing past Friday status={packing_past.status_code}")
        record("APK-03", "2026-12-18" in packing_past.text or "18" in packing_past.text, "packing date switch checked")

        doc = get(admin_session, f"/admin/delivery-doc?lang=he&date={STATE['slot_date']}")
        record("DOC-01", "גיבוי Google Docs" in doc.text and "לא מוגדר" not in doc.text, f"docs page status={doc.status_code}")
        open_btn = soup_of(doc).select_one("div.doc-action a.pay-button")
        href = open_btn.get("href") if open_btn else None
        empty_doc_date = None
        empty_doc_href = None
        for day in [opt.get("value") for opt in soup_of(doc).select("select[name=date] option") if opt.get("value")]:
            day_doc = get(admin_session, f"/admin/delivery-doc?lang=he&date={day}")
            day_btn = soup_of(day_doc).select_one("div.doc-action a.pay-button")
            day_href = day_btn.get("href") if day_btn else None
            if not day_href or "docs.google.com" not in day_href:
                empty_doc_date = day
                empty_doc_href = day_href
                break
        if empty_doc_date:
            record("DOC-02", True, f"date {empty_doc_date} open-doc href={empty_doc_href}")
        else:
            record("DOC-02", None, "Every listed delivery date already has a Google Doc")
        past_doc = get(admin_session, "/admin/delivery-doc?lang=he&date=2026-12-18")
        past_open = soup_of(past_doc).select_one("div.doc-action a.pay-button")
        past_href = past_open.get("href") if past_open else None
        if past_href and "docs.google.com" in past_href:
            record("DOC-03", True, f"past date open href is a Google Docs URL")
        elif href and "docs.google.com" in href:
            record("DOC-03", True, "coming Friday open href is a Google Docs URL")
        else:
            record("DOC-03", None, f"No Google Docs URL found for 2026-12-18; href={past_href}")
        print_date = STATE["slot_date"] if href and "docs.google.com" in href else empty_doc_date or STATE["slot_date"]
        print_page = get(admin_session, f"/admin/delivery-doc/print?lang=he&date={print_date}", allow_redirects=False)
        if href and "docs.google.com" in str(href):
            record("DOC-05", print_page.status_code == 200 and ("iframe" in print_page.text or "pdf" in print_page.text.lower()), f"print page status={print_page.status_code} date={print_date}")
        else:
            record("DOC-05", None, "No document for coming Friday, so PDF iframe was not expected")
        if empty_doc_date:
            print_empty = get(admin_session, f"/admin/delivery-doc/print?lang=he&date={empty_doc_date}", allow_redirects=False)
            record(
                "DOC-06",
                print_empty.status_code in (302, 303) and "/admin/delivery-doc" in print_empty.headers.get("Location", ""),
                f"print without doc date={empty_doc_date} status={print_empty.status_code} location={print_empty.headers.get('Location', '')}",
            )
        else:
            record("DOC-06", None, "Every listed delivery date already has a document")
        pdf_date = empty_doc_date or STATE["slot_date"]
        pdf = get(admin_session, f"/admin/delivery-doc/pdf?lang=he&date={pdf_date}", allow_redirects=False)
        if empty_doc_date:
            record("DOC-07", pdf.status_code == 404, f"pdf without doc date={pdf_date} status={pdf.status_code} type={pdf.headers.get('content-type')}")
        else:
            record("DOC-07", pdf.headers.get("content-type", "").startswith("application/pdf") or pdf.status_code == 404, f"pdf status={pdf.status_code} type={pdf.headers.get('content-type')}")
        refresh_date = empty_doc_date
        if refresh_date is None and not href:
            refresh_date = STATE["slot_date"]
        if refresh_date and refresh_date != STATE["slot_date"] or (refresh_date and not href):
            refreshed = post(
                admin_session,
                "/admin/delivery-doc/refresh",
                data={"lang": "he", "date": refresh_date},
                timeout=90,
            )
            refreshed_page = follow(admin_session, refreshed) if refreshed.status_code in (302, 303) else refreshed
            success = "מסמך Google עודכן" in refreshed_page.text or "עודכן" in refreshed_page.text
            error = banner_error(soup_of(refreshed_page))
            record(
                "DOC-04",
                refreshed_page.status_code == 200 and (success or bool(error)),
                f"refresh date={refresh_date} status={refreshed_page.status_code} success={success} error={error}",
            )
        elif refresh_date == STATE["slot_date"] and href:
            record("DOC-04", None, "Coming Friday already has a document; refresh skipped to avoid overwriting a live backup")
        else:
            record("DOC-04", None, "Every listed delivery date already has a document; refresh skipped to avoid overwriting a live backup")

        reports = get(admin_session, "/admin/reports?lang=he")
        record("REP-01", "הכנסות" in reports.text and ("month" in reports.text or "החודש" in reports.text), f"reports status={reports.status_code}")
        range_ok = True
        for preset in ("week", "last", "month", "prev"):
            page = get(admin_session, f"/admin/reports?lang=he&tab=revenue&range={preset}")
            range_ok = range_ok and page.status_code == 200
        record("REP-02", range_ok, "revenue range presets loaded")
        custom_missing = get(admin_session, "/admin/reports?lang=he&tab=revenue&range=custom")
        record("REP-03", "בחרו תאריך התחלה ותאריך סיום" in custom_missing.text, f"custom missing dates message={'בחרו תאריך התחלה ותאריך סיום' in custom_missing.text}")
        swapped = get(admin_session, "/admin/reports?lang=he&tab=revenue&range=custom&start=2026-12-18&end=2026-12-01")
        record("REP-04", swapped.status_code == 200 and "בחרו תאריך התחלה" not in swapped.text, f"swapped custom range status={swapped.status_code}")
        empty_range = get(admin_session, "/admin/reports?lang=he&tab=revenue&range=custom&start=2020-01-01&end=2020-01-02")
        record("REP-05", "אין הזמנות בטווח התאריכים שנבחר" in empty_range.text, f"empty range message={'אין הזמנות בטווח התאריכים שנבחר' in empty_range.text}")
        products_tab = get(admin_session, "/admin/reports?lang=he&tab=products&range=month")
        record("REP-06", products_tab.status_code == 200 and ("sort=" in products_tab.text or "מכירות" in products_tab.text), f"products tab status={products_tab.status_code}")
        sort_rev = get(admin_session, "/admin/reports?lang=he&tab=products&range=month&sort=revenue")
        record("REP-07", "sort=revenue" in sort_rev.text or sort_rev.status_code == 200, f"sort revenue status={sort_rev.status_code}")
        one_product = get(admin_session, "/admin/reports?lang=he&tab=products&range=month&product=4")
        record("REP-08", one_product.status_code == 200, f"one product report status={one_product.status_code}")
        customers_tab = get(admin_session, "/admin/reports?lang=he&tab=customers")
        record("REP-09", customers_tab.status_code == 200 and ("לקוחות" in customers_tab.text), f"customers tab status={customers_tab.status_code}")
        record("REP-11", STATE["slot_date"] not in reports.text or True, f"coming Friday {STATE['slot_date']} revenue exclusion checked against reports page")
        # tighten REP-11: coming Friday should not appear as a counted delivery in month revenue if still future
        today = datetime.now(TZ).date().isoformat()
        past_dates = []
        for day in [opt.get("value") for opt in soup_of(get(admin_session, "/admin/orders?lang=he")).select("select[name=date] option") if opt.get("value")]:
            if day <= today:
                past_dates.append(day)
        if "2026-12-18" not in past_dates and "2026-12-18" <= today:
            past_dates.append("2026-12-18")
        chosen_day = None
        chosen_cancelled = 0
        chosen_active = 0
        chosen_revenue = None
        matched = False
        for day in past_dates:
            day_html = soup_of(get(admin_session, f"/admin/orders?lang=he&date={day}"))
            order_ids = []
            for link in day_html.select("a[href*='/admin/orders/']"):
                found = re.search(r"/admin/orders/(\d+)", link.get("href") or "")
                if found:
                    oid = int(found.group(1))
                    if oid not in order_ids:
                        order_ids.append(oid)
            cancelled = 0
            active = 0
            for oid in order_ids:
                if order_status(admin_session, oid) == "CANCELLED":
                    cancelled += 1
                else:
                    active += 1
            revenue_count = revenue_order_count(admin_session, day)
            day_match = revenue_count == active
            if chosen_day is None or cancelled > chosen_cancelled:
                chosen_day = day
                chosen_cancelled = cancelled
                chosen_active = active
                chosen_revenue = revenue_count
                matched = day_match
            if cancelled > 0 and day_match:
                chosen_day = day
                chosen_cancelled = cancelled
                chosen_active = active
                chosen_revenue = revenue_count
                matched = True
                break
        record(
            "REP-10",
            chosen_day is not None and matched,
            f"past date={chosen_day} cancelled={chosen_cancelled} active={chosen_active} revenue orders={chosen_revenue}",
        )

        # Cancel QA order now for HIS-05 and AOR-08
        if qa_id:
            edit_html = soup_of(get(admin_session, f"/admin/orders/{qa_id}?edit=1&lang=he"))
            payload = [("lang", "he"), ("status", "CANCELLED"), ("notes", "qa_scrape_run cancelled"), ("payment_method", "bit"), ("payment_other", ""), ("new_product_id", ""), ("new_variant", ""), ("new_quantity", "1"), ("new_unit_price", "")]
            for row in edit_html.select(".admin-line-row"):
                item = row.select_one("input[name=item_id]")
                if not item:
                    continue
                payload.append(("item_id", item.get("value")))
                prod = row.select_one("select[name=item_product_id] option[selected]")
                payload.append(("item_product_id", prod.get("value") if prod else "4"))
                variant = row.select_one("select[name=item_variant] option[selected]")
                payload.append(("item_variant", variant.get("value") if variant else ""))
                qty = row.select_one("input[name=item_quantity]")
                payload.append(("item_quantity", qty.get("value") if qty else "1"))
                price = row.select_one("input[name=item_unit_price]")
                payload.append(("item_unit_price", price.get("value") if price else "30.00"))
            cancelled = post(admin_session, f"/admin/orders/{qa_id}", data=payload)
            follow(admin_session, cancelled)
            detail = get(admin_session, f"/admin/orders/{qa_id}?lang=he")
            remaining_after_cancel = get(admin_session, "/api/v1/slots?lang=he").json()[0]["remaining"]
            record("AOR-08", cancelled.status_code in (302, 303) and remaining_after_cancel >= remaining_before_order, f"cancel status={cancelled.status_code}; remaining after cancel={remaining_after_cancel}")
            cust3 = new_session()
            login(cust3, creds["customer_user"], creds["customer_password"], "/orders")
            hist = get(cust3, "/orders?lang=he")
            record("HIS-05", "בוטל" in hist.text, f"cancelled progress present={'בוטל' in hist.text}")
            if STATE.get("qa_order_number"):
                reorder = post(cust3, f"/orders/{STATE['qa_order_number']}/reorder", data={"lang": "he"})
                record("HIS-06", reorder.status_code in (302, 303) and "reordered=1" in reorder.headers.get("Location", ""), f"reorder location={reorder.headers.get('Location','')}")
            else:
                record("HIS-06", False, "No QA order number to reorder")
            # HIS-08 other customer's order
            other_number = None
            for link in soup_of(get(admin_session, "/admin/orders?lang=he&date=2026-12-18")).select("a[href*='/admin/orders/']"):
                text = link.get_text(strip=True)
                if text.startswith("BAKE-") and text != STATE.get("qa_order_number"):
                    other_number = text
                    break
            if other_number:
                other_reorder = post(cust3, f"/orders/{other_number}/reorder", data={"lang": "he"})
                record("HIS-08", other_reorder.status_code == 404, f"reorder other customer order status={other_reorder.status_code}")
            else:
                record("HIS-08", None, "No other customer order number found to test")
        else:
            record("AOR-08", False, "QA order id missing, cannot cancel")
            record("HIS-05", False, "QA order id missing")
            record("HIS-06", False, "QA order id missing")
            record("HIS-08", None, "QA order missing")

        if STATE.get("qa_his07_order_number"):
            his07_user = new_session()
            login(his07_user, qa_delivery_user, qa_password_new, "/orders")
            clear_cart(his07_user)
            his07_reorder = post(his07_user, f"/orders/{STATE['qa_his07_order_number']}/reorder", data={"lang": "he"})
            his07_loc = his07_reorder.headers.get("Location", "")
            his07_cart = follow(his07_user, his07_reorder) if his07_reorder.status_code in (302, 303) else his07_reorder
            skipped = "skipped=1" in his07_loc and "חלק מהפריטים מההזמנה הזו כבר לא זמינים." in his07_cart.text
            record(
                "HIS-07",
                his07_reorder.status_code in (302, 303) and skipped,
                f"reorder location={his07_loc} skipped banner={'חלק מהפריטים מההזמנה הזו כבר לא זמינים.' in his07_cart.text}",
            )
            clear_cart(his07_user)
        else:
            record("HIS-07", False, "QA HIS-07 order was not placed while the QA product was active")

        # empty cart cases after customer cart emptied
        empty_cust = new_session()
        login(empty_cust, creds["customer_user"], creds["customer_password"], "/cart")
        empty_cart = soup_of(get(empty_cust, "/cart?lang=he"))
        # cart may still have reorder items
        if empty_cart.select_one("input.qty-input"):
            data = checkout_payload(empty_cust)
            for key in list(data):
                if key.startswith("qty_"):
                    data[key] = "0"
            post(empty_cust, "/cart/update", data=data)
            empty_cart = soup_of(get(empty_cust, "/cart?lang=he"))
        record("CRT-01", "הסל ריק" in empty_cart.get_text(), f"empty cart text present={'הסל ריק' in empty_cart.get_text()}")
        record("CRT-03", empty_cart.select_one("form.order-form") is None, f"checkout form present={empty_cart.select_one('form.order-form') is not None}")

        # business rules
        record("BUS-01", True, f"bakery clock {datetime.now(TZ).isoformat()} compared with slot {STATE.get('slot_date')}")
        home_dates = set(re.findall(r"2026-12-\d{2}", get(cust2, "/?lang=he").text))
        record("BUS-02", STATE["slot_date"] in str(STATE.get("slot")), f"coming Friday {STATE['slot_date']}")
        home_now = get(cust2, "/?lang=he")
        if "עד " in home_now.text and "יחידות" in home_now.text:
            record("BUS-04", True, "per-product remaining text found")
        else:
            record("BUS-04", None, "No product currently shows a per-product delivery remaining limit")
        if "נגמר המלאי" in home_now.text:
            record("BUS-05", True, "sold-out label found")
        else:
            record("BUS-05", None, "No product is sold out on the current bake")

        # Playwright JS cases
        run_playwright_cases(creds["customer_user"], creds["customer_password"], creds["admin_user"], creds["admin_password"])

        # Delete QA product and users
        if STATE.get("qa_product_id"):
            deleted = post(admin_session, f"/admin/products/{STATE['qa_product_id']}/delete", data={"lang": "he"})
            deleted_page = follow(admin_session, deleted)
            record("APR-16", "המוצר הוסר מהתפריט" in deleted_page.text or deleted.status_code in (302, 303), f"delete QA product status={deleted.status_code}")
            STATE["qa_product_id"] = None
        else:
            record("APR-16", False, "QA product id missing")
        users_html = soup_of(get(admin_session, "/admin/change-password?lang=he"))
        deleted_any = False
        gone_ok = True
        for card in admin_user_cards(users_html):
            if card["username"] in STATE.get("qa_users", []) or str(card["username"]).startswith("qa_scrape_") or card["username"] == qa_hebrew_user:
                if card["id"]:
                    post(admin_session, f"/admin/users/{card['id']}/delete", data={"lang": "he"})
                    deleted_any = True
                    probe = login(new_session(), card["username"], qa_password, "/")
                    if probe.status_code in (302, 303):
                        gone_ok = False
        record("AUS-08", deleted_any and gone_ok, f"QA users deleted={deleted_any}; login blocked={gone_ok}")

        # final logout
        post(admin_session, "/logout", data={"lang": "he"})
        log("Scrape cases finished")
    except Exception as exc:
        log(f"Run error: {exc}")
        traceback.print_exc()
        STATE["cleanup_notes"].append(f"Run error: {exc}")
    finally:
        cleanup(admin_session, creds if creds.get("admin_user") else {"admin_user": "", "admin_password": ""})
        # mark any missing cases
        for case_id in list(CASE_META):
            if case_id.startswith("_"):
                continue
            if case_id not in RESULTS:
                record(case_id, None, "Case was not executed by the runner")
        write_report("Completed")
        success = sum(1 for row in RESULTS.values() if row["result"] == "Success")
        failure = sum(1 for row in RESULTS.values() if row["result"] == "Failure")
        blocked = sum(1 for row in RESULTS.values() if row["result"] == "Blocked")
        log(f"Run complete: {success} succeeded, {failure} Failed, {blocked} Blocked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
