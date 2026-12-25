"""Canonical URLs for SEO and outgoing email links."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import Request

from app.config import get_settings
from app.i18n import DEFAULT_LANG


def site_origin() -> str:
    return get_settings().public_base_url.rstrip("/")


def page_url(path: str, *, lang: str = DEFAULT_LANG, query: dict[str, str] | None = None) -> str:
    """Absolute URL for a path; Hebrew omits lang, English uses ?lang=en."""
    clean = path if path.startswith("/") else f"/{path}"
    parts = urlsplit(clean)
    base_path = parts.path or "/"
    params: dict[str, str] = dict(query or {})
    if parts.query:
        for key, value in parse_qsl(parts.query, keep_blank_values=True):
            params.setdefault(key, value)
    if lang != DEFAULT_LANG:
        params["lang"] = lang
    else:
        params.pop("lang", None)
    encoded = urlencode(params)
    url = f"{site_origin()}{base_path}"
    if encoded:
        url = f"{url}?{encoded}"
    if parts.fragment:
        url = f"{url}#{parts.fragment}"
    return url


def request_seo_lang(request: Request) -> str:
    return "en" if request.query_params.get("lang") == "en" else DEFAULT_LANG


def canonical_for_request(request: Request) -> str:
    return page_url(request.url.path, lang=request_seo_lang(request), query=dict(request.query_params))