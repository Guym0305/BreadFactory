import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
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
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(payments.router)
app.include_router(pages)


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
