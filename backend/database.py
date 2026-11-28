"""SQLite database configuration with WAL mode and foreign key enforcement."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "stridedesk.db"


def get_db_path() -> Path:
    """Resolve the active SQLite database path from environment or default."""
    env_path = os.environ.get("STRIDEDESK_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def make_engine(db_path: Path | None = None):
    """Create a SQLAlchemy SQLite engine configured for safe concurrency."""
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{target}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.close()

    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def get_db() -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session per FastAPI request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(target_engine=None) -> None:
    """Create all database tables if they do not yet exist."""
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)
