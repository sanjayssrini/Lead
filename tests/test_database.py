"""Tests for database configuration, Firebase token verification, and Cloud Firestore sync."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from backend.database import (
    DEFAULT_DB_PATH,
    get_database_backend,
    get_db_path,
    get_storage_mode,
    is_vercel_runtime,
)
from backend.firebase_store import (
    FirebaseUser,
    _from_fs_value,
    _to_fs_value,
    get_firebase_project_id,
    open_firestore_session,
    verify_bearer_token,
)


def test_get_db_path_and_storage_mode(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("STRIDEDESK_DB_PATH", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    assert not is_vercel_runtime()
    assert get_db_path() == DEFAULT_DB_PATH
    assert get_storage_mode(authenticated_firebase=False) == "local"
    assert get_database_backend(authenticated_firebase=False) == "sqlite"

    monkeypatch.setenv("VERCEL", "1")
    assert is_vercel_runtime()
    assert get_db_path() == Path("/tmp/stridedesk.db")
    assert get_storage_mode(authenticated_firebase=True) == "mongodb"
    assert get_database_backend(authenticated_firebase=True) == "mongodb"

    custom = tmp_path / "custom.db"
    monkeypatch.setenv("STRIDEDESK_DB_PATH", str(custom))
    assert get_db_path() == custom


def test_firestore_value_roundtrip():
    now = datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc)
    samples = [None, True, False, 42, 1899.5, "whey protein", now]
    encoded = [_to_fs_value(s) for s in samples]
    decoded = [_from_fs_value(e) for e in encoded]
    assert decoded[:6] == samples[:6]
    assert decoded[6].startswith("2026-12-02T10:30:00")


def test_verify_bearer_token_validation(monkeypatch):
    assert verify_bearer_token("") is None

    with pytest.raises(HTTPException) as exc1:
        verify_bearer_token("Basic abc")
    assert exc1.value.status_code == 401

    monkeypatch.setenv("FIREBASE_PROJECT_ID", "stridedesk-leads-2026")
    assert get_firebase_project_id() == "stridedesk-leads-2026"

    with patch(
        "backend.firebase_store.google.oauth2.id_token.verify_firebase_token",
        return_value={"sub": "uid_maya_01", "email": "maya@example.com", "name": "Maya"},
    ):
        user = verify_bearer_token("Bearer fake_jwt_token")
        assert user is not None
        assert user.uid == "uid_maya_01"
        assert user.email == "maya@example.com"


def test_firestore_session_hydrate_and_flush_diff():
    user = FirebaseUser(
        uid="uid_test_1",
        email="maya@example.com",
        name="Maya",
        picture="",
        id_token="tok_123",
    )
    committed_diffs = []

    empty_collections = {
        "app_settings": [],
        "products": [],
        "scrape_runs": [],
        "customers": [],
        "seen_posts": [],
        "seen_users": [],
        "calendar_events": [],
    }

    def fake_commit(project_id, id_token, before_docs, after_docs):
        committed_diffs.append((project_id, len(before_docs), len(after_docs), after_docs))

    with (
        patch("backend.firebase_store._fetch_all_user_collections", return_value=empty_collections),
        patch("backend.firebase_store._commit_firestore_diff", side_effect=fake_commit),
    ):
        db, mem_engine, flush_fn = open_firestore_session(user)
        try:
            # New account starts with 0 products (for 3-product onboarding) + app_config seeded
            from backend.models import Product

            prods = db.query(Product).all()
            assert len(prods) == 0
            flush_fn()
            assert len(committed_diffs) == 1
            _, before_cnt, after_cnt, docs = committed_diffs[0]
            assert before_cnt == 0
            assert after_cnt >= 1
            assert any(k.endswith("/app_settings/app_config") for k in docs)
        finally:
            db.close()
            mem_engine.dispose()


def test_context_snapshot_portable_case_aggregation(client):
    client.post("/api/scrape/sample")
    res = client.post(
        "/api/assistant/query",
        json={"message": "Show pipeline stats"},
    )
    assert res.status_code == 200
    assert "reply" in res.json()


def test_health_and_dashboard_expose_storage_metadata(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["auth_provider"] == "firebase"
    assert body["firebase_project_id"] == "stridedesk-leads-2026"
    assert body["storage_mode"] in ("local", "mongodb")
    assert body["database_backend"] in ("sqlite", "mongodb")

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert "storage_mode" in dash.json()

    # Missing static assets must 404 instead of serving index.html (prevents MIME blank screens)
    missing_js = client.get("/assets/nonexistent-hash.js")
    assert missing_js.status_code == 404


def test_mongo_session_hydrate_and_flush_diff():
    from backend.mongo_store import open_mongo_session

    user = FirebaseUser(
        uid="uid_mongo_1",
        email="maya@example.com",
        name="Maya",
        picture="",
        id_token="tok_123",
    )
    committed = []
    empty = {
        "app_settings": [],
        "products": [],
        "scrape_runs": [],
        "customers": [],
        "seen_posts": [],
        "seen_users": [],
        "calendar_events": [],
    }

    def fake_commit(uid, before_docs, after_docs):
        committed.append((uid, len(before_docs), len(after_docs), after_docs))

    with (
        patch("backend.mongo_store._fetch_all_user_collections_mongo", return_value=empty),
        patch("backend.mongo_store._commit_mongo_diff", side_effect=fake_commit),
    ):
        db, mem_engine, flush_fn = open_mongo_session(user)
        try:
            from backend.models import Product

            assert db.query(Product).all() == []
            flush_fn()
            assert len(committed) == 1
            uid, before_cnt, after_cnt, docs = committed[0]
            assert uid == "uid_mongo_1"
            assert before_cnt == 0
            assert after_cnt >= 1
            assert any(k.endswith("/app_settings/app_config") for k in docs)
        finally:
            db.close()
            mem_engine.dispose()
