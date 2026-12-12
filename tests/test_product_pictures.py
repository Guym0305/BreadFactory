from app.services.product_pictures import (
    catalog_image_url,
    parse_catalog_image_file_id,
    pictures_enabled,
)


def test_catalog_image_url_round_trip():
    file_id = "abc123XYZ_-9"
    url = catalog_image_url(file_id)
    assert url == "/catalog-image/abc123XYZ_-9"
    assert parse_catalog_image_file_id(url) == file_id


def test_parse_catalog_image_rejects_unknown_paths():
    assert parse_catalog_image_file_id("/static/images/catalog/foo.jpg") is None
    assert parse_catalog_image_file_id("/catalog-image/") is None


def test_pictures_enabled_follows_google_config(monkeypatch):
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.delenv("GOOGLE_DRIVE_FOLDER_ID", raising=False)
    monkeypatch.delenv("GOOGLE_DRIVE_PICTURES_FOLDER_ID", raising=False)
    monkeypatch.setenv("GOOGLE_DOCS_BACKUP", "false")
    assert pictures_enabled() is False

    monkeypatch.setenv("GOOGLE_DOCS_BACKUP", "true")
    monkeypatch.setenv("GOOGLE_DRIVE_FOLDER_ID", "folder123")
    get_settings.cache_clear()
    assert pictures_enabled() is True
    get_settings.cache_clear()