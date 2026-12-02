"""Database configuration: Firebase Cloud Firestore (per signed-in user) + local SQLite fallback."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Generator

from fastapi import HTTPException, Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.firebase_store import (
    get_firebase_project_id,
    open_firestore_session,
    verify_bearer_token,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "stridedesk.db"

_init_lock = threading.Lock()
_initialized = False


def is_vercel_runtime() -> bool:
    """Return True when executing inside a Vercel build or serverless runtime."""
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def get_db_path() -> Path:
    """Resolve the active local SQLite database path from environment or runtime default."""
    env_path = os.environ.get("STRIDEDESK_DB_PATH")
    if env_path:
        return Path(env_path)
    if is_vercel_runtime():
        return Path("/tmp/stridedesk.db")
    return DEFAULT_DB_PATH


def get_database_backend(authenticated_firebase: bool = False) -> str:
    """Return active database backend ('firestore' or 'sqlite')."""
    if authenticated_firebase or is_vercel_runtime():
        return "firestore"
    return "sqlite"


def get_storage_mode(authenticated_firebase: bool = False) -> str:
    """Return 'firebase' when synced with Cloud Firestore, else 'local'."""
    if authenticated_firebase or is_vercel_runtime():
        return "firebase"
    return "local"


def make_engine(db_path: Path | None = None):
    """Create a SQLAlchemy SQLite engine configured for safe local concurrency."""
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(
        f"sqlite:///{target}",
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


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def init_db(target_engine=None) -> None:
    """Create all local SQLite database tables if they do not yet exist."""
    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def ensure_ready() -> None:
    """Lazily initialize local SQLite schema and default seed configuration once per process."""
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


def get_db(request: Request) -> Generator[Session, None, None]:
    """
    Yield a managed SQLAlchemy session per FastAPI request.

    - When an `Authorization: Bearer <firebase_id_token>` header is present,
      hydrates an isolated session directly from the user's Cloud Firestore workspace
      (`users/{uid}`) and flushes committed writes back to Firestore.
    - When unauthenticated on Vercel, enforces Firebase sign-in (HTTP 401).
    - Locally without auth, uses local SQLite (`data/stridedesk.db`).
    """
    auth_header = request.headers.get("authorization", "")
    fb_user = verify_bearer_token(auth_header)

    if fb_user is not None:
        db, mem_engine, flush_to_firestore = open_firestore_session(fb_user)
        try:
            yield db
            flush_to_firestore()
        finally:
            db.close()
            mem_engine.dispose()
        return

    if is_vercel_runtime():
        raise HTTPException(
            status_code=401,
            detail=f"Please sign in with Firebase ({get_firebase_project_id()}) to use StrideDesk.",
        )

    ensure_ready()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
