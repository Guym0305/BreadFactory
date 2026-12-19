import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

db_path = ROOT / "data" / "test-product-pictures.db"
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(db_path) + suffix)
    if candidate.exists():
        candidate.unlink()

os.environ["DATABASE_URL"] = "sqlite:///./data/test-product-pictures.db"
os.environ["DATABASE_URL_UNPOOLED"] = ""
os.environ["SESSION_SECRET"] = "test-session-secret"
os.environ["ADMIN_USERNAME"] = "Admin"
os.environ["ADMIN_PASSWORD"] = "bakery-admin-pass"
os.environ["GROW_API_KEY"] = ""
os.environ["GOOGLE_DOCS_BACKUP"] = "false"

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models.bakery import Product
from app.seed import seed_products
from app.services.product_pictures import (
    DrivePicture,
    catalog_image_url,
    normalize_product_image_url,
    parse_catalog_image_file_id,
    parse_drive_share_file_id,
    picture_urls_by_name,
    pictures_enabled,
    static_catalog_filename,
    sync_product_pictures_from_drive,
)


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def test_catalog_image_url_round_trip():
    file_id = "abc123XYZ_-9"
    url = catalog_image_url(file_id)
    expect(url == "/catalog-image/abc123XYZ_-9", url)
    expect(parse_catalog_image_file_id(url) == file_id, "catalog url should round-trip")


def test_parse_catalog_image_rejects_unknown_paths():
    expect(parse_catalog_image_file_id("/static/images/catalog/foo.jpg") is None, "static path")
    expect(parse_catalog_image_file_id("/catalog-image/") is None, "empty catalog id")


def test_drive_share_urls_become_catalog_urls():
    file_id = "1StpRMNPTyhcDke5jAGx6nUU7-8ZOl68e"
    share = f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"
    expect(parse_drive_share_file_id(share) == file_id, "share url id")
    expect(normalize_product_image_url(share) == catalog_image_url(file_id), "normalized share url")
    expect(
        normalize_product_image_url("/static/images/catalog/spelt-100.jpg")
        == "/static/images/catalog/spelt-100.jpg",
        "static path stays until Drive sync",
    )


def test_static_catalog_filename():
    expect(static_catalog_filename("/static/images/catalog/spelt-100.jpg") == "spelt-100.jpg", "filename")
    expect(static_catalog_filename("/catalog-image/abc123XYZ_-9") is None, "drive url is not static")


def test_picture_urls_by_name_is_case_insensitive():
    files = [
        DrivePicture(id="abc123XYZ_-9", name="Spelt-100.jpg", url="/catalog-image/abc123XYZ_-9"),
    ]
    mapping = picture_urls_by_name(files)
    expect(mapping["spelt-100.jpg"] == "/catalog-image/abc123XYZ_-9", "name map")


def test_pictures_enabled_follows_google_config():
    get_settings.cache_clear()
    os.environ.pop("GOOGLE_DRIVE_FOLDER_ID", None)
    os.environ.pop("GOOGLE_DRIVE_PICTURES_FOLDER_ID", None)
    os.environ["GOOGLE_DOCS_BACKUP"] = "false"
    get_settings.cache_clear()
    expect(pictures_enabled() is False, "pictures should be off")

    os.environ["GOOGLE_DOCS_BACKUP"] = "true"
    os.environ["GOOGLE_DRIVE_FOLDER_ID"] = "folder123"
    get_settings.cache_clear()
    expect(pictures_enabled() is True, "pictures should be on")
    os.environ["GOOGLE_DOCS_BACKUP"] = "false"
    os.environ.pop("GOOGLE_DRIVE_FOLDER_ID", None)
    get_settings.cache_clear()


def test_seed_keeps_drive_image_url():
    db = SessionLocal()
    try:
        product = (
            db.query(Product)
            .filter(Product.name_en == "100% Whole Spelt Sourdough")
            .one()
        )
        product.image_url = "/catalog-image/1StpRMNPTyhcDke5jAGx6nUU7-8ZOl68e"
        db.commit()
        seed_products(db)
        db.refresh(product)
        expect(
            product.image_url == "/catalog-image/1StpRMNPTyhcDke5jAGx6nUU7-8ZOl68e",
            f"seed overwrote drive image: {product.image_url}",
        )
    finally:
        db.close()


def test_sync_replaces_static_paths_with_drive_files():
    db = SessionLocal()
    try:
        product = (
            db.query(Product)
            .filter(Product.name_en == "100% Whole Spelt Sourdough")
            .one()
        )
        product.image_url = "/static/images/catalog/spelt-100.jpg"
        db.commit()

        files = [
            DrivePicture(
                id="1StpRMNPTyhcDke5jAGx6nUU7-8ZOl68e",
                name="spelt-100.jpg",
                url="/catalog-image/1StpRMNPTyhcDke5jAGx6nUU7-8ZOl68e",
            )
        ]

        import app.services.product_pictures as pictures

        original_enabled = pictures.pictures_enabled
        original_list = pictures.list_pictures
        pictures.pictures_enabled = lambda: True
        pictures.list_pictures = lambda: files
        try:
            changed = sync_product_pictures_from_drive(db)
        finally:
            pictures.pictures_enabled = original_enabled
            pictures.list_pictures = original_list

        db.refresh(product)
        expect(changed == 1, f"expected one rewrite, got {changed}")
        expect(
            product.image_url == "/catalog-image/1StpRMNPTyhcDke5jAGx6nUU7-8ZOl68e",
            product.image_url,
        )
    finally:
        db.close()


def main() -> None:
    test_catalog_image_url_round_trip()
    test_parse_catalog_image_rejects_unknown_paths()
    test_drive_share_urls_become_catalog_urls()
    test_static_catalog_filename()
    test_picture_urls_by_name_is_case_insensitive()
    test_pictures_enabled_follows_google_config()
    with TestClient(app):
        test_seed_keeps_drive_image_url()
        test_sync_replaces_static_paths_with_drive_files()
    print("product pictures ok")


if __name__ == "__main__":
    main()
