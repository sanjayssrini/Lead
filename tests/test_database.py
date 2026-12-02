"""Tests for database URL resolution, Postgres normalization, and Vercel /tmp fallback."""

from __future__ import annotations

from pathlib import Path

from backend.database import (
    DEFAULT_DB_PATH,
    get_database_url,
    get_db_path,
    is_vercel_runtime,
    normalize_database_url,
)


def test_normalize_database_url():
    assert (
        normalize_database_url("postgres://user:pass@host:5432/db?sslmode=require")
        == "postgresql+psycopg://user:pass@host:5432/db?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )


def test_get_db_path_and_vercel_fallback(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("STRIDEDESK_DB_PATH", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    assert not is_vercel_runtime()
    assert get_db_path() == DEFAULT_DB_PATH

    monkeypatch.setenv("VERCEL", "1")
    assert is_vercel_runtime()
    assert get_db_path() == Path("/tmp/stridedesk.db")

    custom = tmp_path / "custom.db"
    monkeypatch.setenv("STRIDEDESK_DB_PATH", str(custom))
    assert get_db_path() == custom


def test_get_database_url_precedence(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@db.example.com/stridedesk")
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    assert get_database_url() == "postgresql+psycopg://u:p@db.example.com/stridedesk"

    # Explicit db_path argument must always isolate pytest runs on SQLite
    override = tmp_path / "iso.db"
    assert get_database_url(override) == f"sqlite:///{override}"

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_URL", "postgresql://u2:p2@neon.tech/app")
    assert get_database_url() == "postgresql+psycopg://u2:p2@neon.tech/app"


def test_context_snapshot_portable_case_aggregation(client):
    # Ensure portable SQLAlchemy CASE aggregation succeeds via API/context builder
    client.post("/api/scrape/sample")
    res = client.post(
        "/api/assistant/query",
        json={"message": "Show pipeline stats"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "reply" in body


def test_storage_mode_restore_and_known_keys_dedupe(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["storage_mode"] in ("persistent", "ephemeral")
    assert health.json()["database_backend"] in ("sqlite", "postgres")

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert "storage_mode" in dash.json()

    # Restore a cached lead onto a cold container & verify idempotency + subsequent PATCH
    payload = {
        "platform": "reddit",
        "username": "vercel_cached_runner",
        "display_name": "Riya K.",
        "external_post_id": "rd_cached_99",
        "post_url": "https://www.reddit.com/r/Fitness_India/comments/rd_cached_99/",
        "post_text": "Looking for whey protein suggestions under 2500 without bloating.",
        "intent_score": 82,
        "recommended_product": "Clean Whey Isolate",
        "drafted_dm": "Hi Riya!",
        "status": "new",
    }
    r1 = client.post("/api/customers/restore", json=payload)
    assert r1.status_code == 200
    cid = r1.json()["id"]

    r2 = client.post("/api/customers/restore", json=payload)
    assert r2.status_code == 200
    assert r2.json()["id"] == cid

    patch = client.patch(f"/api/customers/{cid}", json={"notes": "Synced cleanly"})
    assert patch.status_code == 200
    assert patch.json()["notes"] == "Synced cleanly"

    # Verify known_external_keys skips candidates cleanly in ingest_candidates
    from backend.scraper import ingest_candidates
    from backend.database import make_engine
    from sqlalchemy.orm import sessionmaker
    import os

    eng = make_engine(Path(os.environ["STRIDEDESK_DB_PATH"]))
    Sess = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    with Sess() as db:
        run, inserted = ingest_candidates(
            db=db,
            candidates=[
                {
                    "platform": "instagram",
                    "username": "ephemeral_skip_user",
                    "external_post_id": "ig_ephemeral_1",
                    "post_text": "Looking for home workout dumbbells in Bangalore",
                }
            ],
            mode="live",
            platforms=["instagram"],
            keywords=["dumbbells"],
            known_external_keys=["post:instagram:ig_ephemeral_1"],
        )
        assert run.inserted_new == 0
        assert len(inserted) == 0
    eng.dispose()
