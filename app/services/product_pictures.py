"""Product photos stored in a Google Drive folder (Pictures)."""

from __future__ import annotations

import io
import re
import threading
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.bakery import Product
from app.services.google_drive import (
    drive_client,
    drive_folder_id,
    drive_folder_url,
    normalize_drive_folder_id,
)

PICTURES_FOLDER_NAME = "Pictures"
_CATALOG_PREFIX = "/catalog-image/"
_STATIC_CATALOG_PREFIX = "/static/images/catalog/"
_DRIVE_FILE_ID = re.compile(r"^[a-zA-Z0-9_-]{10,64}$")
_DRIVE_SHARE_ID = re.compile(r"(?:/file/d/|/d/|[?&]id=)([a-zA-Z0-9_-]{10,64})")
_IMAGE_MIME_PREFIX = "image/"
_MAX_UPLOAD_BYTES = 12 * 1024 * 1024
_DRIVE_LIST_KW = {"supportsAllDrives": True, "includeItemsFromAllDrives": True}
_DRIVE_CREATE_KW = {"supportsAllDrives": True}
_DRIVE_GET_KW = {"supportsAllDrives": True}
_picture_cache: dict[str, tuple[bytes, str]] = {}
_picture_cache_lock = threading.Lock()


class ProductPicturesError(RuntimeError):
    pass


@dataclass(frozen=True)
class DrivePicture:
    id: str
    name: str
    url: str


def pictures_enabled() -> bool:
    if not get_settings().google_docs_backup_enabled:
        return False
    explicit = normalize_drive_folder_id(get_settings().google_drive_pictures_folder_id)
    if explicit:
        return True
    return bool(drive_folder_id())


def catalog_image_url(file_id: str) -> str:
    return f"{_CATALOG_PREFIX}{file_id}"


def parse_catalog_image_file_id(image_url: str | None) -> str | None:
    text = (image_url or "").strip()
    if not text.startswith(_CATALOG_PREFIX):
        return None
    file_id = text.removeprefix(_CATALOG_PREFIX).split("?", 1)[0].strip()
    if not _DRIVE_FILE_ID.fullmatch(file_id):
        return None
    return file_id


def parse_drive_share_file_id(image_url: str | None) -> str | None:
    text = (image_url or "").strip()
    if "drive.google.com" not in text and "docs.google.com" not in text:
        return None
    match = _DRIVE_SHARE_ID.search(text)
    if not match:
        return None
    file_id = match.group(1)
    if not _DRIVE_FILE_ID.fullmatch(file_id):
        return None
    return file_id


def static_catalog_filename(image_url: str | None) -> str | None:
    text = (image_url or "").strip()
    if not text.startswith(_STATIC_CATALOG_PREFIX):
        return None
    name = text.removeprefix(_STATIC_CATALOG_PREFIX).split("?", 1)[0].strip()
    if not name or "/" in name or "\\" in name:
        return None
    return name


def normalize_product_image_url(image_url: str | None) -> str | None:
    text = (image_url or "").strip()
    if not text:
        return None
    file_id = parse_catalog_image_file_id(text) or parse_drive_share_file_id(text)
    if file_id:
        return catalog_image_url(file_id)
    return text


def picture_urls_by_name(files: list[DrivePicture]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for picture in files:
        key = picture.name.casefold()
        mapping.setdefault(key, picture.url)
    return mapping


def sync_product_pictures_from_drive(db: Session) -> int:
    """Point leftover git catalog paths at matching Google Drive files."""
    if not pictures_enabled():
        return 0
    by_name = picture_urls_by_name(list_pictures())
    changed = 0
    for product in db.query(Product).all():
        filename = static_catalog_filename(product.image_url)
        if not filename:
            continue
        drive_url = by_name.get(filename.casefold())
        if drive_url and product.image_url != drive_url:
            product.image_url = drive_url
            changed += 1
    if changed:
        db.commit()
    return changed


def pictures_folder_url() -> str | None:
    if not pictures_enabled():
        return None
    try:
        drive = drive_client()
        folder_id = _pictures_folder_id(drive)
    except Exception:
        return None
    return drive_folder_url(folder_id)


def list_pictures() -> list[DrivePicture]:
    drive = drive_client()
    folder_id = _pictures_folder_id(drive)
    files: list[DrivePicture] = []
    page_token: str | None = None
    query = (
        f"'{folder_id}' in parents and mimeType contains '{_IMAGE_MIME_PREFIX}' "
        "and trashed = false"
    )
    while True:
        response = _drive_execute(
            drive.files().list(
                q=query,
                spaces="drive",
                fields="nextPageToken, files(id, name)",
                orderBy="name",
                pageSize=100,
                pageToken=page_token,
                **_DRIVE_LIST_KW,
            )
        )
        for row in response.get("files", []):
            file_id = str(row["id"])
            files.append(
                DrivePicture(
                    id=file_id,
                    name=str(row.get("name") or file_id),
                    url=catalog_image_url(file_id),
                )
            )
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return files


def upload_picture(filename: str, data: bytes, mime_type: str) -> DrivePicture:
    if not mime_type.startswith(_IMAGE_MIME_PREFIX):
        raise ProductPicturesError("Only image files can be uploaded.")
    if len(data) > _MAX_UPLOAD_BYTES:
        raise ProductPicturesError("Image is too large (max 12 MB).")
    name = _safe_filename(filename)
    if not name:
        raise ProductPicturesError("Choose a file with a valid name.")

    from googleapiclient.http import MediaIoBaseUpload

    drive = drive_client()
    folder_id = _pictures_folder_id(drive)
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime_type, resumable=False)
    created = _drive_execute(
        drive.files().create(
            body={"name": name, "parents": [folder_id]},
            media_body=media,
            fields="id, name",
            **_DRIVE_CREATE_KW,
        )
    )
    file_id = str(created["id"])
    picture = DrivePicture(id=file_id, name=str(created.get("name") or name), url=catalog_image_url(file_id))
    _cache_picture(file_id, data, mime_type)
    return picture


def fetch_picture(file_id: str) -> tuple[bytes, str]:
    if not _DRIVE_FILE_ID.fullmatch(file_id):
        raise ProductPicturesError("Invalid image id.")
    cached = _cached_picture(file_id)
    if cached is not None:
        return cached
    drive = drive_client()
    _assert_in_pictures_folder(drive, file_id)
    meta = _drive_execute(
        drive.files().get(fileId=file_id, fields="mimeType", **_DRIVE_GET_KW)
    )
    mime_type = str(meta.get("mimeType") or "application/octet-stream")
    if not mime_type.startswith(_IMAGE_MIME_PREFIX):
        raise ProductPicturesError("Not an image file.")

    from googleapiclient.http import MediaIoBaseDownload

    request = drive.files().get_media(fileId=file_id, **_DRIVE_GET_KW)
    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)
    done = False
    try:
        while not done:
            _, done = downloader.next_chunk()
    except Exception as exc:
        from googleapiclient.errors import HttpError

        if isinstance(exc, HttpError):
            raise _drive_error(exc) from exc
        raise
    data = buffer.getvalue()
    _cache_picture(file_id, data, mime_type)
    return data, mime_type


def _cached_picture(file_id: str) -> tuple[bytes, str] | None:
    with _picture_cache_lock:
        return _picture_cache.get(file_id)


def _cache_picture(file_id: str, data: bytes, mime_type: str) -> None:
    with _picture_cache_lock:
        _picture_cache[file_id] = (data, mime_type)


def _pictures_folder_id(drive) -> str:
    settings = get_settings()
    explicit = normalize_drive_folder_id(settings.google_drive_pictures_folder_id)
    if explicit:
        return explicit
    parent = drive_folder_id()
    if not parent:
        raise ProductPicturesError(
            "Set GOOGLE_DRIVE_FOLDER_ID or GOOGLE_DRIVE_PICTURES_FOLDER_ID for product photos."
        )
    return _find_or_create_subfolder(drive, parent, PICTURES_FOLDER_NAME)


def _find_or_create_subfolder(drive, parent_id: str, name: str) -> str:
    safe_name = name.replace("'", "\\'")
    query = (
        f"'{parent_id}' in parents and name = '{safe_name}' "
        "and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    response = _drive_execute(
        drive.files().list(q=query, fields="files(id)", pageSize=1, **_DRIVE_LIST_KW)
    )
    rows = response.get("files", [])
    if rows:
        return str(rows[0]["id"])
    created = _drive_execute(
        drive.files().create(
            body={
                "name": name,
                "mimeType": "application/vnd.google-apps.folder",
                "parents": [parent_id],
            },
            fields="id",
            **_DRIVE_CREATE_KW,
        )
    )
    return str(created["id"])


def _assert_in_pictures_folder(drive, file_id: str) -> None:
    folder_id = _pictures_folder_id(drive)
    meta = _drive_execute(
        drive.files().get(fileId=file_id, fields="parents, trashed", **_DRIVE_GET_KW)
    )
    if meta.get("trashed"):
        raise ProductPicturesError("Image not found.")
    parents = meta.get("parents") or []
    if folder_id not in parents:
        raise ProductPicturesError("Image is not in the Pictures folder.")


def _drive_execute(request):
    from googleapiclient.errors import HttpError

    try:
        return request.execute()
    except HttpError as exc:
        raise _drive_error(exc) from exc


def _drive_error(exc) -> ProductPicturesError:
    import json

    from googleapiclient.errors import HttpError

    if not isinstance(exc, HttpError):
        return ProductPicturesError("Google Drive request failed.")
    reasons: set[str] = set()
    try:
        body = json.loads(exc.content.decode())
        for item in body.get("error", {}).get("errors", []):
            reasons.add(str(item.get("reason", "")))
    except (AttributeError, json.JSONDecodeError, TypeError, ValueError):
        pass
    text = str(exc)
    if "insufficientParentPermissions" in reasons or "insufficientParentPermissions" in text:
        return ProductPicturesError(
            "אין הרשאת עריכה לתיקיית Drive של המוצרים. שתפו את התיקייה "
            "(או תיקיית Pictures) עם חשבון Google של השרת כעורך, או הגדירו "
            "GOOGLE_DRIVE_PICTURES_FOLDER_ID לתיקייה שהחשבון הזה בעלים שלה."
        )
    return ProductPicturesError("Google Drive request failed.")


def _safe_filename(name: str) -> str:
    base = (name or "").strip().rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
    if not base:
        return ""
    cleaned = re.sub(r"[^\w.\- ]+", "_", base, flags=re.UNICODE).strip()
    return cleaned[:200] if cleaned else ""