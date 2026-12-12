"""Shared Google Drive / Docs credentials and helpers."""

from __future__ import annotations

import re

from app.config import get_settings

# Scopes granted by older refresh tokens (Drive/Docs backup only).
DRIVE_DOC_SCOPES = (
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
)
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"


def oauth_scopes(*, gmail_send: bool = False) -> tuple[str, ...]:
    if gmail_send:
        return (*DRIVE_DOC_SCOPES, GMAIL_SEND_SCOPE)
    return DRIVE_DOC_SCOPES


def normalize_drive_folder_id(raw: str) -> str:
    """Accept a bare folder ID or a full drive.google.com/.../folders/ID URL."""
    text = (raw or "").strip().rstrip(".,;")
    if not text:
        return ""
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)", text)
    if match:
        return match.group(1)
    return text.split("?")[0].strip()


def drive_folder_id() -> str:
    return normalize_drive_folder_id(get_settings().google_drive_folder_id)


def google_credentials(*, gmail_send: bool = False):
    """OAuth refresh must not ask for scopes the refresh token was not granted."""
    from google.auth import default as google_auth_default
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    scopes = oauth_scopes(gmail_send=gmail_send)
    user = _user_oauth_credentials(scopes)
    if user is not None:
        return user

    settings = get_settings()
    path = settings.google_service_account_file.strip()
    if path:
        return service_account.Credentials.from_service_account_file(path, scopes=DRIVE_DOC_SCOPES)
    creds, _project = google_auth_default(scopes=list(DRIVE_DOC_SCOPES))
    if not creds.valid:
        creds.refresh(Request())
    return creds


def drive_client():
    from googleapiclient.discovery import build

    return build("drive", "v3", credentials=google_credentials(), cache_discovery=False)


def drive_folder_url(folder_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{folder_id}"


def _user_oauth_credentials(scopes: tuple[str, ...]):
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
        scopes=list(scopes),
    )
    if not creds.valid:
        creds.refresh(Request())
    return creds