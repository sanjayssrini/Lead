"""FastAPI application for StrideDesk: Social Fitness Lead Scout, CRM, Calendar & Assistant."""

from __future__ import annotations

import csv
import io
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from backend.calendar_utils import (
    build_google_calendar_url,
    build_ics_content,
    build_outlook_calendar_url,
)
from backend.database import (
    ensure_ready,
    get_db,
    get_database_backend,
    get_storage_mode,
    init_db,
    is_vercel_runtime,
)
from backend.firebase_store import get_firebase_project_id
from backend.intelligence import (
    analyze_lead,
    answer_assistant_query,
    build_smart_brain_briefing,
    customer_meta_key,
    draft_dm_message,
    generate_objection_reply,
    get_customer_smart_meta_map,
    save_customer_smart_meta_map,
    upsert_customer_meta_entry,
)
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
from backend.schemas import (
    ActivityOut,
    AssistantAction,
    AssistantQueryIn,
    AssistantResponseOut,
    CalendarEventOut,
    CustomerOut,
    CustomerRestoreIn,
    CustomerUpdate,
    DmTone,
    InboxResetIn,
    ManualIngestBatch,
    ObjectionReplyIn,
    ProductIn,
    ProductOut,
    ScheduleCallIn,
    ScrapeRequest,
    ScrapeRunOut,
    SettingsPayload,
)
from backend.scraper import (
    canonicalize_url,
    ingest_candidates,
    normalize_platform,
    normalize_username,
    run_live_scrape_async,
)
from backend.seed import (
    DEFAULT_SETTINGS,
    ensure_defaults,
    load_sample_leads,
    seed_missing_herbalife_products,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not is_vercel_runtime():
        ensure_ready()
    yield


app = FastAPI(title="StrideDesk API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _json_list(raw: str) -> list[str]:
    try:
        val = json.loads(raw or "[]")
        return val if isinstance(val, list) else []
    except Exception:
        return []


def _json_dict(raw: str) -> dict:
    try:
        val = json.loads(raw or "{}")
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


def _utc_dt(dt: Optional[datetime]) -> Optional[datetime]:
    """Ensure every timestamp serialized to JSON carries explicit UTC tzinfo (never naive)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _serialize_customer(
    c: Customer,
    meta_map: Optional[dict[str, dict[str, Any]]] = None,
    products: Optional[list[Product]] = None,
) -> CustomerOut:
    meta = (meta_map or {}).get(customer_meta_key(c.platform, c.username_norm), {})
    if not meta or "why_reasons" not in meta or "warmup_comment" not in meta:
        computed = analyze_lead(
            username=c.username,
            display_name=c.display_name,
            post_text=c.post_text,
            target_keywords=_json_list(c.matched_keywords_json),
            products=products or [],
            tone=c.dm_tone or "friendly",
            post_created_at=_utc_dt(c.post_created_at),
            source_hint=f"{c.display_name} {c.post_url}",
        )
        meta = {
            "region_state": meta.get("region_state") or computed["region_state"],
            "region_city": meta.get("region_city") or computed["region_city"],
            "dialect_cues": meta.get("dialect_cues") or computed["dialect_cues"],
            "buyer_stage": meta.get("buyer_stage") or computed["buyer_stage"],
            "life_event": meta.get("life_event") or computed["life_event"],
            "why_reasons": meta.get("why_reasons") or computed["why_reasons"],
            "bundle_suggestion": meta.get("bundle_suggestion") or computed["bundle_suggestion"],
            "bundle_value": meta.get("bundle_value") or computed["bundle_value"],
            "warmup_comment": meta.get("warmup_comment") or computed["warmup_comment"],
            "freshness_badge": meta.get("freshness_badge") or computed["freshness_badge"],
            "followup_stage": int(meta.get("followup_stage") or 0),
            "followup_due_at": meta.get("followup_due_at"),
            "refill_due_at": meta.get("refill_due_at"),
        }

    def _parse_opt_dt(raw_v: Any) -> Optional[datetime]:
        if not raw_v:
            return None
        try:
            return _utc_dt(datetime.fromisoformat(str(raw_v).replace("Z", "+00:00")))
        except Exception:
            return None

    return CustomerOut(
        id=c.id,
        platform=c.platform,
        username=c.username,
        username_norm=c.username_norm,
        display_name=c.display_name,
        avatar_url=c.avatar_url,
        profile_url=c.profile_url,
        dm_url=c.dm_url,
        external_post_id=c.external_post_id,
        post_url=c.post_url,
        post_text=c.post_text,
        post_created_at=_utc_dt(c.post_created_at),
        matched_keywords=_json_list(c.matched_keywords_json),
        source_mode=c.source_mode,
        intent_score=c.intent_score,
        fitness_goal=c.fitness_goal,
        recommended_product=c.recommended_product,
        pain_points=_json_list(c.pain_points_json),
        assistant_summary=c.assistant_summary,
        drafted_dm=c.drafted_dm,
        dm_tone=c.dm_tone,
        status=c.status,  # type: ignore[arg-type]
        email=c.email,
        phone=c.phone,
        deal_value=c.deal_value,
        tags=_json_list(c.tags_json),
        notes=c.notes,
        dm_sent_count=c.dm_sent_count,
        last_dm_at=_utc_dt(c.last_dm_at),
        call_scheduled_at=_utc_dt(c.call_scheduled_at),
        call_duration_mins=c.call_duration_mins,
        call_title=c.call_title,
        call_meeting_link=c.call_meeting_link,
        call_notes=c.call_notes,
        calendar_added=c.calendar_added,
        created_at=_utc_dt(c.created_at) or datetime.now(timezone.utc),
        updated_at=_utc_dt(c.updated_at) or datetime.now(timezone.utc),
        activities=[
            ActivityOut(
                id=a.id,
                customer_id=a.customer_id,
                event_type=a.event_type,
                summary=a.summary,
                metadata=_json_dict(a.metadata_json),
                created_at=_utc_dt(a.created_at) or datetime.now(timezone.utc),
            )
            for a in sorted(c.activities, key=lambda x: x.created_at, reverse=True)
        ],
        region_state=str(meta.get("region_state") or ""),
        region_city=str(meta.get("region_city") or ""),
        dialect_cues=list(meta.get("dialect_cues") or []),
        buyer_stage=str(meta.get("buyer_stage") or "Problem-Aware"),
        life_event=str(meta.get("life_event") or ""),
        why_reasons=list(meta.get("why_reasons") or []),
        bundle_suggestion=str(meta.get("bundle_suggestion") or ""),
        bundle_value=float(meta.get("bundle_value") or 0.0),
        warmup_comment=str(meta.get("warmup_comment") or ""),
        freshness_badge=str(meta.get("freshness_badge") or ""),
        followup_stage=int(meta.get("followup_stage") or 0),
        followup_due_at=_parse_opt_dt(meta.get("followup_due_at")),
        refill_due_at=_parse_opt_dt(meta.get("refill_due_at")),
    )


def _serialize_run(run: ScrapeRun) -> ScrapeRunOut:
    return ScrapeRunOut(
        id=run.id,
        started_at=_utc_dt(run.started_at) or datetime.now(timezone.utc),
        finished_at=_utc_dt(run.finished_at),
        platforms=_json_list(run.platforms_json),
        keywords=_json_list(run.keywords_json),
        mode=run.mode,
        found_total=run.found_total,
        inserted_new=run.inserted_new,
        skipped_duplicate_post=run.skipped_duplicate_post,
        skipped_duplicate_user=run.skipped_duplicate_user,
        skipped_low_relevance=run.skipped_low_relevance,
        status=run.status,
        notes=run.notes,
    )


def _serialize_calendar_event(ev: CalendarEvent, cust: Customer) -> CalendarEventOut:
    start_utc = _utc_dt(ev.start_at) or datetime.now(timezone.utc)
    details = (
        f"Customer: {cust.display_name} (@{cust.username} on {cust.platform.title()})\n"
        f"Recommended Product: {cust.recommended_product}\n"
        f"Original Post: {cust.post_url or cust.profile_url}\n\n"
        f"Notes:\n{ev.notes}"
    ).strip()
    return CalendarEventOut(
        id=ev.id,
        customer_id=ev.customer_id,
        customer_username=cust.username,
        customer_display_name=cust.display_name,
        platform=cust.platform,
        title=ev.title,
        start_at=start_utc,
        duration_mins=ev.duration_mins,
        meeting_link=ev.meeting_link,
        notes=ev.notes,
        calendar_synced=ev.calendar_synced,
        google_calendar_url=build_google_calendar_url(
            ev.title, start_utc, ev.duration_mins, details=details, location=ev.meeting_link
        ),
        outlook_calendar_url=build_outlook_calendar_url(
            ev.title, start_utc, ev.duration_mins, details=details, location=ev.meeting_link
        ),
        ics_download_url=f"/api/calendar/events/{ev.id}/ics",
        created_at=_utc_dt(ev.created_at) or datetime.now(timezone.utc),
    )


def _get_settings_dict(db: Session) -> dict[str, Any]:
    return ensure_defaults(db)


@app.get("/api/health")
def health_check(request: Request):
    has_auth = bool(request.headers.get("authorization"))
    return {
        "status": "ok",
        "auth_provider": "firebase",
        "firebase_project_id": get_firebase_project_id(),
        "storage_mode": get_storage_mode(authenticated_firebase=has_auth),
        "database_backend": get_database_backend(authenticated_firebase=has_auth),
    }


@app.get("/api/dashboard")
def get_dashboard(request: Request, db: Session = Depends(get_db)):
    has_auth = bool(request.headers.get("authorization"))
    status_rows = db.execute(
        select(Customer.status, func.count(Customer.id)).group_by(Customer.status)
    ).all()
    counts_by_status = {k: v for k, v in status_rows}
    platform_rows = db.execute(
        select(Customer.platform, func.count(Customer.id)).group_by(Customer.platform)
    ).all()
    counts_by_platform = {k: v for k, v in platform_rows}
    closed_revenue = float(
        db.scalar(
            select(func.coalesce(func.sum(Customer.deal_value), 0.0)).where(
                Customer.status == "success"
            )
        )
        or 0.0
    )
    upcoming_calls = db.scalar(
        select(func.count(CalendarEvent.id)).where(
            CalendarEvent.start_at >= datetime.now(timezone.utc)
        )
    ) or 0
    last_run = db.scalar(select(ScrapeRun).order_by(ScrapeRun.id.desc()).limit(1))
    return {
        "total_customers": sum(counts_by_status.values()),
        "counts_by_status": counts_by_status,
        "counts_by_platform": counts_by_platform,
        "closed_revenue": closed_revenue,
        "seen_posts_count": db.scalar(select(func.count(SeenPost.id))) or 0,
        "seen_users_count": db.scalar(select(func.count(SeenUser.id))) or 0,
        "upcoming_calls_count": upcoming_calls,
        "last_run": _serialize_run(last_run) if last_run else None,
        "storage_mode": get_storage_mode(authenticated_firebase=has_auth),
        "database_backend": get_database_backend(authenticated_firebase=has_auth),
    }


def _upsert_restored_customer(db: Session, payload: CustomerRestoreIn) -> Customer:
    """Idempotently ensure a customer snapshot exists in the active container DB."""
    plat = normalize_platform(payload.platform)
    uname = payload.username.strip().lstrip("@")
    unorm = normalize_username(uname)
    existing = db.scalar(
        select(Customer)
        .options(selectinload(Customer.activities))
        .where((Customer.platform == plat) & (Customer.username_norm == unorm))
        .limit(1)
    )
    if existing is not None:
        return existing

    cust = Customer(
        platform=plat,
        username=uname,
        username_norm=unorm,
        display_name=payload.display_name or uname,
        avatar_url=payload.avatar_url,
        profile_url=payload.profile_url,
        dm_url=payload.dm_url,
        external_post_id=payload.external_post_id,
        post_url=payload.post_url,
        post_text=payload.post_text,
        post_created_at=payload.post_created_at,
        matched_keywords_json=json.dumps(payload.matched_keywords),
        source_mode=payload.source_mode,
        intent_score=payload.intent_score,
        fitness_goal=payload.fitness_goal,
        recommended_product=payload.recommended_product,
        pain_points_json=json.dumps(payload.pain_points),
        assistant_summary=payload.assistant_summary,
        drafted_dm=payload.drafted_dm,
        dm_tone=payload.dm_tone,
        status=payload.status,
        email=payload.email,
        phone=payload.phone,
        deal_value=payload.deal_value,
        tags_json=json.dumps(payload.tags),
        notes=payload.notes,
        dm_sent_count=payload.dm_sent_count,
        last_dm_at=payload.last_dm_at,
    )
    db.add(cust)
    db.flush()

    seen_post = db.scalar(
        select(SeenPost)
        .where((SeenPost.platform == plat) & (SeenPost.external_post_id == payload.external_post_id))
        .limit(1)
    )
    if seen_post is None:
        db.add(
            SeenPost(
                platform=plat,
                external_post_id=payload.external_post_id,
                post_url_canonical=canonicalize_url(payload.post_url),
                author_username_norm=unorm,
            )
        )

    seen_user = db.scalar(
        select(SeenUser)
        .where((SeenUser.platform == plat) & (SeenUser.username_norm == unorm))
        .limit(1)
    )
    if seen_user is None:
        db.add(SeenUser(platform=plat, username_norm=unorm))

    db.commit()
    db.refresh(cust)
    return db.scalar(
        select(Customer).options(selectinload(Customer.activities)).where(Customer.id == cust.id)
    ) or cust


@app.post("/api/customers/restore", response_model=CustomerOut)
def restore_customer(payload: CustomerRestoreIn, db: Session = Depends(get_db)):
    """Ensure a cached customer record exists in this container DB (used in Vercel ephemeral mode)."""
    cust = _upsert_restored_customer(db, payload)
    return _serialize_customer(cust, meta_map=get_customer_smart_meta_map(db))


@app.get("/api/customers", response_model=list[CustomerOut])
def list_customers(
    status: Optional[str] = Query(default=None),
    platform: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: str = Query(default="intent_desc"),
    db: Session = Depends(get_db),
):
    stmt = select(Customer).options(selectinload(Customer.activities))
    if status and status != "all":
        stmt = stmt.where(Customer.status == status)
    if platform and platform != "all":
        stmt = stmt.where(Customer.platform == platform.lower())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.username.ilike(q),
                Customer.display_name.ilike(q),
                Customer.post_text.ilike(q),
                Customer.recommended_product.ilike(q),
                Customer.notes.ilike(q),
            )
        )

    if sort == "newest":
        stmt = stmt.order_by(Customer.created_at.desc())
    elif sort == "updated":
        stmt = stmt.order_by(Customer.updated_at.desc())
    else:
        stmt = stmt.order_by(Customer.intent_score.desc(), Customer.created_at.desc())

    rows = db.scalars(stmt).all()
    meta_map = get_customer_smart_meta_map(db)
    products = db.scalars(select(Product)).all()
    return [_serialize_customer(c, meta_map=meta_map, products=products) for c in rows]


@app.get("/api/customers/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    cust = db.scalar(
        select(Customer)
        .options(selectinload(Customer.activities))
        .where(Customer.id == customer_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    return _serialize_customer(cust, meta_map=get_customer_smart_meta_map(db), products=db.scalars(select(Product)).all())


@app.patch("/api/customers/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, payload: CustomerUpdate, db: Session = Depends(get_db)):
    cust = db.scalar(
        select(Customer)
        .options(selectinload(Customer.activities))
        .where(Customer.id == customer_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    prev_status = cust.status
    if payload.status is not None and payload.status != prev_status:
        cust.status = payload.status
        db.add(
            ActivityLog(
                customer_id=cust.id,
                event_type="status_changed",
                summary=f"Status updated: {prev_status.replace('_', ' ').title()} → {payload.status.replace('_', ' ').title()}",
                metadata_json=json.dumps({"from": prev_status, "to": payload.status}),
            )
        )
        if payload.status == "success":
            refill_dt = datetime.now(timezone.utc) + timedelta(days=21)
            upsert_customer_meta_entry(
                db,
                cust,
                {"refill_due_at": refill_dt.isoformat(), "followup_due_at": None},
            )
            existing_refill = db.scalar(
                select(CalendarEvent)
                .where(
                    (CalendarEvent.customer_id == cust.id)
                    & (CalendarEvent.title.ilike("%Refill%"))
                )
                .limit(1)
            )
            if existing_refill is None:
                db.add(
                    CalendarEvent(
                        customer_id=cust.id,
                        title=f"Day-21 Refill Check-in — @{cust.username} ({cust.recommended_product})",
                        start_at=refill_dt,
                        duration_mins=15,
                        meeting_link="",
                        notes="21-Day transformation progress check & monthly Herbalife refill reminder.",
                        calendar_synced=False,
                    )
                )

    if payload.display_name is not None:
        cust.display_name = payload.display_name.strip()
    if payload.email is not None:
        cust.email = payload.email.strip()
    if payload.phone is not None:
        cust.phone = payload.phone.strip()
    if payload.deal_value is not None:
        cust.deal_value = float(payload.deal_value)
    if payload.recommended_product is not None:
        cust.recommended_product = payload.recommended_product.strip()
    if payload.tags is not None:
        cust.tags_json = json.dumps(payload.tags)
    if payload.notes is not None and payload.notes != cust.notes:
        cust.notes = payload.notes
        db.add(
            ActivityLog(
                customer_id=cust.id,
                event_type="note_updated",
                summary="Updated customer CRM notes",
            )
        )
    if payload.drafted_dm is not None:
        cust.drafted_dm = payload.drafted_dm
    if payload.dm_tone is not None:
        cust.dm_tone = payload.dm_tone

    cust.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cust)
    return _serialize_customer(cust, meta_map=get_customer_smart_meta_map(db), products=db.scalars(select(Product)).all())


@app.delete("/api/customers/inbox")
def clear_inbox(
    preserve_dedupe: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    """Delete all 'new' Scout Inbox leads; optionally clear non-CRM dedupe locks."""
    return _perform_inbox_reset(db, "clear_inbox" if preserve_dedupe else "full_reset")


@app.post("/api/customers/inbox/reset")
def reset_inbox(payload: InboxResetIn, db: Session = Depends(get_db)):
    """Reset Scout Inbox ('clear_inbox' keeps dedupe locks; 'full_reset' also clears inbox dedupe history)."""
    return _perform_inbox_reset(db, payload.mode)


def _perform_inbox_reset(db: Session, mode: str) -> dict[str, Any]:
    inbox_customers = db.scalars(select(Customer).where(Customer.status == "new")).all()
    deleted_count = len(inbox_customers)
    for cust in inbox_customers:
        db.delete(cust)
    db.flush()

    cleared_dedupe = False
    if mode == "full_reset":
        # Preserve dedupe locks for active/closed CRM customers (`pending`, `call_scheduled`, `success`, `rejected`)
        retained = db.scalars(select(Customer).where(Customer.status != "new")).all()
        retained_users = {(c.platform, c.username_norm) for c in retained}
        retained_posts = {(c.platform, c.external_post_id) for c in retained}

        for sp in db.scalars(select(SeenPost)).all():
            if (sp.platform, sp.external_post_id) not in retained_posts:
                db.delete(sp)
        for su in db.scalars(select(SeenUser)).all():
            if (su.platform, su.username_norm) not in retained_users:
                db.delete(su)
        for run in db.scalars(select(ScrapeRun)).all():
            db.delete(run)
        cursors = db.get(AppSetting, "reddit_cursors")
        if cursors is not None:
            db.delete(cursors)
        offsets = db.get(AppSetting, "search_page_offsets")
        if offsets is not None:
            db.delete(offsets)
        cleared_dedupe = True

    db.commit()
    return {
        "mode": mode,
        "deleted_inbox_count": deleted_count,
        "cleared_dedupe_ledger": cleared_dedupe,
    }


@app.delete("/api/customers/{customer_id}")
def delete_customer(customer_id: int, db: Session = Depends(get_db)):
    """Delete card from CRM while keeping SeenPost & SeenUser intact forever."""
    cust = db.get(Customer, customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    db.delete(cust)
    db.commit()
    return {"deleted": True, "dedupe_preserved": True}


@app.post("/api/customers/{customer_id}/dm-opened")
def record_dm_opened(
    customer_id: int,
    move_to_pending: bool = True,
    db: Session = Depends(get_db),
):
    cust = db.scalar(
        select(Customer)
        .options(selectinload(Customer.activities))
        .where(Customer.id == customer_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    now = datetime.now(timezone.utc)
    cust.dm_sent_count += 1
    cust.last_dm_at = now
    if move_to_pending and cust.status == "new":
        cust.status = "pending"

    due_at = now + timedelta(hours=48)
    meta_map = get_customer_smart_meta_map(db)
    key = customer_meta_key(cust.platform, cust.username_norm)
    curr_meta = meta_map.get(key, {})
    next_stage = max(1, int(curr_meta.get("followup_stage") or 0))
    meta_map[key] = {**curr_meta, "followup_stage": next_stage, "followup_due_at": due_at.isoformat()}
    save_customer_smart_meta_map(db, meta_map)

    db.add(
        ActivityLog(
            customer_id=cust.id,
            event_type="dm_opened",
            summary=f"Opened direct DM on {cust.platform.title()} (attempt #{cust.dm_sent_count} · 48h follow-up set)",
        )
    )

    resolved_dm_url = cust.dm_url
    if cust.platform == "reddit":
        subj = quote(f"Quick note about {cust.fitness_goal}")
        body = quote(cust.drafted_dm or "")
        resolved_dm_url = f"https://www.reddit.com/message/compose/?to={quote(cust.username)}&subject={subj}&message={body}"

    db.commit()
    db.refresh(cust)
    return {"customer": _serialize_customer(cust, meta_map=meta_map), "dm_url": resolved_dm_url}


@app.post("/api/customers/{customer_id}/record-followup", response_model=CustomerOut)
def record_followup(customer_id: int, db: Session = Depends(get_db)):
    """Advance follow-up cadence Stage 1 -> Stage 2 -> Stage 3 and set the next smart check-in."""
    cust = db.scalar(
        select(Customer)
        .options(selectinload(Customer.activities))
        .where(Customer.id == customer_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    now = datetime.now(timezone.utc)
    cust.dm_sent_count += 1
    cust.last_dm_at = now
    cust.updated_at = now
    meta_map = get_customer_smart_meta_map(db)
    key = customer_meta_key(cust.platform, cust.username_norm)
    curr_meta = meta_map.get(key, {})
    stage = int(curr_meta.get("followup_stage") or 1) + 1
    next_due = now + timedelta(hours=72 if stage == 2 else 120)
    meta_map[key] = {**curr_meta, "followup_stage": stage, "followup_due_at": next_due.isoformat()}
    save_customer_smart_meta_map(db, meta_map)

    db.add(
        ActivityLog(
            customer_id=cust.id,
            event_type="followup_sent",
            summary=f"Follow-up nudge #{stage} sent; next check-in scheduled",
        )
    )
    db.commit()
    db.refresh(cust)
    return _serialize_customer(cust, meta_map=meta_map)


@app.post("/api/customers/{customer_id}/objection-reply")
def objection_reply(customer_id: int, payload: ObjectionReplyIn, db: Session = Depends(get_db)):
    """SalesBot Persuasion / Objection Buster for Herbalife pricing, safety, doctor, or time doubts."""
    cust = db.get(Customer, customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    return generate_objection_reply(cust, payload.reply_text, tone=payload.tone)


@app.post("/api/customers/{customer_id}/regenerate-dm", response_model=CustomerOut)
def regenerate_dm(
    customer_id: int,
    tone: DmTone = "friendly",
    db: Session = Depends(get_db),
):
    cust = db.scalar(
        select(Customer)
        .options(selectinload(Customer.activities))
        .where(Customer.id == customer_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    settings = _get_settings_dict(db)
    meta_map = get_customer_smart_meta_map(db)
    meta = meta_map.get(customer_meta_key(cust.platform, cust.username_norm), {})
    new_dm = draft_dm_message(
        username=cust.username,
        display_name=cust.display_name,
        post_text=cust.post_text,
        recommended_product=cust.recommended_product or "Herbalife Formula 1 Nutritional Shake Mix",
        pain_points=_json_list(cust.pain_points_json),
        tone=tone,
        client_name=settings.get("client_name", "Maya"),
        region_state=str(meta.get("region_state") or ""),
        region_city=str(meta.get("region_city") or ""),
    )
    cust.drafted_dm = new_dm
    cust.dm_tone = tone
    cust.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cust)
    return _serialize_customer(cust, meta_map=meta_map)


@app.post("/api/customers/{customer_id}/schedule-call", response_model=CalendarEventOut)
def schedule_call(
    customer_id: int,
    payload: ScheduleCallIn,
    db: Session = Depends(get_db),
):
    cust = db.get(Customer, customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    settings = _get_settings_dict(db)
    start_at = payload.start_at
    if start_at.tzinfo is None:
        start_at = start_at.replace(tzinfo=timezone.utc)

    title = (payload.title or "").strip() or f"Fitness Product Call — @{cust.username}"
    meeting_link = payload.meeting_link.strip() or settings.get("default_meeting_link", "")

    cust.status = "call_scheduled"
    cust.call_scheduled_at = start_at
    cust.call_duration_mins = payload.duration_mins
    cust.call_title = title
    cust.call_meeting_link = meeting_link
    cust.call_notes = payload.notes.strip()
    if payload.mark_calendar_added:
        cust.calendar_added = True

    ev = CalendarEvent(
        customer_id=cust.id,
        title=title,
        start_at=start_at,
        duration_mins=payload.duration_mins,
        meeting_link=meeting_link,
        notes=payload.notes.strip(),
        calendar_synced=payload.mark_calendar_added,
    )
    db.add(ev)
    db.add(
        ActivityLog(
            customer_id=cust.id,
            event_type="call_scheduled",
            summary=f"Call scheduled: {title} ({start_at.strftime('%Y-%m-%d %H:%M UTC')})",
        )
    )
    db.commit()
    db.refresh(ev)
    return _serialize_calendar_event(ev, cust)


@app.get("/api/calendar/events", response_model=list[CalendarEventOut])
def list_calendar_events(db: Session = Depends(get_db)):
    rows = db.execute(
        select(CalendarEvent, Customer)
        .join(Customer, CalendarEvent.customer_id == Customer.id)
        .order_by(CalendarEvent.start_at.asc())
    ).all()
    return [_serialize_calendar_event(ev, cust) for ev, cust in rows]


@app.patch("/api/calendar/events/{event_id}/mark-synced", response_model=CalendarEventOut)
def mark_calendar_synced(event_id: int, db: Session = Depends(get_db)):
    ev = db.get(CalendarEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Calendar event not found")
    cust = db.get(Customer, ev.customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    ev.calendar_synced = True
    cust.calendar_added = True
    db.add(
        ActivityLog(
            customer_id=cust.id,
            event_type="calendar_exported",
            summary=f"Added call '{ev.title}' to external calendar",
        )
    )
    db.commit()
    db.refresh(ev)
    return _serialize_calendar_event(ev, cust)


@app.get("/api/calendar/events/{event_id}/ics")
def download_ics(event_id: int, db: Session = Depends(get_db)):
    ev = db.get(CalendarEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Calendar event not found")
    cust = db.get(Customer, ev.customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    details = (
        f"Customer: {cust.display_name} (@{cust.username} on {cust.platform})\n"
        f"Recommended Product: {cust.recommended_product}\n"
        f"Notes: {ev.notes}"
    ).strip()
    ics_text = build_ics_content(
        event_id=ev.id,
        title=ev.title,
        start_at=ev.start_at,
        duration_mins=ev.duration_mins,
        details=details,
        location=ev.meeting_link,
    )
    ev.calendar_synced = True
    cust.calendar_added = True
    db.commit()

    return Response(
        content=ics_text,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="stridedesk-call-{ev.id}.ics"'},
    )


@app.get("/api/brain")
def get_smart_brain(db: Session = Depends(get_db)):
    """Return Smart Brain Morning Briefing: Golden-Hour strike leads, follow-ups due, refills, and state breakdown."""
    settings = _get_settings_dict(db)
    meta_map = get_customer_smart_meta_map(db)
    products = db.scalars(select(Product)).all()
    customers = db.scalars(select(Customer).options(selectinload(Customer.activities))).all()
    serialized = [
        _serialize_customer(c, meta_map=meta_map, products=products).model_dump(mode="json")
        for c in customers
    ]
    upcoming_calls = db.scalar(
        select(func.count(CalendarEvent.id)).where(CalendarEvent.start_at >= datetime.now(timezone.utc))
    ) or 0
    closed_revenue = float(
        db.scalar(select(func.coalesce(func.sum(Customer.deal_value), 0.0)).where(Customer.status == "success"))
        or 0.0
    )
    return build_smart_brain_briefing(
        db=db,
        serialized_customers=serialized,
        upcoming_calls=upcoming_calls,
        closed_revenue=closed_revenue,
        currency=settings.get("currency_symbol", "₹"),
    )


@app.post("/api/scrape/run")
async def trigger_scrape(payload: ScrapeRequest, db: Session = Depends(get_db)):
    settings = _get_settings_dict(db)
    keywords = payload.keywords or settings.get("target_keywords", DEFAULT_SETTINGS["target_keywords"])
    run, inserted = await run_live_scrape_async(
        db=db,
        platforms=payload.platforms,
        keywords=keywords,
        limit_per_platform=payload.limit_per_platform,
        min_intent_score=payload.min_intent_score,
        settings=settings,
        reddit_subreddits=payload.reddit_subreddits,
        reddit_search_all=payload.reddit_search_all,
        known_external_keys=payload.known_external_keys,
        target_states=payload.target_states,
        south_india_only=payload.south_india_only,
        max_age_days=payload.max_age_days,
    )
    inserted_ids = [c.id for c in inserted]
    meta_map = get_customer_smart_meta_map(db)
    products = db.scalars(select(Product)).all()
    full_inserted = (
        db.scalars(
            select(Customer)
            .options(selectinload(Customer.activities))
            .where(Customer.id.in_(inserted_ids))
        ).all()
        if inserted_ids
        else []
    )
    return {
        "run": _serialize_run(run),
        "inserted_customers": [_serialize_customer(c, meta_map=meta_map, products=products) for c in full_inserted],
    }


@app.post("/api/scrape/sample")
def trigger_sample_leads(db: Session = Depends(get_db)):
    settings = _get_settings_dict(db)
    run, inserted = load_sample_leads(db, settings)
    inserted_ids = [c.id for c in inserted]
    meta_map = get_customer_smart_meta_map(db)
    products = db.scalars(select(Product)).all()
    full_inserted = (
        db.scalars(
            select(Customer)
            .options(selectinload(Customer.activities))
            .where(Customer.id.in_(inserted_ids))
        ).all()
        if inserted_ids
        else []
    )
    return {
        "run": _serialize_run(run),
        "inserted_customers": [_serialize_customer(c, meta_map=meta_map, products=products) for c in full_inserted],
    }


@app.post("/api/leads/ingest")
def manual_ingest(payload: ManualIngestBatch, db: Session = Depends(get_db)):
    settings = _get_settings_dict(db)
    candidates = [item.model_dump() for item in payload.items]
    platforms = list({item.platform.lower() for item in payload.items})
    run, inserted = ingest_candidates(
        db=db,
        candidates=candidates,
        mode="ingest",
        platforms=platforms,
        keywords=settings.get("target_keywords", []),
        min_intent_score=0,
        tone=settings.get("default_dm_tone", "friendly"),
        client_name=settings.get("client_name", "Maya"),
        extra_notes="Captured via Quick Capture / Bookmarklet / API Ingest",
        target_states=settings.get("target_states"),
        south_india_only=False,
    )
    inserted_ids = [c.id for c in inserted]
    meta_map = get_customer_smart_meta_map(db)
    products = db.scalars(select(Product)).all()
    full_inserted = (
        db.scalars(
            select(Customer)
            .options(selectinload(Customer.activities))
            .where(Customer.id.in_(inserted_ids))
        ).all()
        if inserted_ids
        else []
    )
    return {
        "run": _serialize_run(run),
        "inserted_customers": [_serialize_customer(c, meta_map=meta_map, products=products) for c in full_inserted],
    }


@app.get("/api/scrape/runs", response_model=list[ScrapeRunOut])
def list_scrape_runs(db: Session = Depends(get_db)):
    runs = db.scalars(select(ScrapeRun).order_by(ScrapeRun.id.desc()).limit(25)).all()
    return [_serialize_run(r) for r in runs]


@app.get("/api/dedupe/ledger")
def get_dedupe_ledger(search: str = "", db: Session = Depends(get_db)):
    post_stmt = select(SeenPost).order_by(SeenPost.first_seen_at.desc()).limit(100)
    user_stmt = select(SeenUser).order_by(SeenUser.first_seen_at.desc()).limit(100)
    if search.strip():
        q = f"%{search.strip().lower()}%"
        post_stmt = post_stmt.where(
            or_(
                SeenPost.author_username_norm.ilike(q),
                SeenPost.post_url_canonical.ilike(q),
                SeenPost.platform.ilike(q),
            )
        )
        user_stmt = user_stmt.where(
            or_(SeenUser.username_norm.ilike(q), SeenUser.platform.ilike(q))
        )

    posts = db.scalars(post_stmt).all()
    users = db.scalars(user_stmt).all()
    return {
        "total_seen_posts": db.scalar(select(func.count(SeenPost.id))) or 0,
        "total_seen_users": db.scalar(select(func.count(SeenUser.id))) or 0,
        "seen_posts": [
            {
                "id": p.id,
                "platform": p.platform,
                "external_post_id": p.external_post_id,
                "post_url_canonical": p.post_url_canonical,
                "author_username_norm": p.author_username_norm,
                "first_seen_at": p.first_seen_at.isoformat(),
            }
            for p in posts
        ],
        "seen_users": [
            {
                "id": u.id,
                "platform": u.platform,
                "username_norm": u.username_norm,
                "user_external_id": u.user_external_id,
                "first_seen_at": u.first_seen_at.isoformat(),
            }
            for u in users
        ],
    }


@app.post("/api/assistant/query", response_model=AssistantResponseOut)
def query_assistant(payload: AssistantQueryIn, db: Session = Depends(get_db)):
    if payload.client_customers:
        for item in payload.client_customers[:25]:
            _upsert_restored_customer(db, item)

    resolved_customer_id = payload.customer_id
    if payload.selected_customer_key and ":" in payload.selected_customer_key:
        plat, unorm = payload.selected_customer_key.split(":", 1)
        matched = db.scalar(
            select(Customer)
            .where(
                (Customer.platform == normalize_platform(plat))
                & (Customer.username_norm == normalize_username(unorm))
            )
            .limit(1)
        )
        if matched is not None:
            resolved_customer_id = matched.id

    settings = _get_settings_dict(db)
    res = answer_assistant_query(
        db=db,
        message=payload.message,
        customer_id=resolved_customer_id,
        tone=payload.tone,
        settings=settings,
        history=[h.model_dump() for h in payload.history],
    )
    return AssistantResponseOut(
        reply=res["reply"],
        engine=res["engine"],
        suggested_dm=res.get("suggested_dm"),
        actions=[AssistantAction(**a) for a in res.get("actions", [])],
    )


@app.get("/api/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db)):
    ensure_defaults(db)
    prods = db.scalars(select(Product).order_by(Product.id.asc())).all()
    return [
        ProductOut(
            id=p.id,
            name=p.name,
            category=p.category,
            price=p.price,
            pitch=p.pitch,
            keywords=_json_list(p.keywords_json),
            product_url=p.product_url,
            active=p.active,
            created_at=_utc_dt(p.created_at) or datetime.now(timezone.utc),
        )
        for p in prods
    ]


@app.post("/api/products/load-herbalife")
def load_herbalife_catalog(db: Session = Depends(get_db)):
    """Idempotently load all 15 Herbalife India products while preserving user custom products."""
    prods, added = seed_missing_herbalife_products(db, remove_untouched_legacy=False)
    return {
        "added_count": added,
        "products": [
            ProductOut(
                id=p.id,
                name=p.name,
                category=p.category,
                price=p.price,
                pitch=p.pitch,
                keywords=_json_list(p.keywords_json),
                product_url=p.product_url,
                active=p.active,
                created_at=_utc_dt(p.created_at) or datetime.now(timezone.utc),
            )
            for p in prods
        ],
    }


@app.post("/api/products", response_model=ProductOut)
def create_product(payload: ProductIn, db: Session = Depends(get_db)):
    prod = Product(
        name=payload.name.strip(),
        category=payload.category.strip(),
        price=payload.price,
        pitch=payload.pitch.strip(),
        keywords_json=json.dumps(payload.keywords),
        product_url=payload.product_url.strip(),
        active=payload.active,
    )
    db.add(prod)
    db.commit()
    db.refresh(prod)
    return ProductOut(
        id=prod.id,
        name=prod.name,
        category=prod.category,
        price=prod.price,
        pitch=prod.pitch,
        keywords=_json_list(prod.keywords_json),
        product_url=prod.product_url,
        active=prod.active,
        created_at=_utc_dt(prod.created_at) or datetime.now(timezone.utc),
    )


@app.put("/api/products/{product_id}", response_model=ProductOut)
@app.patch("/api/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, payload: ProductIn, db: Session = Depends(get_db)):
    prod = db.get(Product, product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    prod.name = payload.name.strip()
    prod.category = payload.category.strip()
    prod.price = payload.price
    prod.pitch = payload.pitch.strip()
    prod.keywords_json = json.dumps(payload.keywords)
    prod.product_url = payload.product_url.strip()
    prod.active = payload.active
    db.commit()
    db.refresh(prod)
    return ProductOut(
        id=prod.id,
        name=prod.name,
        category=prod.category,
        price=prod.price,
        pitch=prod.pitch,
        keywords=_json_list(prod.keywords_json),
        product_url=prod.product_url,
        active=prod.active,
        created_at=_utc_dt(prod.created_at) or datetime.now(timezone.utc),
    )


@app.delete("/api/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    prod = db.get(Product, product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(prod)
    db.commit()
    return {"deleted": True}


@app.get("/api/settings", response_model=SettingsPayload)
def get_settings(db: Session = Depends(get_db)):
    return SettingsPayload(**_get_settings_dict(db))


@app.put("/api/settings", response_model=SettingsPayload)
def save_settings(payload: SettingsPayload, db: Session = Depends(get_db)):
    row = db.get(AppSetting, "app_config")
    data = payload.model_dump()
    if row is None:
        row = AppSetting(key="app_config", value_json=json.dumps(data))
        db.add(row)
    else:
        row.value_json = json.dumps(data)
    db.commit()
    return SettingsPayload(**data)


@app.get("/api/export/csv")
def export_customers_csv(db: Session = Depends(get_db)):
    rows = db.scalars(select(Customer).order_by(Customer.created_at.desc())).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "platform",
            "username",
            "display_name",
            "status",
            "intent_score",
            "fitness_goal",
            "recommended_product",
            "deal_value",
            "email",
            "phone",
            "dm_url",
            "post_url",
            "call_scheduled_at",
            "notes",
            "post_text",
            "created_at",
        ]
    )
    for c in rows:
        writer.writerow(
            [
                c.id,
                c.platform,
                c.username,
                c.display_name,
                c.status,
                c.intent_score,
                c.fitness_goal,
                c.recommended_product,
                c.deal_value,
                c.email,
                c.phone,
                c.dm_url,
                c.post_url,
                c.call_scheduled_at.isoformat() if c.call_scheduled_at else "",
                c.notes,
                c.post_text,
                c.created_at.isoformat(),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="stridedesk-customers.csv"'},
    )


@app.get("/api/export/json")
def export_full_json(db: Session = Depends(get_db)):
    customers = db.scalars(
        select(Customer).options(selectinload(Customer.activities)).order_by(Customer.id.asc())
    ).all()
    events = db.scalars(select(CalendarEvent).order_by(CalendarEvent.id.asc())).all()
    seen_posts = db.scalars(select(SeenPost)).all()
    seen_users = db.scalars(select(SeenUser)).all()
    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "customers": [_serialize_customer(c).model_dump(mode="json") for c in customers],
        "calendar_events_count": len(events),
        "seen_posts_count": len(seen_posts),
        "seen_users_count": len(seen_users),
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="stridedesk-backup.json"'},
    )


# Serve built frontend SPA when available
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    if full_path and FRONTEND_DIST.exists():
        dist_root = FRONTEND_DIST.resolve()
        candidate = (dist_root / full_path).resolve()
        if dist_root in candidate.parents and candidate.is_file():
            cache_header = (
                "public, max-age=31536000, immutable"
                if full_path.startswith("assets/")
                else "public, max-age=300"
            )
            return FileResponse(candidate, headers={"Cache-Control": cache_header})
    if full_path.startswith("assets/") or Path(full_path).suffix in {
        ".js", ".mjs", ".css", ".map", ".svg", ".png", ".jpg", ".ico", ".woff2"
    }:
        raise HTTPException(status_code=404, detail="Static asset not found")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(index_file, headers={"Cache-Control": "no-store, max-age=0"})
    return {
        "message": "StrideDesk API is running. Build frontend with `npm run build` in frontend/ or run Vite dev server."
    }
