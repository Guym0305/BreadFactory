import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from urllib.parse import urlencode

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import orders, payments, products
from app.database import SessionLocal
from app.migrate import run_migrations
from app.seed import seed_products
from app.services.auth import SESSION_COOKIE, session_user_id
from app.services.order_mail import order_mail_status
from app.services.product_pictures import pictures_enabled, sync_product_pictures_from_drive
from app.web import router as pages

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _startup() -> None:
    run_migrations()
    logger.info("Order notify email: %s", order_mail_status())
    db = SessionLocal()
    try:
        seed_products(db)
        if pictures_enabled():
            try:
                updated = sync_product_pictures_from_drive(db)
                logger.info("Drive catalog pictures updated: %s", updated)
            except Exception:
                logger.exception("Could not sync product pictures from Google Drive")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Run sync DB setup off the event loop (avoids SQLite/Alembic deadlock under uvicorn).
    await asyncio.to_thread(_startup)
    yield


app = FastAPI(title="Bread Factory", lifespan=lifespan)
app_dir = Path(__file__).resolve().parent
static_dir = app_dir / "static"
seo_assets = app_dir / "seo_assets"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(payments.router)
app.include_router(pages)


@app.middleware("http")
async def canonical_host_and_lang(request, call_next):
    host = (request.headers.get("host") or "").split(":")[0].lower()
    forwarded = request.headers.get("x-forwarded-proto", "")
    proto = forwarded.split(",")[-1].strip().lower() if forwarded else request.url.scheme

    if host == "www.lehembahar.com":
        target = f"https://lehembahar.com{request.url.path}"
        if request.url.query:
            target = f"{target}?{request.url.query}"
        return RedirectResponse(target, status_code=301)

    if host == "lehembahar.com" and proto == "http":
        target = f"https://lehembahar.com{request.url.path}"
        if request.url.query:
            target = f"{target}?{request.url.query}"
        return RedirectResponse(target, status_code=301)

    if request.method in ("GET", "HEAD") and request.query_params.get("lang") == "he":
        kept = [(key, value) for key, value in request.query_params.multi_items() if key != "lang"]
        target = request.url.path
        if kept:
            target = f"{target}?{urlencode(kept)}"
        if request.url.fragment:
            target = f"{target}#{request.url.fragment}"
        return RedirectResponse(target, status_code=301)

    return await call_next(request)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    if "text/html" in response.headers.get("content-type", ""):
        response.headers["Cache-Control"] = "no-store"
    # Drop cookies from a previous Cloud Run revision so users land on login.
    if request.cookies.get(SESSION_COOKIE) and session_user_id(request) is None:
        response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    return FileResponse(seo_assets / "robots.txt", media_type="text/plain")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml():
    return FileResponse(seo_assets / "sitemap.xml", media_type="application/xml")


@app.get("/favicon.ico", include_in_schema=False)
def favicon_ico():
    return FileResponse(
        static_dir / "images" / "logo-mark.png",
        media_type="image/png",
    )
