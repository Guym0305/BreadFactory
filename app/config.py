import os
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _normalize_postgres_url(url: str) -> str:
    """SQLAlchemy needs the psycopg driver; Neon CLI emits postgresql:// URLs."""
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    return url


class Settings(BaseSettings):
    # Local default: sqlite:///./data/bakery.db
    # Neon (`neon deploy` → .env.local): DATABASE_URL (pooled), DATABASE_URL_UNPOOLED (migrations)
    # e.g. postgresql+psycopg://USER:PASS@ep-....neon.tech/neondb?sslmode=require
    database_url: str = "sqlite:///./data/bakery.db"
    database_url_unpooled: str = ""
    public_base_url: str = "http://127.0.0.1:8000"
    slot_capacity: int = 20
    payment_hold_minutes: int = 30
    session_secret: str = "dev-bread-factory-session-change-me"
    # Empty = use Cloud Run K_REVISION (new deploy logs everyone out) or "local".
    session_epoch: str = ""
    admin_username: str = ""
    admin_password: str = ""
    grow_api_key: str = ""
    grow_page_code: str = ""
    grow_user_id: str = ""
    grow_api_url: str = "https://api.grow.co.il/v1/page/create"
    grow_webhook_secret: str = ""
    # Google Docs backup (optional).
    google_docs_backup: bool = False
    google_service_account_file: str = ""
    google_doc_owner_email: str = "Guym0305@gmail.com"
    # Personal Gmail: OAuth refresh token (see scripts/google_oauth_setup.py). No service-account quota.
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_refresh_token: str = ""
    # Optional folder ID (bare ID or Drive URL). With OAuth, use your own Drive folder (no SA sharing).
    google_drive_folder_id: str = ""
    # Product photos: folder ID/URL, or a "Pictures" subfolder under GOOGLE_DRIVE_FOLDER_ID.
    google_drive_pictures_folder_id: str = ""
    # Email the bakery when a customer places an order. Leave blank to skip.
    order_notify_email: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    order_mail_from_name: str = "Lehem Bahar"
    # When Google OAuth is set, try Gmail API before SMTP (needs gmail.send on the refresh token).
    order_mail_prefer_gmail_api: bool = True

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        extra="ignore",
    )

    @field_validator("database_url", "database_url_unpooled", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: object) -> object:
        if isinstance(value, str) and value.strip():
            return _normalize_postgres_url(value.strip())
        return value

    @property
    def migration_database_url(self) -> str:
        if self.database_url.startswith("sqlite:"):
            return self.database_url
        unpooled = self.database_url_unpooled.strip()
        if unpooled:
            return unpooled
        return self.database_url

    @property
    def grow_enabled(self) -> bool:
        return bool(self.grow_api_key.strip())

    @property
    def google_oauth_configured(self) -> bool:
        return bool(
            self.google_oauth_client_id.strip()
            and self.google_oauth_client_secret.strip()
            and self.google_oauth_refresh_token.strip()
        )

    @property
    def outbound_mail_enabled(self) -> bool:
        """SMTP or Gmail API configured enough to send mail."""
        if self.google_oauth_configured and self.order_mail_prefer_gmail_api:
            return True
        return bool(
            self.smtp_host.strip()
            and (self.smtp_from.strip() or self.smtp_username.strip())
            and self.smtp_password.strip()
        )

    @property
    def order_mail_enabled(self) -> bool:
        return bool(self.order_notify_email.strip() and self.outbound_mail_enabled)

    @property
    def google_docs_backup_enabled(self) -> bool:
        return (
            self.google_docs_backup
            or bool(self.google_service_account_file.strip())
            or self.google_oauth_configured
        )

    @property
    def effective_session_epoch(self) -> str:
        explicit = self.session_epoch.strip()
        if explicit:
            return explicit
        return (os.environ.get("K_REVISION") or "local").strip() or "local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
