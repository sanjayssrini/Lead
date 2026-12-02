"""Database configuration supporting SQLite (local/tmp fallback) and PostgreSQL via DATABASE_URL."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "stridedesk.db"

_init_lock = threading.Lock()
_initialized = False


def is_vercel_runtime() -> bool:
    """Return True when executing inside a Vercel build or serverless runtime."""
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def has_external_database() -> bool:
    """Return True when DATABASE_URL or POSTGRES_URL points to an external DB."""
    return bool((os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or "").strip())


def get_database_backend() -> str:
    """Return active SQLAlchemy backend type ('postgres' or 'sqlite')."""
    url = get_database_url()
    return "postgres" if url.startswith("postgresql") else "sqlite"


def get_storage_mode() -> str:
    """Return 'ephemeral' when running on Vercel /tmp without an external database."""
    if is_vercel_runtime() and not has_external_database():
        return "ephemeral"
    return "persistent"


def normalize_database_url(raw_url: str) -> str:
    """Normalize Postgres connection URLs to SQLAlchemy psycopg3 driver syntax."""
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def get_db_path() -> Path:
    """Resolve the active SQLite database path from environment or runtime default."""
    env_path = os.environ.get("STRIDEDESK_DB_PATH")
    if env_path:
        return Path(env_path)
    if is_vercel_runtime():
        # Vercel deployments mount source code read-only; /tmp is the writable volume.
        return Path("/tmp/stridedesk.db")
    return DEFAULT_DB_PATH


def get_database_url(db_path: Path | None = None) -> str:
    """Resolve the SQLAlchemy connection URL, preserving explicit SQLite path overrides."""
    if db_path is not None:
        return f"sqlite:///{db_path}"
    env_url = (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or "").strip()
    if env_url:
        return normalize_database_url(env_url)
    return f"sqlite:///{get_db_path()}"


def make_engine(db_path: Path | None = None, database_url: str | None = None):
    """Create a configured SQLAlchemy engine for SQLite or PostgreSQL."""
    url = normalize_database_url(database_url) if database_url else get_database_url(db_path)

    if url.startswith("sqlite:"):
        if url.startswith("sqlite:///"):
            file_part = url[len("sqlite:///") :]
            if file_part and file_part != ":memory:":
                Path(file_part).parent.mkdir(parents=True, exist_ok=True)
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30},
            future=True,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

        return eng

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        future=True,
    )


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def init_db(target_engine=None) -> None:
    """Create all database tables if they do not yet exist."""
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def ensure_ready() -> None:
    """Lazily initialize tables and default seed configuration once per process."""
    global _initialized
    if _initialized:
        return
    with _init_lock:
        if _initialized:
            return
        init_db(engine)
        from backend.seed import ensure_defaults

        with SessionLocal() as db:
            ensure_defaults(db)
        _initialized = True


def get_db() -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session per FastAPI request."""
    ensure_ready()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
