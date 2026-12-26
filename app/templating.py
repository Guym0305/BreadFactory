from datetime import timezone
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from app.i18n import DEFAULT_LANG, get_lang, language_switch, resolve_lang, set_lang, t
from app.seo import canonical_for_request, page_url, request_seo_lang, site_origin
from app.services.auth import WELCOME_COOKIE, consume_login_welcome
from app.services.cart import read_cart
from app.services.places import DELIVERY_CITIES, PICKUP_POINTS
from app.services.slots import BAKERY_TZ, DELIVERY_WINDOW, MONTHS, WEEKDAYS
from app.services.admin import cold_short_name
from app.services.variants import line_title, offers_version, product_ingredients, variant_label

PAYMENT_LABEL_KEYS = {
    "bit": "pay_bit",
    "paybox": "pay_paybox",
    "bank_transfer": "pay_bank_transfer",
    "cash": "pay_cash",
    "other": "pay_other",
}

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def render(request: Request, name: str, context: dict, status_code: int = 200) -> HTMLResponse:
    lang = context.get("lang") or resolve_lang(request)
    set_lang(lang)
    context["request"] = request
    context["lang"] = lang
    context.setdefault("week", "coming")
    context.setdefault("current_user", None)
    context.setdefault("cart_count", read_cart(request).loaf_count)
    welcome_name = context.pop("welcome_name", None)
    if welcome_name is None:
        welcome_name = consume_login_welcome(request)
    if welcome_name:
        context["welcome_message"] = t("welcome_back", name=welcome_name)
    else:
        context.setdefault("welcome_message", None)
    if name in ("login.html", "cart.html", "account.html"):
        context["delivery_cities"] = DELIVERY_CITIES
        context["pickup_points"] = PICKUP_POINTS
    context["switch_he"] = language_switch(request, "he")
    context["switch_en"] = language_switch(request, "en")
    response = HTMLResponse(templates.get_template(f"{lang}/{name}").render(context), status_code=status_code)
    response.set_cookie("bf_lang", lang, max_age=60 * 60 * 24 * 365, samesite="lax", path="/")
    if request.cookies.get(WELCOME_COOKIE):
        response.delete_cookie(WELCOME_COOKIE, path="/")
    return response


def money(value: float) -> str:
    amount = float(value)
    if abs(amount - round(amount)) < 0.001:
        return f"₪{amount:.0f}"
    return f"₪{amount:.2f}"


def placed_when(value) -> str:
    """Order placement time in the bakery's local clock."""
    if value is None:
        return "—"
    created = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return created.astimezone(BAKERY_TZ).strftime("%Y-%m-%d %H:%M")


def delivery_label(value, lang: str = "en") -> str:
    chosen = lang if lang in WEEKDAYS else "en"
    weekday = WEEKDAYS[chosen][value.weekday()]
    month = MONTHS[chosen][value.month - 1]
    if chosen == "he":
        return f"{weekday}, {value.day} ב{month}"
    return f"{weekday}, {value.day} {month}"


def payment_label(method: str | None, other: str | None = None) -> str:
    if not method:
        return ""
    key = PAYMENT_LABEL_KEYS.get(method)
    if key is None:
        return method
    label = t(key)
    if method == "other" and other:
        return f"{label}: {other}"
    return label


def product_name(product, lang: str | None = None) -> str:
    chosen = lang or get_lang()
    if product is None:
        return "לחם" if chosen == "he" else "Loaf"
    if chosen == "he":
        return (product.name_he or product.name or "").strip() or "לחם"
    english = (getattr(product, "name_en", None) or "").strip()
    if not english or english.lower() == "none":
        fallback = (product.name_he or product.name or "").strip()
        return fallback or "Loaf"
    return english


templates.env.filters["money"] = money
templates.env.filters["delivery_label"] = delivery_label
templates.env.filters["placed_when"] = placed_when
templates.env.filters["payment_label"] = payment_label
templates.env.globals["delivery_window"] = DELIVERY_WINDOW
templates.env.globals["payment_label"] = payment_label
templates.env.globals["offers_version"] = offers_version
templates.env.globals["variant_label"] = variant_label
templates.env.globals["line_title"] = line_title
templates.env.globals["cold_short_name"] = cold_short_name
templates.env.globals["product_ingredients"] = product_ingredients
templates.env.globals["site_origin"] = site_origin
templates.env.globals["page_url"] = page_url
templates.env.globals["canonical_for_request"] = canonical_for_request
templates.env.globals["request_seo_lang"] = request_seo_lang
templates.env.globals["delivery_localities"] = DELIVERY_CITIES
templates.env.filters["product_name"] = product_name


def redirect_path(path: str, lang: str | None = None) -> str:
    chosen = lang or get_lang()
    parts = urlsplit(path)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.pop("lang", None)
    if chosen != DEFAULT_LANG:
        query["lang"] = chosen
    encoded = urlencode(query)
    base = parts.path or "/"
    target = f"{base}?{encoded}" if encoded else base
    if parts.fragment:
        target = f"{target}#{parts.fragment}"
    return target
