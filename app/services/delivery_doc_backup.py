"""Rebuild a Hebrew Google Doc delivery backup for one delivery Friday.

One Google Document per delivery date. Updates run after checkout (log-only on failure).
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from threading import Lock
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.i18n import set_lang
from app.models.bakery import DeliveryGoogleDoc
from app.services.admin import delivery_orders, delivery_sheet, packing_totals
from app.services.slots import BAKERY_TZ, bakery_now
from app.services.variants import line_title
from app.templating import delivery_label, money, payment_label

logger = logging.getLogger(__name__)

DOC_LANG = "he"
TABLE_COLUMNS = 10
_SCOPES = (
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
)
_HEADER = ("שם", "כתובת", "טלפון", "מוצרים", "כמות", "אמצעי תשלום", "הערות", "מס׳ הזמנה", "אימייל", 'סה״כ ₪')
_MERGE_COLS = (0, 1, 2, 5, 6, 7, 8, 9)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="delivery-doc")
_date_locks: dict[date, Lock] = {}
_meta_lock = Lock()


def schedule_delivery_doc_sync(delivery_day: date | datetime) -> None:
    """Queue a background rebuild for one delivery date (no-op if Google is not configured)."""
    if not get_settings().google_docs_backup_enabled:
        return
    day = delivery_day.date() if isinstance(delivery_day, datetime) else delivery_day
    _executor.submit(_sync_with_lock, day)


def _lock_for(day: date) -> Lock:
    with _meta_lock:
        if day not in _date_locks:
            _date_locks[day] = Lock()
        return _date_locks[day]


def _sync_with_lock(day: date) -> None:
    with _lock_for(day):
        try:
            _sync_delivery_doc(day)
        except Exception as exc:
            hint = ""
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status == 403:
                hint = (
                    " Enable Google Docs API and Google Drive API on the project; "
                    "check service account roles. If the error mentions insufficient "
                    "scopes, redeploy with the latest delivery_doc_backup credentials fix."
                )
            logger.exception(
                "Google Doc delivery backup failed for %s.%s",
                day.isoformat(),
                hint,
            )


def doc_title(delivery_day: date) -> str:
    return f"לחם בהר — רשימת משלוחים — {delivery_day.isoformat()}"


def google_doc_edit_url(doc_id: str) -> str:
    return f"https://docs.google.com/document/d/{doc_id}/edit"


def google_doc_print_url(doc_id: str) -> str:
    """Opens a PDF export suitable for printing in the browser."""
    return f"https://docs.google.com/document/d/{doc_id}/export?format=pdf"


def delivery_doc_id(db: Session, delivery_day: date) -> str | None:
    row = db.get(DeliveryGoogleDoc, delivery_day)
    return row.google_doc_id if row is not None else None


def sync_delivery_doc_blocking(delivery_day: date) -> str:
    """Rebuild one delivery doc now; returns the Google document id."""
    day = delivery_day.date() if isinstance(delivery_day, datetime) else delivery_day
    _sync_with_lock(day)
    db = SessionLocal()
    try:
        doc_id = delivery_doc_id(db, day)
        if doc_id is None:
            raise RuntimeError(f"No Google Doc registered for {day.isoformat()}")
        return doc_id
    finally:
        db.close()


def build_table_rows(sheet: list[dict[str, Any]]) -> tuple[list[list[str]], list[tuple[int, int, int, int]]]:
    """Table body rows and merge instructions (table row index, column, row_span, col_span)."""
    rows: list[list[str]] = [list(_HEADER)]
    merges: list[tuple[int, int, int, int]] = []
    for group in sheet:
        city_row = len(rows)
        rows.append([group["city"], "", "", "", "", "", "", "", "", ""])
        merges.append((city_row, 0, 1, TABLE_COLUMNS))
        for entry in group["rows"]:
            order = entry["order"]
            customer = order.customer
            email = (customer.email if customer is not None else "") or "—"
            payment = payment_label(order.payment_method, order.payment_other) or "—"
            notes = (order.notes or "").strip() or "—"
            order_no = order.order_number or "—"
            total = money(order.total_amount)
            lines = list(entry["lines"] or [])
            if not lines:
                rows.append(
                    [
                        entry["name"],
                        entry["address"],
                        entry["phone"],
                        "—",
                        "—",
                        payment,
                        notes,
                        order_no,
                        email,
                        total,
                    ]
                )
                continue
            start = len(rows)
            for index, item in enumerate(lines):
                product = item.product
                title = line_title(product, item.variant, DOC_LANG)
                if product is not None and product.is_frozen:
                    title = f"{title} (קפוא)"
                rows.append(
                    [
                        entry["name"] if index == 0 else "",
                        entry["address"] if index == 0 else "",
                        entry["phone"] if index == 0 else "",
                        title,
                        str(item.quantity),
                        payment if index == 0 else "",
                        notes if index == 0 else "",
                        order_no if index == 0 else "",
                        email if index == 0 else "",
                        total if index == 0 else "",
                    ]
                )
            span = len(lines)
            if span > 1:
                for col in _MERGE_COLS:
                    merges.append((start, col, span, 1))
    return rows, merges


def build_preamble(delivery_day: date, sheet: list[dict[str, Any]], totals: list[dict[str, Any]]) -> str:
    order_count = sum(len(group["rows"]) for group in sheet)
    synced = bakery_now().strftime("%d/%m/%Y %H:%M")
    lines = [
        "רשימת משלוחים",
        f"{delivery_label(delivery_day, DOC_LANG)} · {order_count} הזמנות",
        f"עודכן אוטומטית מ-Neon: {synced} ({BAKERY_TZ.key})",
        "",
    ]
    if totals:
        lines.append("סיכום לאריזה")
        for row in totals:
            name = row["name"]
            if row.get("frozen"):
                name = f"{name} (קפוא)"
            lines.append(f"  • {name} — {row['quantity']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def uses_user_oauth() -> bool:
    return get_settings().google_oauth_configured


def backup_service_account_email() -> str | None:
    """Cloud Run / JSON key service account email (for Drive folder sharing)."""
    settings = get_settings()
    if not settings.google_docs_backup_enabled or settings.google_oauth_configured:
        return None
    try:
        creds = _google_credentials()
    except Exception:
        return None
    return getattr(creds, "service_account_email", None)


def normalize_drive_folder_id(raw: str) -> str:
    """Accept a bare folder ID or a full drive.google.com/.../folders/ID URL."""
    text = (raw or "").strip().rstrip(".,;")
    if not text:
        return ""
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)", text)
    if match:
        return match.group(1)
    return text.split("?")[0].strip()


def _drive_folder_id() -> str:
    return normalize_drive_folder_id(get_settings().google_drive_folder_id)


def _create_new_document(drive, docs, title: str) -> str:
    """Create a Google Doc. Personal Gmail uses OAuth; service accounts need Workspace shared drives."""
    settings = get_settings()
    folder_id = _drive_folder_id()

    if settings.google_oauth_configured:
        if folder_id:
            created = (
                drive.files()
                .create(
                    body={
                        "name": title,
                        "mimeType": "application/vnd.google-apps.document",
                        "parents": [folder_id],
                    },
                    fields="id",
                )
                .execute()
            )
            return str(created["id"])
        created = docs.documents().create(body={"title": title}).execute()
        return str(created["documentId"])

    if not folder_id:
        raise ValueError(
            "Service accounts cannot store files in personal Google Drive (storageQuotaExceeded). "
            "For Guym0305@gmail.com, set GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, and "
            "GOOGLE_OAUTH_REFRESH_TOKEN on Cloud Run (run scripts/google_oauth_setup.py once locally). "
            "Or use Google Workspace with a shared drive folder."
        )
    created = (
        drive.files()
        .create(
            body={
                "name": title,
                "mimeType": "application/vnd.google-apps.document",
                "parents": [folder_id],
            },
            fields="id",
            supportsAllDrives=True,
        )
        .execute()
    )
    return str(created["id"])


def _user_oauth_credentials():
    settings = get_settings()
    if not settings.google_oauth_configured:
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials(
        token=None,
        refresh_token=settings.google_oauth_refresh_token.strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_oauth_client_id.strip(),
        client_secret=settings.google_oauth_client_secret.strip(),
        scopes=list(_SCOPES),
    )
    if not creds.valid:
        creds.refresh(Request())
    return creds


def _google_credentials():
    from google.auth import default as google_auth_default
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    user = _user_oauth_credentials()
    if user is not None:
        return user

    settings = get_settings()
    path = settings.google_service_account_file.strip()
    if path:
        return service_account.Credentials.from_service_account_file(path, scopes=_SCOPES)
    creds, _project = google_auth_default(scopes=list(_SCOPES))
    if not creds.valid:
        creds.refresh(Request())
    return creds


def _get_or_create_doc_id(db: Session, delivery_day: date, *, docs, drive) -> str:
    row = db.get(DeliveryGoogleDoc, delivery_day)
    if row is not None:
        return row.google_doc_id
    title = doc_title(delivery_day)
    doc_id = _create_new_document(drive, docs, title)
    owner = get_settings().google_doc_owner_email.strip()
    if owner and not get_settings().google_oauth_configured:
        try:
            drive.permissions().create(
                fileId=doc_id,
                body={"type": "user", "role": "writer", "emailAddress": owner},
                sendNotificationEmail=False,
            ).execute()
            drive.permissions().create(
                fileId=doc_id,
                body={"type": "user", "role": "owner", "emailAddress": owner},
                transferOwnership=True,
                sendNotificationEmail=False,
            ).execute()
        except Exception:
            logger.warning("Could not transfer Google Doc ownership to %s", owner, exc_info=True)
    db.add(DeliveryGoogleDoc(delivery_date=delivery_day, google_doc_id=doc_id))
    db.commit()
    return doc_id


def _document_end_index(doc: dict) -> int:
    content = doc.get("body", {}).get("content", [])
    if not content:
        return 1
    return int(content[-1]["endIndex"]) - 1


def _table_element(doc: dict) -> dict | None:
    for element in doc.get("body", {}).get("content", []):
        if "table" in element:
            return element
    return None


def _cell_text_requests(table_element: dict, table_rows: list[list[str]]) -> list[dict]:
    requests: list[dict] = []
    table = table_element["table"]
    for row_index, row in enumerate(table.get("tableRows", [])):
        if row_index >= len(table_rows):
            break
        for col_index, cell in enumerate(row.get("tableCells", [])):
            if col_index >= len(table_rows[row_index]):
                continue
            text = table_rows[row_index][col_index]
            if not text:
                continue
            start = cell["content"][0]["startIndex"]
            requests.append({"insertText": {"location": {"index": start}, "text": str(text)}})
    requests.sort(key=lambda item: item["insertText"]["location"]["index"], reverse=True)
    return requests


def _merge_requests(table_start: int, merges: list[tuple[int, int, int, int]]) -> list[dict]:
    requests: list[dict] = []
    for row_index, col_index, row_span, col_span in merges:
        requests.append(
            {
                "mergeTableCells": {
                    "tableRange": {
                        "tableCellLocation": {
                            "tableStartLocation": {"index": table_start},
                            "rowIndex": row_index,
                            "columnIndex": col_index,
                        },
                        "rowSpan": row_span,
                        "columnSpan": col_span,
                    }
                }
            }
        )
    return requests


def _rewrite_doc(docs, doc_id: str, preamble: str, table_rows: list[list[str]], merges: list[tuple[int, int, int, int]]) -> None:
    doc = docs.documents().get(documentId=doc_id).execute()
    end = _document_end_index(doc)
    requests: list[dict] = []
    if end > 1:
        requests.append({"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end}}})
    requests.append({"insertText": {"location": {"index": 1}, "text": preamble}})
    docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()

    row_count = len(table_rows)
    col_count = TABLE_COLUMNS
    after_preamble = docs.documents().get(documentId=doc_id).execute()
    insert_at = _document_end_index(after_preamble)
    docs.documents().batchUpdate(
        documentId=doc_id,
        body={
            "requests": [
                {
                    "insertTable": {
                        "rows": row_count,
                        "columns": col_count,
                        "location": {"index": max(insert_at, 1)},
                    }
                }
            ]
        },
    ).execute()

    filled = docs.documents().get(documentId=doc_id).execute()
    table_element = _table_element(filled)
    if table_element is None:
        raise RuntimeError("Google Doc table was not created")
    table_start = int(table_element["startIndex"])
    text_requests = _cell_text_requests(table_element, table_rows)
    if text_requests:
        docs.documents().batchUpdate(documentId=doc_id, body={"requests": text_requests}).execute()
    merge_batch = _merge_requests(table_start, merges)
    if merge_batch:
        docs.documents().batchUpdate(documentId=doc_id, body={"requests": merge_batch}).execute()


def _sync_delivery_doc(delivery_day: date) -> None:
    from googleapiclient.discovery import build

    set_lang(DOC_LANG)
    creds = _google_credentials()
    docs = build("docs", "v1", credentials=creds, cache_discovery=False)
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)

    db = SessionLocal()
    try:
        orders = delivery_orders(db, delivery_day)
        sheet = delivery_sheet(orders, lang=DOC_LANG)
        totals = packing_totals(orders, lang=DOC_LANG)
        preamble = build_preamble(delivery_day, sheet, totals)
        table_rows, merges = build_table_rows(sheet)
        doc_id = _get_or_create_doc_id(db, delivery_day, docs=docs, drive=drive)
    finally:
        db.close()

    _rewrite_doc(docs, doc_id, preamble, table_rows, merges)
    logger.info("Google Doc delivery backup updated for %s (%s)", delivery_day.isoformat(), doc_id)