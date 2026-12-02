"""Firebase Authentication ID token verification and Cloud Firestore REST ORM bridge."""

from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import google.auth.transport.requests
import google.oauth2.id_token
import httpx
import requests as py_requests
from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, selectinload, sessionmaker
from sqlalchemy.pool import StaticPool

DEFAULT_FIREBASE_PROJECT_ID = "stridedesk-leads-2026"
FIRESTORE_API_BASE = "https://firestore.googleapis.com/v1"

_CERT_SESSION = py_requests.Session()
_REQUEST_ADAPTER = google.auth.transport.requests.Request(session=_CERT_SESSION)


def get_firebase_project_id() -> str:
    """Resolve active Firebase project ID from environment or default provisioned project."""
    return (os.environ.get("FIREBASE_PROJECT_ID") or DEFAULT_FIREBASE_PROJECT_ID).strip()


@dataclass(frozen=True)
class FirebaseUser:
    """Authenticated Firebase user extracted from a verified ID token."""

    uid: str
    email: str
    name: str
    picture: str
    id_token: str


def verify_bearer_token(auth_header: str) -> Optional[FirebaseUser]:
    """Verify Authorization Bearer Firebase ID token; return None if header is absent."""
    header = (auth_header or "").strip()
    if not header:
        return None
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization scheme. Expected Bearer token.")
    token = header.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing Firebase authentication token.")

    project_id = get_firebase_project_id()
    try:
        claims = google.oauth2.id_token.verify_firebase_token(
            token,
            _REQUEST_ADAPTER,
            audience=project_id,
            clock_skew_in_seconds=5,
        )
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Firebase session expired or invalid: {exc}") from exc

    uid = str(claims.get("sub") or claims.get("user_id") or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Firebase token missing user ID.")
    return FirebaseUser(
        uid=uid,
        email=str(claims.get("email") or ""),
        name=str(claims.get("name") or ""),
        picture=str(claims.get("picture") or ""),
        id_token=token,
    )


def _safe_doc_id(raw: str) -> str:
    cleaned = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in (raw or "").strip())
    return cleaned[:120] or hashlib.sha256((raw or "").encode("utf-8")).hexdigest()[:32]


def _hash_id(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()[:32]


def _iso_str(dt: Optional[datetime]) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_dt(raw: Any) -> Optional[datetime]:
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _to_fs_value(val: Any) -> dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, datetime):
        return {"stringValue": _iso_str(val)}
    return {"stringValue": str(val)}


def _from_fs_value(fv: dict[str, Any]) -> Any:
    if "nullValue" in fv:
        return None
    if "booleanValue" in fv:
        return bool(fv["booleanValue"])
    if "integerValue" in fv:
        return int(fv["integerValue"])
    if "doubleValue" in fv:
        return float(fv["doubleValue"])
    if "stringValue" in fv:
        return str(fv["stringValue"])
    if "timestampValue" in fv:
        return str(fv["timestampValue"])
    return None


def _encode_fields(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {k: _to_fs_value(v) for k, v in data.items()}


def _decode_fields(fields: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {k: _from_fs_value(v) for k, v in (fields or {}).items()}


COLLECTIONS = (
    "app_settings",
    "products",
    "scrape_runs",
    "customers",
    "seen_posts",
    "seen_users",
    "calendar_events",
)


def _fetch_collection(
    project_id: str, uid: str, id_token: str, collection: str
) -> list[dict[str, Any]]:
    url = f"{FIRESTORE_API_BASE}/projects/{project_id}/databases/(default)/documents/users/{uid}/{collection}"
    headers = {"Authorization": f"Bearer {id_token}"}
    docs: list[dict[str, Any]] = []
    page_token: Optional[str] = None

    with httpx.Client(timeout=10.0) as client:
        while True:
            params: dict[str, Any] = {"pageSize": 300}
            if page_token:
                params["pageToken"] = page_token
            r = client.get(url, headers=headers, params=params)
            if r.status_code == 401:
                raise HTTPException(status_code=401, detail="Firebase session expired. Please sign in again.")
            if r.status_code == 403:
                raise HTTPException(status_code=403, detail="Cloud Firestore permission denied for this user.")
            if r.status_code == 404:
                return docs
            if r.status_code != 200:
                raise HTTPException(status_code=502, detail=f"Firestore read failed ({r.status_code}): {r.text[:200]}")
            payload = r.json()
            for item in payload.get("documents", []) or []:
                docs.append(_decode_fields(item.get("fields", {})))
            page_token = payload.get("nextPageToken")
            if not page_token:
                break
    return docs


def _fetch_all_user_collections(project_id: str, uid: str, id_token: str) -> dict[str, list[dict[str, Any]]]:
    with ThreadPoolExecutor(max_workers=len(COLLECTIONS)) as pool:
        futures = {
            col: pool.submit(_fetch_collection, project_id, uid, id_token, col)
            for col in COLLECTIONS
        }
        return {col: fut.result() for col, fut in futures.items()}


def _snapshot_database(db: Session, base_prefix: str) -> dict[str, dict[str, Any]]:
    from backend.models import (
        AppSetting,
        CalendarEvent,
        Customer,
        Product,
        ScrapeRun,
        SeenPost,
        SeenUser,
    )

    docs: dict[str, dict[str, Any]] = {}

    for s in db.scalars(select(AppSetting)).all():
        name = f"{base_prefix}/app_settings/{_safe_doc_id(s.key)}"
        docs[name] = {
            "key": s.key,
            "value_json": s.value_json,
            "updated_at": _iso_str(s.updated_at),
        }

    for p in db.scalars(select(Product)).all():
        name = f"{base_prefix}/products/{p.id}"
        docs[name] = {
            "id": int(p.id),
            "name": p.name,
            "category": p.category,
            "price": float(p.price or 0.0),
            "pitch": p.pitch,
            "keywords_json": p.keywords_json,
            "product_url": p.product_url,
            "active": bool(p.active),
            "created_at": _iso_str(p.created_at),
        }

    for r in db.scalars(select(ScrapeRun)).all():
        name = f"{base_prefix}/scrape_runs/{r.id}"
        docs[name] = {
            "id": int(r.id),
            "started_at": _iso_str(r.started_at),
            "finished_at": _iso_str(r.finished_at),
            "platforms_json": r.platforms_json,
            "keywords_json": r.keywords_json,
            "mode": r.mode,
            "found_total": int(r.found_total or 0),
            "inserted_new": int(r.inserted_new or 0),
            "skipped_duplicate_post": int(r.skipped_duplicate_post or 0),
            "skipped_duplicate_user": int(r.skipped_duplicate_user or 0),
            "skipped_low_relevance": int(r.skipped_low_relevance or 0),
            "status": r.status,
            "notes": r.notes,
        }

    customers = db.scalars(select(Customer).options(selectinload(Customer.activities))).all()
    for c in customers:
        doc_key = _safe_doc_id(f"{c.platform}__{c.username_norm}")
        name = f"{base_prefix}/customers/{doc_key}"
        acts = [
            {
                "id": int(a.id),
                "event_type": a.event_type,
                "summary": a.summary,
                "metadata_json": a.metadata_json,
                "created_at": _iso_str(a.created_at),
            }
            for a in sorted(c.activities, key=lambda x: x.id)
        ]
        docs[name] = {
            "id": int(c.id),
            "platform": c.platform,
            "username": c.username,
            "username_norm": c.username_norm,
            "user_external_id": c.user_external_id,
            "display_name": c.display_name,
            "avatar_url": c.avatar_url,
            "profile_url": c.profile_url,
            "dm_url": c.dm_url,
            "external_post_id": c.external_post_id,
            "post_url": c.post_url,
            "post_text": c.post_text,
            "post_created_at": _iso_str(c.post_created_at),
            "matched_keywords_json": c.matched_keywords_json,
            "source_mode": c.source_mode,
            "intent_score": int(c.intent_score or 0),
            "fitness_goal": c.fitness_goal,
            "recommended_product": c.recommended_product,
            "pain_points_json": c.pain_points_json,
            "assistant_summary": c.assistant_summary,
            "drafted_dm": c.drafted_dm,
            "dm_tone": c.dm_tone,
            "status": c.status,
            "email": c.email,
            "phone": c.phone,
            "deal_value": float(c.deal_value or 0.0),
            "tags_json": c.tags_json,
            "notes": c.notes,
            "dm_sent_count": int(c.dm_sent_count or 0),
            "last_dm_at": _iso_str(c.last_dm_at),
            "call_scheduled_at": _iso_str(c.call_scheduled_at),
            "call_duration_mins": int(c.call_duration_mins or 30),
            "call_title": c.call_title,
            "call_meeting_link": c.call_meeting_link,
            "call_notes": c.call_notes,
            "calendar_added": bool(c.calendar_added),
            "created_at": _iso_str(c.created_at),
            "updated_at": _iso_str(c.updated_at),
            "activities_json": json.dumps(acts),
        }

    for sp in db.scalars(select(SeenPost)).all():
        name = f"{base_prefix}/seen_posts/{_hash_id(f'{sp.platform}:{sp.external_post_id}')}"
        docs[name] = {
            "id": int(sp.id),
            "platform": sp.platform,
            "external_post_id": sp.external_post_id,
            "post_url_canonical": sp.post_url_canonical,
            "author_username_norm": sp.author_username_norm,
            "first_seen_at": _iso_str(sp.first_seen_at),
            "scrape_run_id": int(sp.scrape_run_id) if sp.scrape_run_id is not None else None,
        }

    for su in db.scalars(select(SeenUser)).all():
        name = f"{base_prefix}/seen_users/{_hash_id(f'{su.platform}:{su.username_norm}')}"
        docs[name] = {
            "id": int(su.id),
            "platform": su.platform,
            "username_norm": su.username_norm,
            "user_external_id": su.user_external_id,
            "first_seen_at": _iso_str(su.first_seen_at),
            "scrape_run_id": int(su.scrape_run_id) if su.scrape_run_id is not None else None,
        }

    for ev in db.scalars(select(CalendarEvent)).all():
        name = f"{base_prefix}/calendar_events/{ev.id}"
        docs[name] = {
            "id": int(ev.id),
            "customer_id": int(ev.customer_id),
            "title": ev.title,
            "start_at": _iso_str(ev.start_at),
            "duration_mins": int(ev.duration_mins or 30),
            "meeting_link": ev.meeting_link,
            "notes": ev.notes,
            "calendar_synced": bool(ev.calendar_synced),
            "created_at": _iso_str(ev.created_at),
        }

    return docs


def _commit_firestore_diff(
    project_id: str,
    id_token: str,
    before_docs: dict[str, dict[str, Any]],
    after_docs: dict[str, dict[str, Any]],
) -> None:
    writes: list[dict[str, Any]] = []
    for doc_name, fields in after_docs.items():
        if doc_name not in before_docs or before_docs[doc_name] != fields:
            writes.append({"update": {"name": doc_name, "fields": _encode_fields(fields)}})

    for doc_name in before_docs:
        if doc_name not in after_docs:
            writes.append({"delete": doc_name})

    if not writes:
        return

    commit_url = f"{FIRESTORE_API_BASE}/projects/{project_id}/databases/(default)/documents:commit"
    headers = {"Authorization": f"Bearer {id_token}", "Content-Type": "application/json"}

    with httpx.Client(timeout=12.0) as client:
        for i in range(0, len(writes), 450):
            batch = writes[i : i + 450]
            r = client.post(commit_url, headers=headers, json={"writes": batch})
            if r.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"Firestore write failed ({r.status_code}): {r.text[:250]}",
                )


def _hydrate_session_from_collections(db: Session, collections: dict[str, list[dict[str, Any]]]) -> None:
    from backend.models import (
        ActivityLog,
        AppSetting,
        CalendarEvent,
        Customer,
        Product,
        ScrapeRun,
        SeenPost,
        SeenUser,
    )

    for s in collections.get("app_settings", []):
        if s.get("key"):
            db.add(
                AppSetting(
                    key=str(s["key"]),
                    value_json=str(s.get("value_json") or "{}"),
                    updated_at=_parse_dt(s.get("updated_at")),
                )
            )

    for p in collections.get("products", []):
        db.add(
            Product(
                id=int(p["id"]) if p.get("id") is not None else None,
                name=str(p.get("name") or ""),
                category=str(p.get("category") or "Fitness"),
                price=float(p.get("price") or 0.0),
                pitch=str(p.get("pitch") or ""),
                keywords_json=str(p.get("keywords_json") or "[]"),
                product_url=str(p.get("product_url") or ""),
                active=bool(p.get("active", True)),
                created_at=_parse_dt(p.get("created_at")),
            )
        )

    valid_run_ids: set[int] = set()
    for r in collections.get("scrape_runs", []):
        rid = int(r["id"]) if r.get("id") is not None else None
        if rid is not None:
            valid_run_ids.add(rid)
        db.add(
            ScrapeRun(
                id=rid,
                started_at=_parse_dt(r.get("started_at")),
                finished_at=_parse_dt(r.get("finished_at")),
                platforms_json=str(r.get("platforms_json") or "[]"),
                keywords_json=str(r.get("keywords_json") or "[]"),
                mode=str(r.get("mode") or "live"),
                found_total=int(r.get("found_total") or 0),
                inserted_new=int(r.get("inserted_new") or 0),
                skipped_duplicate_post=int(r.get("skipped_duplicate_post") or 0),
                skipped_duplicate_user=int(r.get("skipped_duplicate_user") or 0),
                skipped_low_relevance=int(r.get("skipped_low_relevance") or 0),
                status=str(r.get("status") or "completed"),
                notes=str(r.get("notes") or ""),
            )
        )

    valid_customer_ids: set[int] = set()
    seen_activity_ids: set[int] = set()
    for c in collections.get("customers", []):
        cid = int(c["id"]) if c.get("id") is not None else None
        if cid is not None:
            valid_customer_ids.add(cid)
        cust = Customer(
            id=cid,
            platform=str(c.get("platform") or ""),
            username=str(c.get("username") or ""),
            username_norm=str(c.get("username_norm") or ""),
            user_external_id=str(c.get("user_external_id") or ""),
            display_name=str(c.get("display_name") or ""),
            avatar_url=str(c.get("avatar_url") or ""),
            profile_url=str(c.get("profile_url") or ""),
            dm_url=str(c.get("dm_url") or ""),
            external_post_id=str(c.get("external_post_id") or ""),
            post_url=str(c.get("post_url") or ""),
            post_text=str(c.get("post_text") or ""),
            post_created_at=_parse_dt(c.get("post_created_at")),
            matched_keywords_json=str(c.get("matched_keywords_json") or "[]"),
            source_mode=str(c.get("source_mode") or "live"),
            intent_score=int(c.get("intent_score") or 50),
            fitness_goal=str(c.get("fitness_goal") or "General Fitness"),
            recommended_product=str(c.get("recommended_product") or ""),
            pain_points_json=str(c.get("pain_points_json") or "[]"),
            assistant_summary=str(c.get("assistant_summary") or ""),
            drafted_dm=str(c.get("drafted_dm") or ""),
            dm_tone=str(c.get("dm_tone") or "friendly"),
            status=str(c.get("status") or "new"),
            email=str(c.get("email") or ""),
            phone=str(c.get("phone") or ""),
            deal_value=float(c.get("deal_value") or 0.0),
            tags_json=str(c.get("tags_json") or "[]"),
            notes=str(c.get("notes") or ""),
            dm_sent_count=int(c.get("dm_sent_count") or 0),
            last_dm_at=_parse_dt(c.get("last_dm_at")),
            call_scheduled_at=_parse_dt(c.get("call_scheduled_at")),
            call_duration_mins=int(c.get("call_duration_mins") or 30),
            call_title=str(c.get("call_title") or ""),
            call_meeting_link=str(c.get("call_meeting_link") or ""),
            call_notes=str(c.get("call_notes") or ""),
            calendar_added=bool(c.get("calendar_added", False)),
            created_at=_parse_dt(c.get("created_at")),
            updated_at=_parse_dt(c.get("updated_at")),
        )
        db.add(cust)
        try:
            acts = json.loads(str(c.get("activities_json") or "[]"))
        except Exception:
            acts = []
        for a in acts if isinstance(acts, list) else []:
            if cid is None:
                continue
            raw_aid = a.get("id")
            aid: Optional[int] = int(raw_aid) if raw_aid is not None else None
            if aid is not None:
                if aid in seen_activity_ids:
                    aid = None
                else:
                    seen_activity_ids.add(aid)
            db.add(
                ActivityLog(
                    id=aid,
                    customer_id=cid,
                    event_type=str(a.get("event_type") or "scraped"),
                    summary=str(a.get("summary") or ""),
                    metadata_json=str(a.get("metadata_json") or "{}"),
                    created_at=_parse_dt(a.get("created_at")),
                )
            )

    db.flush()

    for sp in collections.get("seen_posts", []):
        run_id = int(sp["scrape_run_id"]) if sp.get("scrape_run_id") is not None else None
        db.add(
            SeenPost(
                id=int(sp["id"]) if sp.get("id") is not None else None,
                platform=str(sp.get("platform") or ""),
                external_post_id=str(sp.get("external_post_id") or ""),
                post_url_canonical=str(sp.get("post_url_canonical") or ""),
                author_username_norm=str(sp.get("author_username_norm") or ""),
                first_seen_at=_parse_dt(sp.get("first_seen_at")),
                scrape_run_id=run_id if run_id in valid_run_ids else None,
            )
        )

    for su in collections.get("seen_users", []):
        run_id = int(su["scrape_run_id"]) if su.get("scrape_run_id") is not None else None
        db.add(
            SeenUser(
                id=int(su["id"]) if su.get("id") is not None else None,
                platform=str(su.get("platform") or ""),
                username_norm=str(su.get("username_norm") or ""),
                user_external_id=str(su.get("user_external_id") or ""),
                first_seen_at=_parse_dt(su.get("first_seen_at")),
                scrape_run_id=run_id if run_id in valid_run_ids else None,
            )
        )

    for ev in collections.get("calendar_events", []):
        cid = int(ev.get("customer_id") or 0)
        if cid not in valid_customer_ids:
            continue
        db.add(
            CalendarEvent(
                id=int(ev["id"]) if ev.get("id") is not None else None,
                customer_id=cid,
                title=str(ev.get("title") or ""),
                start_at=_parse_dt(ev.get("start_at")),
                duration_mins=int(ev.get("duration_mins") or 30),
                meeting_link=str(ev.get("meeting_link") or ""),
                notes=str(ev.get("notes") or ""),
                calendar_synced=bool(ev.get("calendar_synced", False)),
                created_at=_parse_dt(ev.get("created_at")),
            )
        )

    db.commit()


def open_firestore_session(user: FirebaseUser):
    """
    Create an isolated in-memory SQLAlchemy Session hydrated from the user's
    Cloud Firestore workspace (`users/{uid}`) and yield `(session, flush_fn)`.
    """
    from backend.database import Base
    from backend.seed import ensure_defaults

    project_id = get_firebase_project_id()
    base_prefix = f"projects/{project_id}/databases/(default)/documents/users/{user.uid}"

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

    collections = _fetch_all_user_collections(project_id, user.uid, user.id_token)
    _hydrate_session_from_collections(db, collections)
    before_docs = _snapshot_database(db, base_prefix)

    # Seed defaults on first visit for brand-new Firebase accounts and persist back.
    db.info["fs_dirty"] = False

    @event.listens_for(db, "after_flush")
    def _mark_dirty(sess, _flush_context):
        if sess.new or sess.dirty or sess.deleted:
            sess.info["fs_dirty"] = True

    if not collections.get("products") or not any(
        s.get("key") == "app_config" for s in collections.get("app_settings", [])
    ):
        ensure_defaults(db)

    def flush_to_firestore() -> None:
        if not db.info.get("fs_dirty"):
            return
        after_docs = _snapshot_database(db, base_prefix)
        _commit_firestore_diff(project_id, user.id_token, before_docs, after_docs)
        db.info["fs_dirty"] = False

    return db, mem_engine, flush_to_firestore
