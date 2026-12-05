"""Tests for South India geo-fencing, brand-agnostic catalog, UTC/IST timestamps, Smart Brain, and Objection Buster."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from backend.firebase_store import FirebaseUser, open_firestore_session
from backend.intelligence import analyze_lead, detect_south_india_location
from backend.scraper import (
    _clean_keyword_terms,
    _is_within_age_limit,
    _parse_any_datetime,
    ingest_candidates,
)


def test_south_india_geo_detection_and_outside_exclusion():
    tn = detect_south_india_location("Vanakkam, Anna Nagar Chennai — bloated stomach relief needed?")
    assert tn["is_south_india"] is True
    assert tn["state"] == "Tamil Nadu"
    assert tn["city"] == "Chennai"

    ka = detect_south_india_location("Maga tired at 4pm in Whitefield Bangalore, want healthy energy drink")
    assert ka["is_south_india"] is True
    assert ka["state"] == "Karnataka"
    assert ka["city"] == "Bengaluru"

    kl = detect_south_india_location("Chechi wedding in Kochi next month, need marine collagen skin glow")
    assert kl["is_south_india"] is True
    assert kl["state"] == "Kerala"
    assert kl["city"] == "Kochi"

    ap = detect_south_india_location("Garu any herbal joint care near Vijayawada or Vizag?")
    assert ap["is_south_india"] is True
    assert ap["state"] == "Andhra Pradesh"

    outside = detect_south_india_location("Looking for weight loss shake suggestions in Gurgaon / South Delhi")
    assert outside["is_south_india"] is False
    assert outside["is_excluded_outside"] is True


def test_starter_catalog_and_non_whey_query_matching(client):
    # New users start with 0 products so first-login onboarding prompts them to add 3+ items
    prods = client.get("/api/products").json()
    assert prods == []

    res = client.post("/api/products/load-starter")
    assert res.status_code == 200
    loaded = res.json()["products"]
    assert len(loaded) >= 10
    names = " | ".join(p["name"] for p in loaded)
    assert "Herbalife" not in names
    assert "Daily Meal & Nutrition Shake" in names
    assert "Marine Collagen Skin & Hair Booster" in names

    # Verify custom non-whey queries stay scoped to what user picked (no whey fallback injection)
    cleaned = _clean_keyword_terms(["skin booster", "collagen"])
    assert cleaned == ["skin booster", "collagen"]
    assert all("whey" not in t.lower() for t in cleaned)

    a = analyze_lead(
        username="meera_kochi",
        display_name="Meera Nair",
        post_text="Bridal skincare prep in Kochi next month—need glowing skin marine collagen under ₹4500!",
        target_keywords=["skin glow", "collagen"],
        products=[],
        post_created_at=datetime.now(timezone.utc) - timedelta(minutes=30),
    )
    assert a["region_state"] == "Kerala"
    assert a["region_city"] == "Kochi"
    assert a["life_event"] == "Bridal / Wedding Prep"
    assert a["warmup_comment"]


def test_utc_timestamps_freshness_and_live_geo_gate(client, test_db_path):
    from sqlalchemy.orm import sessionmaker
    from backend.database import Base, make_engine
    from backend.seed import ensure_defaults

    old_dt = datetime.now(timezone.utc) - timedelta(days=20)
    fresh_dt = datetime.now(timezone.utc) - timedelta(hours=2)
    assert not _is_within_age_limit(old_dt, max_age_days=14)
    assert _is_within_age_limit(fresh_dt, max_age_days=14)

    parsed_rel = _parse_any_datetime("3 hours ago")
    assert parsed_rel is not None
    assert parsed_rel.tzinfo is not None

    eng = make_engine(test_db_path)
    Base.metadata.create_all(bind=eng)
    LocalSess = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    with LocalSess() as db_session:
        ensure_defaults(db_session)
        # Live ingest filters out Delhi & stale 30-day-old posts while allowing fresh Chennai lead
        _, inserted = ingest_candidates(
            db=db_session,
            candidates=[
                {
                    "platform": "reddit",
                    "username": "delhi_buyer",
                    "display_name": "Delhi User",
                    "post_text": "Looking for Formula 1 weight loss shake in South Delhi?",
                    "external_post_id": "del_1",
                    "post_created_at": fresh_dt.isoformat(),
                },
                {
                    "platform": "reddit",
                    "username": "old_chennai",
                    "display_name": "Old Chennai",
                    "post_text": "Looking for Afresh energy drink in Chennai Tamil Nadu?",
                    "external_post_id": "old_1",
                    "post_created_at": (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(),
                },
                {
                    "platform": "reddit",
                    "username": "fresh_chennai",
                    "display_name": "Karthika S",
                    "post_text": "Anna Nagar Chennai — anyone tried Afresh for 3pm tiredness and weight loss?",
                    "external_post_id": "fresh_1",
                    "post_created_at": fresh_dt.isoformat(),
                },
            ],
            mode="live",
            platforms=["reddit"],
            keywords=["afresh", "weight loss"],
            min_intent_score=25,
            south_india_only=True,
            max_age_days=14,
        )
        assert [c.username for c in inserted] == ["fresh_chennai"]
    eng.dispose()

    res = client.post("/api/scrape/sample").json()
    cust = res["inserted_customers"][0]
    assert cust["post_created_at"].endswith("Z") or "+00:00" in cust["post_created_at"]
    assert cust["created_at"].endswith("Z") or "+00:00" in cust["created_at"]
    assert cust["region_state"] in {"Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"}


def test_smart_brain_followup_objection_and_day21_refill(client):
    client.post("/api/scrape/sample")
    custs = client.get("/api/customers").json()
    cid = custs[0]["id"]

    b1 = client.get("/api/brain").json()
    assert b1["summary_counts"]["fresh_to_dm"] >= 1
    assert len(b1["golden_window_leads"]) >= 1

    dm = client.post(f"/api/customers/{cid}/dm-opened?move_to_pending=true").json()
    assert dm["customer"]["followup_stage"] == 1
    assert dm["customer"]["followup_due_at"] is not None

    price_obj = client.post(
        f"/api/customers/{cid}/objection-reply",
        json={"reply_text": "It looks too expensive for my budget", "tone": "friendly"},
    )
    assert price_obj.status_code == 200
    assert "Price" in price_obj.json()["detected_objection"]
    assert "/day" in price_obj.json()["suggested_reply"]

    safety_obj = client.post(
        f"/api/customers/{cid}/objection-reply",
        json={"reply_text": "Is this safe? Any side effects?", "tone": "friendly"},
    )
    assert safety_obj.status_code == 200
    assert "Safety" in safety_obj.json()["detected_objection"]
    assert "Herbalife" not in safety_obj.json()["suggested_reply"]

    fu = client.post(f"/api/customers/{cid}/record-followup").json()
    assert fu["followup_stage"] == 2
    assert fu["dm_sent_count"] == 2

    bought = client.patch(f"/api/customers/{cid}", json={"status": "success"}).json()
    assert bought["refill_due_at"] is not None
    events = client.get("/api/calendar/events").json()
    assert any("Refill" in ev["title"] for ev in events)


def test_untouched_firebase_persists_smart_meta_via_app_settings():
    user = FirebaseUser(uid="uid_si_test", email="maya@example.com", name="Maya", picture="", id_token="tok")
    empty = {
        "products": [],
        "customers": [],
        "calendar_events": [],
        "scrape_runs": [],
        "seen_posts": [],
        "seen_users": [],
        "app_settings": [],
    }
    captured = {}

    def _capture(_pid, _tok, before, after):
        captured["after"] = after

    with patch("backend.firebase_store._fetch_all_user_collections", return_value=empty):
        with patch("backend.firebase_store._commit_firestore_diff", side_effect=_capture):
            db, eng, flush_fn = open_firestore_session(user)
            try:
                ingest_candidates(
                    db=db,
                    candidates=[
                        {
                            "platform": "x",
                            "username": "priya_blr",
                            "display_name": "Priya",
                            "post_text": "Indiranagar Bangalore — looking for healthy belly fat & bloating nutrition?",
                            "external_post_id": "x_si_1",
                        }
                    ],
                    mode="live",
                    platforms=["x"],
                    keywords=["belly fat", "bloating"],
                    south_india_only=True,
                )
                flush_fn()
            finally:
                db.close()
                eng.dispose()

    assert any("app_settings/customer_smart_meta" in k for k in captured.get("after", {}))
