"""MongoDB Atlas persistence bridge per Firebase-authenticated user."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.firebase_store import (
    COLLECTIONS,
    FirebaseUser,
    _hydrate_session_from_collections,
    _snapshot_database,
)

BASE_DIR = Path(__file__).resolve().parent.parent

_CLIENT_LOCK = threading.Lock()
_CLIENT_CACHE: dict[str, Any] = {"uri": "", "client": None}


def _read_env_file_value(key: str) -> str:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return ""
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    except Exception:
        return ""
    return ""


def get_mongo_uri() -> str:
    """Resolve MongoDB connection URI from environment or .env file."""
    return (
        os.environ.get("MONGODB_URI")
        or os.environ.get("MONGO_URI")
        or _read_env_file_value("MONGODB_URI")
        or _read_env_file_value("MONGO_URI")
        or ""
    ).strip()


def get_mongo_db_name() -> str:
    """Resolve MongoDB database name (defaults to 'stridedesk')."""
    return (
        os.environ.get("MONGODB_DB_NAME")
        or _read_env_file_value("MONGODB_DB_NAME")
        or "stridedesk"
    ).strip() or "stridedesk"


def is_mongo_configured() -> bool:
    """Return True when a MongoDB URI is configured."""
    return bool(get_mongo_uri())


def get_mongo_database():
    """Return a cached pymongo Database handle."""
    uri = get_mongo_uri()
    if not uri:
        raise HTTPException(
            status_code=503,
            detail="MONGODB_URI is not configured. Add your MongoDB Atlas connection string to .env or environment variables.",
        )
    try:
        from pymongo import MongoClient
    except ImportError as exc:
        raise HTTPException(
            status_code=500,
            detail="pymongo is not installed. Run `pip install pymongo[srv]`.",
        ) from exc

    with _CLIENT_LOCK:
        if _CLIENT_CACHE["client"] is not None and _CLIENT_CACHE["uri"] == uri:
            client = _CLIENT_CACHE["client"]
        else:
            client_kwargs: dict[str, Any] = {
                "serverSelectionTimeoutMS": 6000,
                "connectTimeoutMS": 6000,
                "socketTimeoutMS": 12000,
            }
            if uri.startswith("mongodb+srv://") or "tls=true" in uri.lower():
                client_kwargs["tls"] = True
                try:
                    import certifi

                    client_kwargs["tlsCAFile"] = certifi.where()
                except ImportError:
                    pass
            try:
                client = MongoClient(uri, **client_kwargs)
            except Exception:
                # Some local/ISP DNS servers time out on mongodb+srv:// SRV lookups; fall back to public DNS
                try:
                    import dns.resolver

                    res = dns.resolver.Resolver(configure=False)
                    res.nameservers = ["8.8.8.8", "1.1.1.1"]
                    dns.resolver.default_resolver = res
                except Exception:
                    pass
                client = MongoClient(uri, **client_kwargs)
            _CLIENT_CACHE["uri"] = uri
            _CLIENT_CACHE["client"] = client
    return client[get_mongo_db_name()]


def _fetch_all_user_collections_mongo(uid: str) -> dict[str, list[dict[str, Any]]]:
    db_handle = get_mongo_database()
    out: dict[str, list[dict[str, Any]]] = {col: [] for col in COLLECTIONS}
    try:
        for col in COLLECTIONS:
            rows = []
            for doc in db_handle[col].find({"_uid": uid}, {"_id": 0, "_uid": 0, "_doc_id": 0}):
                rows.append(dict(doc))
            out[col] = rows
    except HTTPException:
        raise
    except Exception as exc:
        msg = str(exc)
        if "TLSV1_ALERT_INTERNAL_ERROR" in msg:
            msg = f"{msg} — Tip: In MongoDB Atlas → Network Access, add IP 0.0.0.0/0 (Allow Access from Anywhere) for Vercel."
        raise HTTPException(status_code=502, detail=f"MongoDB read failed: {msg}") from exc
    return out


def _commit_mongo_diff(
    uid: str,
    before_docs: dict[str, dict[str, Any]],
    after_docs: dict[str, dict[str, Any]],
) -> None:
    from pymongo import DeleteOne, ReplaceOne

    db_handle = get_mongo_database()
    ops_by_col: dict[str, list[Any]] = {}

    for full_key, data in after_docs.items():
        if before_docs.get(full_key) == data:
            continue
        # full_key format: "users/{uid}/{col}/{doc_id}"
        parts = full_key.split("/")
        if len(parts) < 4:
            continue
        col = parts[-2]
        doc_id = parts[-1]
        payload = {**data, "_uid": uid, "_doc_id": doc_id}
        ops_by_col.setdefault(col, []).append(
            ReplaceOne({"_uid": uid, "_doc_id": doc_id}, payload, upsert=True)
        )

    for full_key in before_docs:
        if full_key in after_docs:
            continue
        parts = full_key.split("/")
        if len(parts) < 4:
            continue
        col = parts[-2]
        doc_id = parts[-1]
        ops_by_col.setdefault(col, []).append(
            DeleteOne({"_uid": uid, "_doc_id": doc_id})
        )

    if not ops_by_col:
        return

    try:
        for col, ops in ops_by_col.items():
            if ops:
                db_handle[col].bulk_write(ops, ordered=False)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MongoDB write failed: {exc}") from exc


def open_mongo_session(user: FirebaseUser):
    """
    Create an isolated in-memory SQLAlchemy Session hydrated from the user's
    MongoDB collections (`_uid == user.uid`) and return `(session, mem_engine, flush_fn)`.
    """
    from backend.database import Base
    from backend.seed import ensure_defaults

    base_prefix = f"users/{user.uid}"

    mem_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(mem_engine, "connect")
    def _enable_fk(dbapi_connection, _record):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    from backend import models  # noqa: F401

    Base.metadata.create_all(bind=mem_engine)
    SessionFactory = sessionmaker(bind=mem_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db = SessionFactory()

    collections = _fetch_all_user_collections_mongo(user.uid)
    _hydrate_session_from_collections(db, collections)
    before_docs = _snapshot_database(db, base_prefix)

    db.info["mongo_dirty"] = False

    @event.listens_for(db, "after_flush")
    def _mark_dirty(sess, _flush_context):
        if sess.new or sess.dirty or sess.deleted:
            sess.info["mongo_dirty"] = True

    if not any(s.get("key") == "app_config" for s in collections.get("app_settings", [])):
        ensure_defaults(db)

    def flush_to_mongo() -> None:
        if not db.info.get("mongo_dirty"):
            return
        after_docs = _snapshot_database(db, base_prefix)
        _commit_mongo_diff(user.uid, before_docs, after_docs)
        db.info["mongo_dirty"] = False

    return db, mem_engine, flush_to_mongo
