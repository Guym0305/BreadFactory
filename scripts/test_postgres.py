"""Smoke-test Neon Postgres (reads DATABASE_URL from .env.local via app.config)."""

from sqlalchemy import create_engine, text

from app.config import get_settings
from app.migrate import run_migrations


def main() -> None:
    settings = get_settings()
    if not settings.database_url.startswith("postgresql"):
        raise SystemExit("DATABASE_URL is not Postgres — run `neon deploy` first.")

    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 20},
    )
    with engine.connect() as conn:
        assert conn.execute(text("select 1")).scalar() == 1
    run_migrations()
    print("postgres: migrations + select 1 ok")


if __name__ == "__main__":
    main()