"""Pytest fixtures providing an isolated temporary SQLite database per test."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.database import Base, make_engine
from backend.main import app, get_db
from backend.seed import ensure_defaults
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_stridedesk.db"


@pytest.fixture()
def client(test_db_path: Path):
    os.environ["STRIDEDESK_DB_PATH"] = str(test_db_path)
    test_engine = make_engine(test_db_path)
    TestingSession = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    with TestingSession() as db:
        ensure_defaults(db)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    test_engine.dispose()
