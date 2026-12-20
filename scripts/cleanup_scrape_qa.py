#!/usr/bin/env python3
"""Cancel leftover QA scrape orders and delete QA users/products."""

from __future__ import annotations

import re
from pathlib import Path

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://breadfactory-git-949301593986.europe-west1.run.app"


def load_env() -> dict[str, str]:
    values = {}
    for raw in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def main() -> None:
    env = load_env()
    session = requests.Session()
    session.verify = False
    session.get(BASE + "/login?lang=he", timeout=40)
    login = session.post(
        BASE + "/login",
        data={
            "username": env["Test_Admin_User"],
            "password": env["Test_Admin_Password"],
            "lang": "he",
            "next": "/admin",
        },
        timeout=40,
        allow_redirects=True,
        headers={"Origin": BASE, "Referer": BASE + "/login"},
    )
    print("admin login", login.status_code, login.url)

    orders = session.get(BASE + "/admin/orders?lang=he&date=2026-12-25", timeout=40)
    html = BeautifulSoup(orders.text, "html.parser")
    for link in html.select("a[href*='/admin/orders/']"):
        number = link.get_text(strip=True)
        href = link.get("href", "")
        match = re.search(r"/admin/orders/(\d+)", href)
        if not match or not number.startswith("BAKE-"):
            continue
        order_id = match.group(1)
        detail = session.get(BASE + f"/admin/orders/{order_id}?lang=he", timeout=40)
        if "qa_scrape" not in detail.text and number != "BAKE-20261225-650":
            continue
        edit = BeautifulSoup(
            session.get(BASE + f"/admin/orders/{order_id}?edit=1&lang=he", timeout=40).text,
            "html.parser",
        )
        payload = [
            ("lang", "he"),
            ("status", "CANCELLED"),
            ("notes", "qa_scrape_run cancelled"),
            ("payment_method", "bit"),
            ("payment_other", ""),
            ("new_product_id", ""),
            ("new_variant", ""),
            ("new_quantity", "1"),
            ("new_unit_price", ""),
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
            payload.append(("item_unit_price", price.get("value") if price else "30.00"))
        saved = session.post(
            BASE + f"/admin/orders/{order_id}",
            data=payload,
            timeout=40,
            allow_redirects=True,
            headers={"Origin": BASE, "Referer": BASE + "/admin"},
        )
        print("cancel", number, saved.status_code)

    products = BeautifulSoup(
        session.get(BASE + "/admin/update-content?lang=he", timeout=40).text,
        "html.parser",
    )
    for row in products.select("#product-order tr[data-product-id]"):
        name = row.get_text(" ", strip=True)
        if "בדיקת סקרייפ" in name or "QA scrape" in name:
            pid = row.get("data-product-id")
            deleted = session.post(
                BASE + f"/admin/products/{pid}/delete",
                data={"lang": "he"},
                timeout=40,
                allow_redirects=True,
                headers={"Origin": BASE, "Referer": BASE + "/admin"},
            )
            print("delete product", pid, deleted.status_code)

    users = BeautifulSoup(
        session.get(BASE + "/admin/change-password?lang=he", timeout=40).text,
        "html.parser",
    )
    for article in users.select("article.admin-user-card"):
        heading = article.select_one("h2")
        title = heading.get_text(" ", strip=True) if heading else ""
        username = title.split("·")[0].strip()
        delete_form = article.select_one("form[action*='/delete']")
        if not delete_form:
            continue
        if username.startswith("qa_scrape_") or username.startswith("בודק_קיואי"):
            action = delete_form.get("action")
            deleted = session.post(
                BASE + action,
                data={"lang": "he"},
                timeout=40,
                allow_redirects=True,
                headers={"Origin": BASE, "Referer": BASE + "/admin"},
            )
            print("delete user", username, deleted.status_code)

    slots = session.get(BASE + "/api/v1/slots?lang=he", timeout=40).json()
    print("slots", slots)
    products_api = session.get(BASE + "/api/v1/products", timeout=40).json()
    print("active products", [row["id"] for row in products_api])


if __name__ == "__main__":
    main()
