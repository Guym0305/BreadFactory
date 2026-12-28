"""A restart must not undo what the admin saved on catalog products."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-seed-products.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-seed-products.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["SESSION_SECRET"] = "test-session-secret"

from app.config import get_settings

get_settings.cache_clear()

from app.database import SessionLocal
from app.migrate import run_migrations
from app.models.bakery import Product
from app.seed import SEED_PRODUCTS, seed_products

KHACHAPURI = "Khachapuri-Style Pastry, 100% Sourdough"
OLIVE = "Country Sourdough with Olives & Lemon Zest"
SPELT = "100% Whole Spelt Sourdough"


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    run_migrations()
    db = SessionLocal()
    try:
        seed_products(db)
        expect(db.query(Product).count() == len(SEED_PRODUCTS), "first boot should create the full catalog")
        expect(
            db.query(Product).filter(Product.is_active.is_(True)).count() == len(SEED_PRODUCTS),
            "first boot products should be active",
        )

        ids = {name: db.query(Product).filter(Product.name_en == name).one().id for name in (KHACHAPURI, OLIVE, SPELT)}
        db.get(Product, ids[KHACHAPURI]).is_active = False
        db.get(Product, ids[OLIVE]).is_active = False
        spelt = db.get(Product, ids[SPELT])
        spelt.name = spelt.name_en = "Renamed Spelt"
        spelt.name_he = "כוסמין בשם חדש"
        spelt.price = 37.0
        spelt.description_he = "תיאור מהניהול"
        spelt.ingredients_he = "רכיבים מהניהול"
        db.commit()

        seed_products(db)
        db.expire_all()

        expect(db.get(Product, ids[KHACHAPURI]).is_active is False, "inactive khachapuri came back after a restart")
        expect(db.get(Product, ids[OLIVE]).is_active is False, "inactive olive loaf came back after a restart")
        spelt = db.get(Product, ids[SPELT])
        expect(spelt.price == 37.0, "admin price was overwritten")
        expect(spelt.name_he == "כוסמין בשם חדש", "admin name was overwritten")
        expect(spelt.description_he == "תיאור מהניהול", "admin description was overwritten")
        expect(spelt.ingredients_he == "רכיבים מהניהול", "admin ingredients were overwritten")
        expect(db.query(Product).count() == len(SEED_PRODUCTS), "a renamed product was created a second time")
    finally:
        db.close()
    print("seed products ok")


if __name__ == "__main__":
    main()
