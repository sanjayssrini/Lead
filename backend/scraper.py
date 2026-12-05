"""Async South-India-focused social scout (Reddit, Instagram, X, Threads, Facebook)
with strict TN/KA/KL/AP geo-filtering, recency cutoffs, dynamic product query routing,
and permanent SQLite/Firestore deduplication."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from itertools import zip_longest
from typing import Any, Optional
from urllib.parse import quote, unquote, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.discovery_engine import (
    build_rag_fusion_queries,
    discover_social_candidates_async,
)
from backend.graph_crawler import (
    classify_subreddit_topic,
    extract_rm3_expansion_terms,
    extract_subreddit_interlinks,
    is_relevant_comment_buyer,
    load_graph_state,
    pick_next_prefixes,
    select_hop_subreddits,
    upsert_graph_discovery,
)
from backend.intelligence import (
    SOUTH_INDIA_STATES,
    STATE_LOCATION_SIGNALS,
    _word_hit,
    analyze_lead,
    customer_meta_key,
    detect_south_india_location,
    get_customer_smart_meta_map,
    is_non_buyer_or_seller,
    save_customer_smart_meta_map,
)
from backend.models import ActivityLog, AppSetting, Customer, Product, ScrapeRun, SeenPost, SeenUser

TWITTER_EPOCH_MS = 1288834974657

STATE_QUERY_ANCHORS: dict[str, list[str]] = {
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tamil Nadu"],
    "Karnataka": ["Bengaluru", "Bangalore", "Mysore", "Karnataka"],
    "Kerala": ["Kochi", "Trivandrum", "Calicut", "Kerala"],
    "Andhra Pradesh": ["Vizag", "Vijayawada", "Tirupati", "Andhra Pradesh"],
}

STATE_SUBREDDITS: dict[str, list[str]] = {
    "Tamil Nadu": ["Chennai", "TamilNadu", "coimbatore", "madurai"],
    "Karnataka": ["bangalore", "bengaluru", "karnataka", "mysore"],
    "Kerala": ["Kochi", "Kerala", "Trivandrum"],
    "Andhra Pradesh": ["andhra_pradesh", "Visakhapatnam", "vijayawada", "Ni_Bondha"],
}

INDIAN_WELLNESS_SUBREDDITS = [
    "Fitness_India",
    "IndianHaircare",
    "IndianSkincareAddicts",
    "PCOSIndia",
    "indianfitness",
    "TwoXIndia",
    "indiasocial",
]


def normalize_platform(platform: str) -> str:
    p = (platform or "").strip().lower()
    aliases = {
        "twitter": "x",
        "x.com": "x",
        "ig": "instagram",
        "insta": "instagram",
        "fb": "facebook",
        "li": "linkedin",
    }
    return aliases.get(p, p or "web")


def normalize_username(username: str) -> str:
    clean = (username or "").strip().lstrip("@").lower()
    clean = re.sub(r"\s+", "", clean)
    return clean


def normalize_subreddit(name: str) -> str:
    clean = (name or "").strip()
    clean = re.sub(r"^/?r/", "", clean, flags=re.I)
    clean = clean.strip("/ ")
    return re.sub(r"[^A-Za-z0-9_]", "", clean)


def canonicalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    clean_path = parsed.path.rstrip("/")
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), clean_path, "", "", ""))


def extract_x_snowflake_iso(status_id: str) -> str:
    """Decode exact UTC posting timestamp from a Twitter/X Snowflake status ID."""
    if not status_id or not status_id.isdigit():
        return ""
    try:
        sid = int(status_id)
        if sid < 1000000000000:
            return ""
        ts_ms = (sid >> 22) + TWITTER_EPOCH_MS
        dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
        # Reject impossible future timestamps beyond 1 day clock skew
        if dt > datetime.now(timezone.utc) + timedelta(days=1):
            return ""
        return dt.isoformat()
    except Exception:
        return ""


def _parse_any_datetime(raw: Any) -> Optional[datetime]:
    """Parse ISO strings, epoch seconds, relative ages ('3 hours ago'), or search dates into UTC datetime."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, (int, float)) and raw > 0:
        try:
            return datetime.fromtimestamp(float(raw), tz=timezone.utc)
        except Exception:
            return None

    text = str(raw).strip()
    if not text:
        return None
    if text.isdigit():
        return _parse_any_datetime(float(text))

    # Try ISO first
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    now = datetime.now(timezone.utc)
    if re.search(r"\bjust now\b|\btoday\b", text, re.I):
        return now
    if re.search(r"\byesterday\b", text, re.I):
        return now - timedelta(days=1)

    m_rel = re.search(
        r"\b(\d+)\s+(sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours|day|days|week|weeks|month|months)\s+ago\b",
        text,
        re.I,
    )
    if m_rel:
        qty = int(m_rel.group(1))
        unit = m_rel.group(2).lower()
        if "sec" in unit:
            return now - timedelta(seconds=qty)
        if "min" in unit:
            return now - timedelta(minutes=qty)
        if "hr" in unit or "hour" in unit:
            return now - timedelta(hours=qty)
        if "day" in unit:
            return now - timedelta(days=qty)
        if "week" in unit:
            return now - timedelta(weeks=qty)
        if "month" in unit:
            return now - timedelta(days=qty * 30)

    m_full = re.search(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2}),?\s+(20\d{2})\b",
        text,
        re.I,
    )
    if m_full:
        try:
            dt = datetime.strptime(f"{m_full.group(1)[:3]} {m_full.group(2)} {m_full.group(3)}", "%b %d %Y")
            return dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass

    m_short = re.search(
        r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(20\d{2})\b",
        text,
        re.I,
    )
    if m_short:
        try:
            dt = datetime.strptime(f"{m_short.group(2)[:3]} {m_short.group(1)} {m_short.group(3)}", "%b %d %Y")
            return dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass

    return None


def parse_snippet_datetime(text: str) -> str:
    dt = _parse_any_datetime(text)
    return dt.isoformat() if dt else ""


def _is_within_age_limit(dt: Optional[datetime], max_age_days: int = 14) -> bool:
    """Enforce freshness cutoff; reject posts older than max_age_days."""
    if max_age_days <= 0:
        return True
    if dt is None:
        return False
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - aware
    return age <= timedelta(days=max_age_days)


def _is_relevant_social_buyer_text(text: str, extra_terms: Optional[list[str]] = None) -> bool:
    """Reject buddy/real-estate/seller spam and detect genuine nutrition, wellness & symptom seekers."""
    if not text or len(text.strip()) < 18:
        return False
    if re.search(r"[\u0400-\u04ff\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text):
        return False
    low = f" {text.lower()} "
    if sum(1 for tok in (" yang ", " enak ", " bikin ", " itu ", " bgt ", " dong ") if tok in low) >= 1:
        return False
    if is_non_buyer_or_seller(text):
        return False
    article_or_shop_noise = (
        "persistent cough", "night sweats", "blood in sputum", "watch out for symptoms",
        "unexplained weight loss", "reduce breast size", "myntra", "zudio", "savana",
        "where do y'all shop", "tired of shopping", "bridal makeup", "sangeet",
        "bakery", "cook needed", "hair salon", "fuel", "petrol", "litre",
        "evil eye", "nuclear power", "health insurance", "irdai", "mess options",
        "plan a day", "bariatric", "meetup", "meetups", "food places", "restaurant",
        "little luxuries", "introducing ", "prp", "gfc", "exosome", "cerave",
        "moisturizing cream", "hair back restore", "dm to order", "book your",
        "save this", "send it to", "share this with", "follow for more",
        "hairtreatments", "haircaretips", "haircut", "groom", "hypothyroidism weight loss",
        "nandi hills", "late night drives", "heading solo", "procafe", "procafé", "café",
        "open box", "for sale", "selling ", "dm if interested",
        "chai talks", "story sharing", "anyone chai", "roleplay", "role play",
        "f4m", "m4f", "f4a", "m4a", "cuck", "hookup", "hook up", "3 couples",
        "respectful bull", "experienced bull", "judge the spa", "spa is worth",
    )
    if any(_word_hit(low, tok) for tok in article_or_shop_noise):
        return False
    if re.search(r"\[(f4m|m4f|m4a|f4a|r4r)\]", low):
        return False

    nutrition_cues = [
        "protein", "whey", "creatine", "supplement", "weight loss", "fat loss",
        "belly fat", "lose weight", "inch loss", "herbalife", "formula 1", "afresh",
        "aloe", "acidity", "bloating", "bloat", "constipation", "collagen",
        "skin booster", "skin glow", "dull skin", "hair fall", "hairfall", "hair loss",
        "hair thinning", "thinning", "hard water", "dandruff", "scalp",
        "joint pain", "knee pain", "cholesterol", "omega", "calcium",
        "vitamin d", "b12", "iron deficiency", "hemoglobin", "thyroid", "diabetes",
        "blood sugar", "pcod", "pcos", "postpartum", "energy", "fatigue",
        "feeling tired", "always tired", "tired all day", "very tired", "low energy",
        "weakness", "stamina", "quit chai", "chai cravings", "green tea", "herbal tea",
        "hydration", "electrolyte", "cramps",
        "dinoshake", "kids nutrition", "nutrition", "nutritionist", "dietitian",
        "dietician", "diet plan", "diet", "shake", "meal replacement", "gut health",
        "digestion", "acid reflux", "ibs", "metabolism", "glp-1", "immunity",
        "overweight", "obesity", "underweight", "weight gain", "muscle gain",
        "skincare", "skin care", "pigmentation", "calorie deficit",
        "adjustable bench", "dumbbell", "kettlebell", "treadmill",
    ]
    for et in extra_terms or []:
        tok = et.strip().lower()
        if len(tok) >= 3 and tok not in nutrition_cues and tok not in ("gym", "workout", "fitness"):
            nutrition_cues.append(tok)

    if not any(_word_hit(low, wc) for wc in nutrition_cues):
        return False

    buyer_cues = (
        "?", "suggest", "recommend", "looking for", "which ", "anyone ", "worth ",
        "should i", "need ", "help", "started", "switched from", "under ", "budget",
        "good ", "how to", "advice", "tried", "review",
        "please share", "amma", "parents", "for my mom", "for my mother",
        "considering", "struggling", "suffering", "unable to", "facing", "tips",
        "want to", "trying to", "remedy", "solution", "problem", "issue",
    )
    return any(bc in low for bc in buyer_cues)


def build_profile_url(platform: str, username: str, fallback: str = "") -> str:
    if fallback:
        return fallback
    handle = username.lstrip("@")
    plat = normalize_platform(platform)
    mapping = {
        "instagram": f"https://www.instagram.com/{handle}/",
        "x": f"https://x.com/{handle}",
        "reddit": f"https://www.reddit.com/user/{handle}",
        "facebook": f"https://www.facebook.com/{handle}",
        "threads": f"https://www.threads.com/@{handle}",
        "tiktok": f"https://www.tiktok.com/@{handle}",
        "linkedin": f"https://www.linkedin.com/in/{handle}/",
    }
    return mapping.get(plat, "")


def build_dm_url(
    platform: str,
    username: str,
    user_external_id: str = "",
    profile_url: str = "",
    post_url: str = "",
) -> str:
    """Build the best direct DM / Messaging destination URL for each supported platform."""
    plat = normalize_platform(platform)
    handle = username.lstrip("@")
    if plat == "instagram":
        if handle.startswith(("reel_", "post_", "ig_")):
            return post_url or profile_url
        return f"https://ig.me/m/{handle}"
    if plat == "facebook":
        if handle.startswith(("group_", "fb_", "page_")):
            return post_url or profile_url
        return f"https://m.me/{handle}"
    if plat == "reddit":
        return f"https://www.reddit.com/message/compose/?to={quote(handle)}"
    if plat == "x":
        if user_external_id and user_external_id.isdigit():
            return f"https://x.com/messages/compose?recipient_id={user_external_id}"
        return f"https://x.com/{handle}"
    if plat == "threads":
        return f"https://www.threads.com/@{handle}"
    if plat == "tiktok":
        return f"https://www.tiktok.com/@{handle}"
    if plat == "linkedin":
        return profile_url or f"https://www.linkedin.com/in/{handle}/"
    return profile_url or post_url


def _make_fallback_post_id(platform: str, username_norm: str, post_url: str, post_text: str) -> str:
    if post_url:
        return hashlib.sha256(canonicalize_url(post_url).encode("utf-8")).hexdigest()[:24]
    basis = f"{platform}:{username_norm}:{post_text.strip().lower()[:180]}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]


def ingest_candidates(
    db: Session,
    candidates: list[dict[str, Any]],
    mode: str,
    platforms: list[str],
    keywords: list[str],
    min_intent_score: int = 0,
    tone: str = "friendly",
    client_name: str = "Maya",
    extra_notes: str = "",
    max_insert: Optional[int] = None,
    known_external_keys: Optional[list[str]] = None,
    target_states: Optional[list[str]] = None,
    south_india_only: bool = False,
    max_age_days: int = 14,
) -> tuple[ScrapeRun, list[Customer]]:
    """
    Atomically deduplicate, geo-filter (South India), freshness-filter, score, and persist leads.
    Persists rich smart metadata inside AppSetting JSON so Firebase schema remains 100% unchanged.
    """
    known_key_set = {k.strip().lower() for k in (known_external_keys or []) if k and k.strip()}
    run = ScrapeRun(
        platforms_json=json.dumps(platforms),
        keywords_json=json.dumps(keywords),
        mode=mode,
        found_total=len(candidates),
        status="running",
        notes=extra_notes,
    )
    db.add(run)
    db.flush()

    products = db.scalars(select(Product).where(Product.active.is_(True))).all()
    meta_map = get_customer_smart_meta_map(db)
    inserted: list[Customer] = []
    skipped_post = 0
    skipped_user = 0
    skipped_low = 0

    for raw in candidates:
        if max_insert is not None and len(inserted) >= max_insert:
            break

        platform = normalize_platform(raw.get("platform", ""))
        username = (raw.get("username") or "").strip()
        username_norm = normalize_username(username)
        post_text = (raw.get("post_text") or "").strip()
        if not username_norm or not post_text:
            continue

        user_ext_id = (raw.get("user_external_id") or "").strip()
        post_url = (raw.get("post_url") or "").strip()
        canon_url = canonicalize_url(post_url)
        ext_post_id = (raw.get("external_post_id") or "").strip() or _make_fallback_post_id(
            platform, username_norm, post_url, post_text
        )

        if f"post:{platform}:{ext_post_id}".lower() in known_key_set or f"{platform}:{ext_post_id}".lower() in known_key_set:
            skipped_post += 1
            continue
        if f"user:{platform}:{username_norm}".lower() in known_key_set:
            skipped_user += 1
            continue

        post_filters = [(SeenPost.platform == platform) & (SeenPost.external_post_id == ext_post_id)]
        if canon_url:
            post_filters.append((SeenPost.platform == platform) & (SeenPost.post_url_canonical == canon_url))
        if db.scalar(select(SeenPost).where(or_(*post_filters)).limit(1)) is not None:
            skipped_post += 1
            continue

        user_filters = [(SeenUser.platform == platform) & (SeenUser.username_norm == username_norm)]
        if user_ext_id:
            user_filters.append((SeenUser.platform == platform) & (SeenUser.user_external_id == user_ext_id))
        if db.scalar(select(SeenUser).where(or_(*user_filters)).limit(1)) is not None:
            skipped_user += 1
            continue

        if db.scalar(
            select(Customer)
            .where((Customer.platform == platform) & (Customer.username_norm == username_norm))
            .limit(1)
        ) is not None:
            skipped_user += 1
            continue

        post_created_at = _parse_any_datetime(raw.get("post_created_at"))
        if post_created_at is None and platform == "x" and ext_post_id.isdigit():
            iso = extract_x_snowflake_iso(ext_post_id)
            if iso:
                post_created_at = _parse_any_datetime(iso)

        # In live scrape mode, reject clearly stale posts outside freshness window
        if mode == "live" and max_age_days > 0 and post_created_at is not None:
            if not _is_within_age_limit(post_created_at, max_age_days=max_age_days):
                skipped_low += 1
                continue

        display_name = (raw.get("display_name") or username.lstrip("@")).strip()
        extra_hint = str(raw.get("source_hint") or "").strip()
        source_hint = " ".join(part for part in (display_name, post_url, extra_hint) if part).strip()
        analysis = analyze_lead(
            username=username,
            display_name=display_name,
            post_text=post_text,
            target_keywords=keywords,
            products=products,
            tone=tone,
            client_name=client_name,
            post_created_at=post_created_at,
            source_hint=source_hint,
            target_states=target_states,
            query_verified_region=str(raw.get("query_verified_region") or ""),
        )

        # Strict South India geo-gate for live searches
        if mode == "live" and south_india_only:
            if analysis["is_excluded_outside"] or not analysis["is_south_india"]:
                skipped_low += 1
                continue

        if analysis["intent_score"] < min_intent_score:
            db.add(
                SeenPost(
                    platform=platform,
                    external_post_id=ext_post_id,
                    post_url_canonical=canon_url,
                    author_username_norm=username_norm,
                    scrape_run_id=run.id,
                )
            )
            skipped_low += 1
            continue

        profile_url = build_profile_url(platform, username, (raw.get("profile_url") or "").strip())
        dm_url = build_dm_url(
            platform=platform,
            username=username,
            user_external_id=user_ext_id,
            profile_url=profile_url,
            post_url=post_url,
        )

        customer = Customer(
            platform=platform,
            username=username.lstrip("@"),
            username_norm=username_norm,
            user_external_id=user_ext_id,
            display_name=display_name,
            avatar_url=(raw.get("avatar_url") or "").strip(),
            profile_url=profile_url,
            dm_url=dm_url,
            external_post_id=ext_post_id,
            post_url=post_url,
            post_text=post_text,
            post_created_at=post_created_at,
            matched_keywords_json=json.dumps(analysis["matched_keywords"]),
            source_mode=mode,
            intent_score=analysis["intent_score"],
            fitness_goal=analysis["fitness_goal"],
            recommended_product=analysis["recommended_product"],
            pain_points_json=json.dumps(analysis["pain_points"]),
            assistant_summary=analysis["assistant_summary"],
            drafted_dm=analysis["drafted_dm"],
            dm_tone=tone,
            status="new",
            deal_value=analysis["deal_value"],
        )

        try:
            with db.begin_nested():
                db.add(customer)
                db.flush()
                db.add(
                    SeenPost(
                        platform=platform,
                        external_post_id=ext_post_id,
                        post_url_canonical=canon_url,
                        author_username_norm=username_norm,
                        scrape_run_id=run.id,
                    )
                )
                db.add(
                    SeenUser(
                        platform=platform,
                        username_norm=username_norm,
                        user_external_id=user_ext_id,
                        scrape_run_id=run.id,
                    )
                )
                loc_tag = analysis["region_city"] or analysis["region_state"] or "South India"
                db.add(
                    ActivityLog(
                        customer_id=customer.id,
                        event_type="scraped",
                        summary=f"Captured from {platform.title()} ({loc_tag}) · {analysis['intent_score']}% match",
                    )
                )
                db.flush()

            meta_map[customer_meta_key(platform, username_norm)] = {
                "region_state": analysis["region_state"],
                "region_city": analysis["region_city"],
                "dialect_cues": analysis["dialect_cues"],
                "buyer_stage": analysis["buyer_stage"],
                "life_event": analysis["life_event"],
                "why_reasons": analysis["why_reasons"],
                "bundle_suggestion": analysis["bundle_suggestion"],
                "bundle_value": analysis["bundle_value"],
                "warmup_comment": analysis["warmup_comment"],
                "freshness_badge": analysis["freshness_badge"],
                "followup_stage": 0,
                "followup_due_at": None,
                "refill_due_at": None,
            }
            inserted.append(customer)
        except IntegrityError:
            skipped_user += 1

    save_customer_smart_meta_map(db, meta_map)
    run.inserted_new = len(inserted)
    run.skipped_duplicate_post = skipped_post
    run.skipped_duplicate_user = skipped_user
    run.skipped_low_relevance = skipped_low
    run.finished_at = datetime.now(timezone.utc)
    run.status = "completed"
    db.commit()
    return run, inserted


def _clean_keyword_terms(keywords: list[str]) -> list[str]:
    terms: list[str] = []
    for kw in keywords:
        cleaned = re.sub(r"[^A-Za-z0-9\s-]", "", str(kw)).strip()
        if cleaned and cleaned.lower() not in {t.lower() for t in terms}:
            terms.append(cleaned)
    return terms or ["weight loss nutrition", "herbalife", "energy skin glow"]


def _build_state_query_fragment(target_states: Optional[list[str]]) -> str:
    chosen = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_QUERY_ANCHORS]
    if not chosen:
        chosen = list(SOUTH_INDIA_STATES)
    anchors = []
    for st in chosen:
        anchors.extend(STATE_QUERY_ANCHORS[st][:2])
    return "(" + " OR ".join(anchors[:6]) + ")"


def _get_json_setting(db: Session, key: str) -> dict[str, Any]:
    row = db.get(AppSetting, key)
    if not row:
        return {}
    try:
        val = json.loads(row.value_json or "{}")
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


def _save_json_setting(db: Session, key: str, data: dict[str, Any]) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value_json=json.dumps(data)))
    else:
        row.value_json = json.dumps(data)
    db.flush()


_META_GRAPH_BASE = "https://graph.facebook.com/v22.0"
_THREADS_GRAPH_BASE = "https://graph.threads.net/v1.0"
_X_RECENT_SEARCH_URL = "https://api.x.com/2/tweets/search/recent"
_THREADS_LAUNCH_EPOCH = 1688540400


def _resolve_credential(setting_value: Any, *env_keys: str) -> str:
    """Resolve an API token/ID from user Settings first, then server environment variables."""
    val = str(setting_value or "").strip()
    if val:
        return val
    for env_key in env_keys:
        env_val = str(os.environ.get(env_key, "") or "").strip()
        if env_val:
            return env_val
    return ""


def _resolve_page_ids(setting_pages: Any, *env_keys: str) -> list[str]:
    """Normalize Facebook Page IDs or handles from settings and comma-separated env vars."""
    raw_items: list[str] = []
    if isinstance(setting_pages, list):
        raw_items.extend(str(p) for p in setting_pages)
    elif isinstance(setting_pages, str) and setting_pages.strip():
        raw_items.extend(setting_pages.split(","))
    for env_key in env_keys:
        env_val = str(os.environ.get(env_key, "") or "").strip()
        if env_val:
            raw_items.extend(env_val.split(","))
    cleaned: list[str] = []
    for item in raw_items:
        part = item.strip()
        if not part:
            continue
        if "facebook.com/" in part.lower():
            path_parts = [p for p in urlparse(part).path.split("/") if p]
            part = path_parts[0] if path_parts else ""
        part = part.lstrip("@").strip()
        if part and part not in cleaned:
            cleaned.append(part)
    return cleaned


def _format_meta_error(resp: httpx.Response, service_label: str) -> str:
    """Format an actionable error message from a Meta Graph / Threads API response."""
    detail = f"HTTP {resp.status_code}"
    try:
        err = (resp.json() or {}).get("error") or {}
        msg = str(err.get("message") or "").strip()
        code = err.get("code")
        subcode = err.get("error_subcode")
        code_str = f"code {code}" + (f".{subcode}" if subcode else "") if code else ""
        if code in (190, 102):
            hint = " (token expired or invalid — update in Settings)"
        elif code in (10, 200, 283):
            hint = " (requires Meta App Review permission for public content search)"
        else:
            hint = ""
        parts = [p for p in (code_str, msg) if p]
        if parts:
            return f"{service_label} error ({': '.join(parts)}){hint}"
    except Exception:
        pass
    return f"{service_label} returned {detail}"


def _format_x_error(resp: httpx.Response) -> str:
    """Format an actionable error message from an X API v2 response."""
    try:
        data = resp.json() or {}
        err_list = data.get("errors") or []
        detail = str(
            data.get("detail")
            or (err_list[0].get("message") if isinstance(err_list, list) and err_list and isinstance(err_list[0], dict) else "")
            or data.get("title")
            or ""
        ).strip()
        if resp.status_code == 401:
            return f"X API v2 HTTP 401: Invalid or expired Bearer Token ({detail or 'Unauthorized'})."
        if resp.status_code == 402:
            return f"X API v2 HTTP 402: Monthly X API tier/credit limit reached ({detail or 'Payment Required'})."
        if resp.status_code == 403:
            return f"X API v2 HTTP 403: App tier lacks Recent Search access ({detail or 'Forbidden'})."
        if resp.status_code == 429:
            return "X API v2 HTTP 429: Rate limit reached — wait a few minutes and retry."
        if detail:
            return f"X API v2 HTTP {resp.status_code}: {detail}"
    except Exception:
        pass
    return f"X API v2 returned HTTP {resp.status_code}."


def _build_x_v2_query(
    terms: list[str],
    target_states: Optional[list[str]],
    include_intent: bool = True,
) -> str:
    """Build an X API v2 recent search query strictly within the 512-character query cap."""
    chosen = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_QUERY_ANCHORS] or list(SOUTH_INDIA_STATES)
    anchors: list[str] = []
    for st in chosen:
        for city in STATE_QUERY_ANCHORS[st][:2]:
            qcity = f'"{city}"' if " " in city else city
            if qcity not in anchors:
                anchors.append(qcity)

    kw_tokens = [f'"{t}"' if " " in t else t for t in terms[:5]]
    intent_clause = '(recommend OR suggest OR "looking for" OR help OR review)' if include_intent else ""

    for kw_count in range(len(kw_tokens), 0, -1):
        for anc_count in range(min(6, len(anchors)), 1, -1):
            kw_part = f"({' OR '.join(kw_tokens[:kw_count])})"
            anc_part = f"({' OR '.join(anchors[:anc_count])})"
            parts = [kw_part, anc_part, "-is:retweet"]
            if intent_clause:
                parts.insert(1, intent_clause)
            candidate = " ".join(parts)
            if len(candidate) <= 512:
                return candidate
    return f"{kw_tokens[0]} {anchors[0]} -is:retweet"[:512]


def _derive_ig_hashtags(
    terms: list[str],
    target_states: Optional[list[str]],
    max_tags: int = 3,
) -> list[str]:
    """Derive high-yield Instagram hashtags without burning Meta's 30-hashtags/7-days quota."""
    tags: list[str] = []
    for kw in terms:
        compact = re.sub(r"[^a-zA-Z0-9]", "", kw.lower())
        if 3 <= len(compact) <= 24 and compact not in tags:
            tags.append(compact)
        for word in re.split(r"\s+", kw.lower()):
            clean_w = re.sub(r"[^a-z0-9]", "", word)
            if len(clean_w) >= 4 and clean_w not in tags:
                tags.append(clean_w)
    if "herbalifeindia" not in tags:
        tags.append("herbalifeindia")

    state_tag_map = {
        "Tamil Nadu": "chennaifitness",
        "Karnataka": "bangalorefitness",
        "Kerala": "kochifitness",
        "Andhra Pradesh": "vizagfitness",
    }
    chosen_states = [s for s in (target_states or SOUTH_INDIA_STATES) if s in state_tag_map] or list(SOUTH_INDIA_STATES)
    selected: list[str] = tags[: max(1, max_tags - 1)]
    city_tag = state_tag_map[chosen_states[0]]
    if city_tag not in selected:
        selected.append(city_tag)
    return selected[:max_tags]


async def _web_search_algos(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    query: str,
    offset_start: int = 1,
    freshness: str = "m",
) -> list[tuple[str, str, str]]:
    """Rate-controlled public search via Yahoo (with recency parameter) + DuckDuckGo fallback."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-IN,en;q=0.9",
    }

    async with sem:
        try:
            params: dict[str, Any] = {"p": query}
            if freshness in ("d", "w", "m"):
                params["btf"] = freshness
            if offset_start > 1:
                params["b"] = str(offset_start)
            r = await client.get(
                "https://search.yahoo.com/search",
                params=params,
                headers=headers,
                follow_redirects=True,
                timeout=5.0,
            )
            if r.status_code == 200 and len(r.text) > 5000:
                soup = BeautifulSoup(r.text, "html.parser")
                results: list[tuple[str, str, str]] = []
                for comp in soup.select("div.algo, div.relsrch"):
                    a = comp.select_one("h3 a, a")
                    sn = comp.select_one("div.compText, div.Text, p")
                    if not a:
                        continue
                    href = a.get("href") or ""
                    m_ru = re.search(r"/RU=([^/]+)/", href)
                    real = unquote(m_ru.group(1)) if m_ru else href
                    title = a.get_text(" ", strip=True)
                    snippet = sn.get_text(" ", strip=True) if sn else ""
                    results.append((real, title, snippet))
                if results:
                    await asyncio.sleep(0.1)
                    return results
        except Exception:
            pass

        try:
            df_val = "m" if freshness in ("w", "m") else "w"
            rd = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query, "df": df_val},
                headers=headers,
                timeout=5.0,
            )
            if rd.status_code == 200:
                dsoup = BeautifulSoup(rd.text, "html.parser")
                ddg_results: list[tuple[str, str, str]] = []
                for res in dsoup.select(".result"):
                    a = res.select_one("a.result__a")
                    sn = res.select_one(".result__snippet")
                    if a:
                        ddg_results.append(
                            (
                                (a.get("href") or "").strip(),
                                a.get_text(" ", strip=True),
                                sn.get_text(" ", strip=True) if sn else "",
                            )
                        )
                if ddg_results:
                    return ddg_results
        except Exception:
            pass

    return []


async def _scrape_reddit_async(
    db: Session,
    keywords: list[str],
    limit: int,
    client_id: str = "",
    client_secret: str = "",
    target_states: Optional[list[str]] = None,
    custom_subreddits: Optional[list[str]] = None,
    search_all: bool = True,
    max_age_days: int = 14,
    search_sem: Optional[asyncio.Semaphore] = None,
    page_cursors: Optional[dict[str, int]] = None,
    graph_state: Optional[dict[str, Any]] = None,
    south_authors: Optional[dict[str, str]] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Fetch fresh Reddit buyer leads via OAuth (if set) or 3-Hop Interlinked Graph Crawl (Focused Crawl + PageRank + RM3)."""
    chosen_states = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_SUBREDDITS] or list(SOUTH_INDIA_STATES)
    state_subs: list[str] = []
    for idx in (0, 1, 2):
        for st in chosen_states:
            if idx < len(STATE_SUBREDDITS[st]):
                state_subs.append(STATE_SUBREDDITS[st][idx])

    city_subs: list[str] = []
    for raw_sub in list(state_subs) + list(custom_subreddits or []):
        cleaned = normalize_subreddit(raw_sub)
        if cleaned and cleaned.lower() not in {s.lower() for s in city_subs}:
            city_subs.append(cleaned)

    terms = _clean_keyword_terms(keywords)
    after_epoch = int((datetime.now(timezone.utc) - timedelta(days=max_age_days)).timestamp())
    known_post_ids = set(db.scalars(select(SeenPost.external_post_id).where(SeenPost.platform == "reddit")).all())
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    arctic_sem = asyncio.Semaphore(3)
    graph = graph_state if graph_state is not None else load_graph_state(None)
    author_geo = south_authors if south_authors is not None else {}
    for cs in custom_subreddits or []:
        c_sub = normalize_subreddit(cs)
        if c_sub:
            upsert_graph_discovery(graph, c_sub, prior_boost=2.5)

    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            headers={"User-Agent": "StrideDesk-SouthIndia-Scout/3.1"},
        ) as client:
            if client_id and client_secret:
                oauth_headers = {"User-Agent": "python:stridedesk:v3.1 (by /u/stridedesk_app)"}
                query = " OR ".join(terms[:4])
                auth_r = await client.post(
                    "https://www.reddit.com/api/v1/access_token",
                    auth=(client_id, client_secret),
                    data={"grant_type": "client_credentials"},
                    headers=oauth_headers,
                )
                if auth_r.status_code == 200:
                    token = auth_r.json().get("access_token")
                    oauth_headers["Authorization"] = f"Bearer {token}"
                    target_url = f"https://oauth.reddit.com/r/{'+'.join(city_subs[:8])}/search.json"
                    r = await client.get(
                        target_url,
                        headers=oauth_headers,
                        params={"q": query, "sort": "new", "t": "month", "restrict_sr": "on", "limit": min(25, limit * 2)},
                    )
                    if r.status_code == 200:
                        for child in r.json().get("data", {}).get("children", []):
                            d = child.get("data") or {}
                            author = d.get("author") or ""
                            pid = str(d.get("id") or "")
                            utc = float(d.get("created_utc") or 0)
                            if not author or author in ("[deleted]", "AutoModerator") or pid in seen_ids or utc < after_epoch:
                                continue
                            seen_ids.add(pid)
                            title = (d.get("title") or "").strip()
                            body = (d.get("selftext") or "").strip()
                            text = f"{title}\n{body}".strip() if body else title
                            if not _is_relevant_social_buyer_text(text, terms):
                                continue
                            permalink = d.get("permalink") or ""
                            items.append(
                                {
                                    "platform": "reddit",
                                    "username": author,
                                    "display_name": f"u/{author} (r/{d.get('subreddit', 'reddit')})",
                                    "profile_url": f"https://www.reddit.com/user/{author}",
                                    "external_post_id": pid,
                                    "post_url": f"https://www.reddit.com{permalink}" if permalink else "",
                                    "post_text": text,
                                    "post_created_at": utc,
                                }
                            )
                        return items, f"Reddit OAuth (South India): {len(items)} fresh posts"

            def _extract_arctic_rows(
                raw_rows: list[dict[str, Any]],
                fallback_sub: str,
                inherit_author_geo: bool = False,
            ) -> list[dict[str, Any]]:
                parsed_out: list[dict[str, Any]] = []
                for d in raw_rows:
                    if d.get("over_18"):
                        continue
                    author = str(d.get("author") or "").strip()
                    pid = str(d.get("id") or "").strip()
                    utc = float(d.get("created_utc") or 0)
                    if not author or author in ("[deleted]", "AutoModerator") or "modteam" in author.lower():
                        continue
                    if not pid or pid in known_post_ids or (utc and utc < after_epoch):
                        continue
                    title = str(d.get("title") or "").strip()
                    body = str(d.get("selftext") or d.get("body") or "").strip()
                    if body in ("[removed]", "[deleted]"):
                        body = ""
                    text = f"{title}\n{body}".strip() if body else title
                    if not _is_relevant_social_buyer_text(text, terms):
                        continue
                    sub_label = str(d.get("subreddit") or fallback_sub)
                    permalink = str(d.get("permalink") or f"/r/{sub_label}/comments/{pid}/")
                    q_region = author_geo.get(author, "") if inherit_author_geo else ""
                    parsed_out.append(
                        {
                            "platform": "reddit",
                            "username": author,
                            "display_name": f"u/{author} (r/{sub_label})",
                            "profile_url": f"https://www.reddit.com/user/{author}",
                            "external_post_id": pid,
                            "post_url": f"https://www.reddit.com{permalink}",
                            "post_text": text,
                            "post_created_at": utc if utc else None,
                            "query_verified_region": q_region,
                        }
                    )
                return parsed_out

            async def _fetch_arctic_json(url: str, params: dict[str, Any]) -> list[dict[str, Any]]:
                for attempt in range(3):
                    async with arctic_sem:
                        try:
                            resp = await client.get(url, params=params, follow_redirects=True)
                            await asyncio.sleep(0.11)
                            if resp.status_code == 200:
                                return (resp.json() or {}).get("data") or []
                            if resp.status_code == 422 and attempt < 2:
                                await asyncio.sleep(0.55 * (attempt + 1))
                                continue
                            return []
                        except Exception:
                            return []
                return []

            async def _fetch_arctic_pages(sub: str, pages: int = 1, page_limit: int = 100) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
                raw_collected: list[dict[str, Any]] = []
                now_ts = int(datetime.now(timezone.utc).timestamp())
                saved_cursor = int((page_cursors or {}).get(sub.lower(), 0) or 0)
                has_saved = (after_epoch + 3600) < saved_cursor < now_ts
                before_ts = now_ts
                for pg_idx in range(pages):
                    if pg_idx == 1 and has_saved and saved_cursor < before_ts:
                        before_ts = saved_cursor
                    rows = await _fetch_arctic_json(
                        "https://arctic-shift.photon-reddit.com/api/posts/search",
                        {"subreddit": sub, "after": after_epoch, "before": before_ts, "sort": "desc", "limit": page_limit},
                    )
                    if not rows:
                        if page_cursors is not None and has_saved and pg_idx >= 1:
                            page_cursors.pop(sub.lower(), None)
                        break
                    raw_collected.extend(rows)
                    oldest = min(int(r.get("created_utc") or before_ts) for r in rows)
                    if oldest >= before_ts or oldest <= after_epoch + 1800:
                        if page_cursors is not None and (pg_idx >= 1 or not has_saved):
                            page_cursors.pop(sub.lower(), None)
                        break
                    before_ts = oldest
                    if page_cursors is not None:
                        page_cursors[sub.lower()] = before_ts
                return sub, raw_collected, _extract_arctic_rows(raw_collected, sub, inherit_author_geo=True)

            # HOP 1: Select top Topic-Sensitive PageRank hubs (primary city + top graph subs)
            hop1_subs = select_hop_subreddits(
                graph,
                target_terms=terms,
                target_states=chosen_states,
                limit=8,
                allow_seed_first=True,
            )
            for c_sub in city_subs[:4]:
                if c_sub.lower() not in {s.lower() for s in hop1_subs}:
                    hop1_subs.insert(0, c_sub)
            hop1_subs = hop1_subs[:8]
            crawled_lower: set[str] = {s.lower() for s in hop1_subs}

            deep_city = {"chennai": 2, "bangalore": 3, "kochi": 2, "kerala": 2, "fittamil": 2, "indianhaircare": 2, "fitness_india": 2}
            hop1_results = await asyncio.gather(
                *(_fetch_arctic_pages(sub, pages=deep_city.get(sub.lower(), 1), page_limit=100) for sub in hop1_subs),
                return_exceptions=True,
            )

            hop1_raw_posts: list[dict[str, Any]] = []
            south_seed_threads: list[tuple[dict[str, Any], str]] = []
            for res in hop1_results:
                if not isinstance(res, tuple):
                    continue
                sub_name, raw_rows, buyer_items = res
                hop1_raw_posts.extend(raw_rows)
                node_meta = graph["nodes"].get(sub_name.lower())
                if node_meta is not None:
                    node_meta["visits"] = int(node_meta.get("visits", 0) or 0) + 1

                sub_south_yield = 0
                raw_by_id = {str(r.get("id") or ""): r for r in raw_rows}
                for it in buyer_items:
                    if it["external_post_id"] not in seen_ids:
                        seen_ids.add(it["external_post_id"])
                        items.append(it)
                    geo = detect_south_india_location(
                        it["post_text"],
                        source_hint=it["display_name"],
                        target_states=chosen_states,
                    )
                    inferred_state = geo["state"] if geo["is_south_india"] else it.get("query_verified_region", "")
                    if inferred_state and not geo["is_excluded_outside"]:
                        sub_south_yield += 1
                        au = str(it.get("username") or "").strip()
                        if au and au not in ("[deleted]", "AutoModerator"):
                            author_geo[au] = inferred_state
                        orig_raw = raw_by_id.get(it["external_post_id"])
                        if orig_raw is not None:
                            south_seed_threads.append((orig_raw, inferred_state))
                if node_meta is not None and sub_south_yield > 0:
                    node_meta["yields"] = int(node_meta.get("yields", 0) or 0) + sub_south_yield

            # Extract inline r/... mentions & crossposts to interlink the graph
            edges1, _ = extract_subreddit_interlinks(hop1_raw_posts)
            for src_s, dst_s, ew in edges1:
                upsert_graph_discovery(graph, dst_s, prior_boost=0.8, source_sub=src_s, edge_weight=ew)

            # HOP 2 (Parallel): Dynamic Subreddit Prefix Search + Author Bipartite Walk + Thread-Comment Buyers
            if search_all:
                prefixes = pick_next_prefixes(graph, terms, chosen_states, count=2)
                walk_authors = [
                    au for au in dict.fromkeys(
                        [t_p.get("author", "") for t_p, _ in south_seed_threads] + list(author_geo.keys())
                    )
                    if au and au not in ("[deleted]", "AutoModerator")
                ][:4]
                seed_threads = south_seed_threads[:4]

                prefix_coros = [
                    _fetch_arctic_json("https://arctic-shift.photon-reddit.com/api/subreddits/search", {"subreddit_prefix": px, "limit": 20})
                    for px in prefixes
                ]
                author_coros = [
                    _fetch_arctic_json("https://arctic-shift.photon-reddit.com/api/posts/search", {"author": au, "after": after_epoch, "limit": 20})
                    for au in walk_authors
                ]
                comment_coros = [
                    _fetch_arctic_json("https://arctic-shift.photon-reddit.com/api/comments/search", {"link_id": str(tp.get("id")), "limit": 50})
                    for tp, _ in seed_threads
                ]

                pref_res, auth_res, comm_res = await asyncio.gather(
                    asyncio.gather(*prefix_coros, return_exceptions=True),
                    asyncio.gather(*author_coros, return_exceptions=True),
                    asyncio.gather(*comment_coros, return_exceptions=True),
                )

                for batch in pref_res:
                    if not isinstance(batch, list):
                        continue
                    for s_item in batch:
                        if s_item.get("over18"):
                            continue
                        dname = str(s_item.get("display_name") or "").strip()
                        stitle = str(s_item.get("title") or "").strip()
                        ok, prior = classify_subreddit_topic(dname, stitle, terms)
                        if ok:
                            upsert_graph_discovery(graph, dname, prior_boost=prior * 0.5, source_sub="Fitness_India", edge_weight=1.4)

                for au, batch in zip(walk_authors, auth_res):
                    if not isinstance(batch, list):
                        continue
                    au_state = author_geo.get(au, "")
                    for p in batch:
                        dsub = str(p.get("subreddit") or "").strip()
                        ok, _ = classify_subreddit_topic(dsub, str(p.get("title") or ""), terms)
                        if ok:
                            upsert_graph_discovery(graph, dsub, prior_boost=1.4, source_sub="Chennai", edge_weight=2.4, state_tag=au_state)
                    for it in _extract_arctic_rows(batch, "reddit", inherit_author_geo=True):
                        if au_state and not it.get("query_verified_region"):
                            it["query_verified_region"] = au_state
                        if it["external_post_id"] not in seen_ids:
                            seen_ids.add(it["external_post_id"])
                            items.append(it)

                for (parent_p, parent_state), batch in zip(seed_threads, comm_res):
                    if not isinstance(batch, list):
                        continue
                    c_edges, _ = extract_subreddit_interlinks(batch)
                    for src_s, dst_s, ew in c_edges:
                        upsert_graph_discovery(graph, dst_s, prior_boost=1.0, source_sub=src_s, edge_weight=ew)
                    op_auth = str(parent_p.get("author") or "")
                    parent_sub = str(parent_p.get("subreddit") or "reddit")
                    parent_id = str(parent_p.get("id") or "")
                    for cm in batch:
                        if cm.get("over_18"):
                            continue
                        ca = str(cm.get("author") or "").strip()
                        cid = str(cm.get("id") or "").strip()
                        utc = float(cm.get("created_utc") or 0)
                        cbody = str(cm.get("body") or "").strip()
                        if not ca or not cid or ca in ("[deleted]", "AutoModerator", op_auth) or "modteam" in ca.lower():
                            continue
                        if utc and utc < after_epoch:
                            continue
                        ext_cid = f"c_{cid}"
                        if ext_cid in known_post_ids or ext_cid in seen_ids:
                            continue
                        if not is_relevant_comment_buyer(cbody, terms):
                            continue
                        seen_ids.add(ext_cid)
                        permalink = str(cm.get("permalink") or f"/r/{parent_sub}/comments/{parent_id}/_/{cid}/")
                        items.append(
                            {
                                "platform": "reddit",
                                "username": ca,
                                "display_name": f"u/{ca} (r/{parent_sub} · thread)",
                                "profile_url": f"https://www.reddit.com/user/{ca}",
                                "external_post_id": ext_cid,
                                "post_url": f"https://www.reddit.com{permalink}",
                                "post_text": cbody,
                                "post_created_at": utc if utc else None,
                                "query_verified_region": parent_state,
                            }
                        )

                # HOP 3: Crawl top unvisited Topic-Sensitive PageRank interlinked subreddits!
                hop3_subs = select_hop_subreddits(
                    graph,
                    target_terms=terms,
                    target_states=chosen_states,
                    exclude_lower=crawled_lower,
                    limit=6,
                    allow_seed_first=False,
                )
                if hop3_subs:
                    hop3_results = await asyncio.gather(
                        *(_fetch_arctic_pages(sub, pages=1, page_limit=100) for sub in hop3_subs),
                        return_exceptions=True,
                    )
                    for res in hop3_results:
                        if not isinstance(res, tuple):
                            continue
                        sub_name, _, buyer_items = res
                        node_meta = graph["nodes"].get(sub_name.lower())
                        if node_meta is not None:
                            node_meta["visits"] = int(node_meta.get("visits", 0) or 0) + 1
                        s_yield = 0
                        for it in buyer_items:
                            if it["external_post_id"] not in seen_ids:
                                seen_ids.add(it["external_post_id"])
                                items.append(it)
                            geo = detect_south_india_location(
                                it["post_text"],
                                source_hint=it["display_name"],
                                target_states=chosen_states,
                            )
                            st = geo["state"] if geo["is_south_india"] else it.get("query_verified_region", "")
                            if st and not geo["is_excluded_outside"]:
                                s_yield += 1
                                au = str(it.get("username") or "").strip()
                                if au and au not in ("[deleted]", "AutoModerator"):
                                    author_geo[au] = st
                        if node_meta is not None and s_yield > 0:
                            node_meta["yields"] = int(node_meta.get("yields", 0) or 0) + s_yield
    except Exception as exc:
        return items, f"Reddit notice: {str(exc) or type(exc).__name__}"

    return items, f"Reddit (3-Hop Interlinked Graph <={max_age_days}d): {len(items)} buyer leads"


async def _discover_platform_via_framework(
    platform: str,
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
    search_sem: Optional[asyncio.Semaphore] = None,
) -> tuple[list[dict[str, Any]], str]:
    """Run RAG-Fusion + paced multi-engine search + Cormack/Clarke RRF + Scrapling enrichment."""
    terms = _clean_keyword_terms(keywords)
    chosen_states = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_QUERY_ANCHORS] or list(SOUTH_INDIA_STATES)
    queries = build_rag_fusion_queries(
        platform=platform,
        terms=terms,
        target_states=chosen_states,
        state_anchors=STATE_QUERY_ANCHORS,
        page_offset=page_offset,
    )
    timelimit = "d" if max_age_days <= 1 else ("w" if max_age_days <= 7 else "m")

    async def _fallback_fn(q_str: str) -> list[tuple[str, str, str]]:
        return await _web_search_algos(client, sem, q_str, offset_start=page_offset, freshness=timelimit)

    fused, engines = await discover_social_candidates_async(
        platform=platform,
        queries=queries,
        timelimit=timelimit,
        canonicalize_fn=canonicalize_url,
        fallback_search_fn=_fallback_fn,
        max_per_query=max(7, min(12, limit)),
        enrich_opengraph=(platform in ("instagram", "threads", "quora")),
        max_enrich=min(5, max(3, limit)),
        search_sem=search_sem,
        page_offset=page_offset,
        http_client=client,
        state_anchors=STATE_QUERY_ANCHORS,
    )

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    store_tokens = (
        "sups", "supplement", "nutrition", "store", "shop", "mart", "pharma", "official",
        "deals", "talks", "clinic", "coaching", "hospital", "aesthetic", "dermat", "studio",
        "salon", "academy", "wellness", "physio", "dietitian", "dietician", "bariatric",
        "surgeon", "bakery", "slimming", "lifeslimming", "drmohans", "institution",
    )
    ig_reserved = {"p", "reel", "reels", "explore", "popular", "accounts", "stories", "tv", "tags", "about", "directory"}
    fb_reserved = {"groups", "share", "watch", "marketplace", "events", "pages", "hashtag", "login", "help", "policies"}

    for cand in fused:
        real = str(cand.get("href") or "").strip()
        title = str(cand.get("title") or "").strip()
        body = str(cand.get("body") or "").strip()
        clean_text = body or title
        if not real or not clean_text:
            continue

        parsed = urlparse(real)
        parts = [p for p in parsed.path.split("/") if p]
        raw_date_hint = " ".join(
            x for x in (str(cand.get("enriched_date") or ""), body, str(cand.get("fallback_date_hint") or "")) if x
        )

        if platform == "reddit":
            m_red = re.search(r"reddit\.com/r/([A-Za-z0-9_]+)/comments/([A-Za-z0-9]+)/([^/]*)", real)
            if not m_red:
                continue
            sub_name, pid, slug = m_red.group(1), m_red.group(2), m_red.group(3)
            dt = _parse_any_datetime(raw_date_hint)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            combined_red = f"{title} {clean_text}"
            if not _is_relevant_social_buyer_text(combined_red, terms):
                continue
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            uname = f"r_{sub_name}_{pid}"
            items.append(
                {
                    "platform": "reddit",
                    "username": uname,
                    "display_name": f"r/{sub_name} · {slug.replace('_', ' ')[:36]}",
                    "profile_url": real,
                    "external_post_id": pid,
                    "post_url": real,
                    "post_text": combined_red,
                    "post_created_at": dt.isoformat() if dt else "",
                    "query_verified_region": str(cand.get("query_state") or ""),
                }
            )
        elif platform == "x":
            m = re.match(r"https?://(?:x|twitter)\.com/([A-Za-z0-9_]+)/status/(\d+)", real)
            if not m:
                continue
            handle, post_id = m.group(1), m.group(2)
            if handle.lower() in ("status", "i", "search", "home", "explore") or post_id in seen_ids:
                continue
            dt_iso = extract_x_snowflake_iso(post_id) or parse_snippet_datetime(raw_date_hint)
            dt = _parse_any_datetime(dt_iso)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            if not _is_relevant_social_buyer_text(clean_text, terms):
                continue
            seen_ids.add(post_id)
            display_name = title.split(" on X:", 1)[0].strip() if " on X:" in title else handle
            items.append(
                {
                    "platform": "x",
                    "username": handle,
                    "display_name": display_name or handle,
                    "profile_url": f"https://x.com/{handle}",
                    "external_post_id": post_id,
                    "post_url": f"https://x.com/{handle}/status/{post_id}",
                    "post_text": clean_text,
                    "post_created_at": dt_iso,
                    "query_verified_region": str(cand.get("query_state") or ""),
                }
            )
        elif platform == "instagram":
            if "instagram.com/" not in real.lower() or not parts or parts[0].lower() in ("popular", "explore", "accounts", "tags", "directory"):
                continue
            if not _is_relevant_social_buyer_text(clean_text, terms):
                continue
            dt = _parse_any_datetime(raw_date_hint)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            handle = str(cand.get("enriched_handle") or "").strip()
            post_id = ""
            if parts[0].lower() not in ig_reserved:
                handle = handle or parts[0]
                post_id = parts[2] if len(parts) >= 3 and parts[1].lower() in ("p", "reel", "reels") else handle
            else:
                post_id = parts[1] if len(parts) >= 2 else ""
                if not handle:
                    m_handle = (
                        re.search(r"-\s*([A-Za-z0-9._]{2,30})\s+on\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", clean_text)
                        or re.search(r"([A-Za-z0-9._]{3,30})\s+on\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", clean_text)
                        or re.search(r"comments?\s*-\s*([A-Za-z0-9._]{3,30})\s+on\s+", clean_text)
                        or re.search(r"\(@([A-Za-z0-9._]{2,30})\)", clean_text)
                        or re.search(r"@([A-Za-z0-9._]{3,30})", clean_text)
                    )
                    handle = m_handle.group(1) if m_handle else (f"post_{post_id}" if post_id else "")
            if not handle or not post_id or post_id in seen_ids:
                continue
            if any(tok in handle.lower() for tok in store_tokens):
                continue
            seen_ids.add(post_id)
            display = str(cand.get("enriched_display_name") or "").strip() or (handle if not handle.startswith("post_") else "Instagram User")
            items.append(
                {
                    "platform": "instagram",
                    "username": handle,
                    "display_name": display,
                    "profile_url": f"https://www.instagram.com/{handle}/" if not handle.startswith("post_") else real,
                    "external_post_id": f"ig_{post_id}",
                    "post_url": real,
                    "post_text": clean_text,
                    "post_created_at": dt.isoformat() if dt else "",
                    "query_verified_region": str(cand.get("query_state") or ""),
                }
            )
        elif platform == "threads":
            if "threads.com/" not in real.lower() and "threads.net/" not in real.lower():
                continue
            m = re.search(r"threads\.(?:com|net)/@([A-Za-z0-9._]+)(?:/post/([A-Za-z0-9_-]+))?", real)
            if not m:
                continue
            handle = str(cand.get("enriched_handle") or m.group(1)).strip()
            post_id = m.group(2) or handle
            if post_id in seen_ids or not _is_relevant_social_buyer_text(clean_text, terms):
                continue
            dt = _parse_any_datetime(raw_date_hint)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            seen_ids.add(post_id)
            display = str(cand.get("enriched_display_name") or "").strip() or handle
            items.append(
                {
                    "platform": "threads",
                    "username": handle,
                    "display_name": display,
                    "profile_url": f"https://www.threads.com/@{handle}",
                    "external_post_id": f"th_{post_id}",
                    "post_url": real,
                    "post_text": clean_text,
                    "post_created_at": dt.isoformat() if dt else "",
                    "query_verified_region": str(cand.get("query_state") or ""),
                }
            )
        elif platform == "facebook":
            if "facebook.com/" not in real.lower() or "business.facebook.com" in real.lower() or not parts:
                continue
            if not _is_relevant_social_buyer_text(clean_text, terms):
                continue
            dt = _parse_any_datetime(raw_date_hint)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            if parts[0].lower() == "groups" and len(parts) >= 2:
                handle = f"group_{parts[1]}"
                post_id = parts[3] if len(parts) >= 4 else parts[1]
                display = "Facebook Community Group"
            elif parts[0].lower() not in fb_reserved:
                handle = parts[0]
                post_id = parts[2] if len(parts) >= 3 and parts[1].lower() in ("posts", "videos") else handle
                display = handle
            else:
                continue
            if post_id in seen_ids or any(tok in handle.lower() for tok in store_tokens):
                continue
            seen_ids.add(post_id)
            items.append(
                {
                    "platform": "facebook",
                    "username": handle,
                    "display_name": display,
                    "profile_url": real,
                    "external_post_id": f"fb_{post_id}",
                    "post_url": real,
                    "post_text": clean_text,
                    "post_created_at": dt.isoformat() if dt else "",
                    "query_verified_region": str(cand.get("query_state") or ""),
                }
            )
        elif platform == "quora":
            if "quora.com/" not in real.lower() or not parts:
                continue
            first_seg = parts[0].lower()
            if first_seg in ("topic", "profile", "about", "contact", "spaces", "search", "login"):
                continue
            slug = parts[-1] if parts else ""
            if len(slug) < 6:
                continue
            if not _is_relevant_social_buyer_text(f"{title} {clean_text}", terms):
                continue
            dt = _parse_any_datetime(raw_date_hint)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            post_id = hashlib.sha1(canonicalize_url(real).encode("utf-8")).hexdigest()[:16]
            if post_id in seen_ids:
                continue
            seen_ids.add(post_id)
            clean_q = re.sub(r"\s*-\s*Quora\s*$", "", title or slug.replace("-", " "), flags=re.IGNORECASE).strip()
            items.append(
                {
                    "platform": "quora",
                    "username": f"quora_{post_id[:8]}",
                    "display_name": clean_q[:72] or "Quora Question",
                    "profile_url": real,
                    "external_post_id": f"qu_{post_id}",
                    "post_url": real,
                    "post_text": f"{clean_q} — {clean_text}" if clean_q and clean_q not in clean_text else clean_text,
                    "post_created_at": dt.isoformat() if dt else "",
                    "query_verified_region": str(cand.get("query_state") or ""),
                }
            )

    eng_tag = "+".join(engines) if engines else "RRF"
    enrich_tag = "+Scrapling" if platform in ("instagram", "threads", "quora") else ""
    return items, f"{platform.title()} ({eng_tag}+RRF{enrich_tag}): {len(items)} fresh leads"


async def _scrape_quora_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
    search_sem: Optional[asyncio.Semaphore] = None,
) -> tuple[list[dict[str, Any]], str]:
    return await _discover_platform_via_framework(
        "quora", client, sem, keywords, limit, target_states, page_offset, max_age_days, search_sem=search_sem
    )


async def _scrape_x_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    bearer_token: str,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
    strict_official: bool = False,
    search_sem: Optional[asyncio.Semaphore] = None,
) -> tuple[list[dict[str, Any]], str]:
    terms = _clean_keyword_terms(keywords)
    token = _resolve_credential(bearer_token, "X_BEARER_TOKEN", "TWITTER_BEARER_TOKEN")

    if token:
        bounded_days = min(max(1, max_age_days), 6)
        start_dt = datetime.now(timezone.utc) - (
            timedelta(days=6, hours=23) if max_age_days >= 7 else timedelta(days=bounded_days)
        )
        start_time_iso = start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        req_max = max(10, min(100, limit * 2))

        async def _query_x_v2(q_str: str) -> tuple[list[dict[str, Any]], Optional[str]]:
            r = await client.get(
                _X_RECENT_SEARCH_URL,
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "query": q_str,
                    "max_results": req_max,
                    "start_time": start_time_iso,
                    "tweet.fields": "created_at,author_id,lang,public_metrics",
                    "expansions": "author_id",
                    "user.fields": "username,name,profile_image_url,location,description",
                },
            )
            if r.status_code != 200:
                return [], _format_x_error(r)
            payload = r.json() or {}
            users = {u["id"]: u for u in payload.get("includes", {}).get("users", []) if "id" in u}
            parsed: list[dict[str, Any]] = []
            for tw in payload.get("data") or []:
                u = users.get(tw.get("author_id"), {})
                handle = str(u.get("username") or "").strip()
                if not handle:
                    continue
                user_loc = str(u.get("location") or "").strip()
                user_bio = str(u.get("description") or "").strip()
                parsed.append(
                    {
                        "platform": "x",
                        "username": handle,
                        "user_external_id": str(tw.get("author_id") or ""),
                        "display_name": str(u.get("name") or handle),
                        "avatar_url": str(u.get("profile_image_url") or ""),
                        "profile_url": f"https://x.com/{handle}",
                        "external_post_id": str(tw.get("id") or ""),
                        "post_url": f"https://x.com/{handle}/status/{tw.get('id')}",
                        "post_text": str(tw.get("text") or ""),
                        "post_created_at": str(tw.get("created_at") or ""),
                        "source_hint": f"{user_loc} {user_bio}".strip(),
                    }
                )
            return parsed, None

        try:
            q_intent = _build_x_v2_query(terms, target_states, include_intent=True)
            items, err = await _query_x_v2(q_intent)
            if err:
                if not strict_official:
                    fb_items, fb_msg = await _discover_platform_via_framework(
                        "x", client, sem, keywords, limit, target_states, page_offset, max_age_days, search_sem=search_sem
                    )
                    return fb_items, f"{err} -> fallback: {fb_msg}"
                return [], err
            if not items:
                q_broad = _build_x_v2_query(terms, target_states, include_intent=False)
                broad_items, err2 = await _query_x_v2(q_broad)
                if err2 and strict_official:
                    return [], err2
                items = [it for it in broad_items if _is_relevant_social_buyer_text(it["post_text"], terms)]
            return items, f"X (Official API v2 South India): {len(items)} posts"
        except Exception as exc:
            if strict_official:
                return [], f"X API v2 error: {exc}"

    if strict_official:
        return [], "X API v2 skipped: add X Bearer Token (Strict Official API mode)."

    return await _discover_platform_via_framework(
        "x", client, sem, keywords, limit, target_states, page_offset, max_age_days, search_sem=search_sem
    )


async def _scrape_instagram_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    instagram_token: str = "",
    instagram_user_id: str = "",
    apify_token: str = "",
    dataset_ids: Optional[list[str]] = None,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
    strict_official: bool = False,
    hashtag_cache: Optional[dict[str, str]] = None,
    search_sem: Optional[asyncio.Semaphore] = None,
) -> tuple[list[dict[str, Any]], str]:
    terms = _clean_keyword_terms(keywords)
    ig_token = _resolve_credential(
        instagram_token, "INSTAGRAM_ACCESS_TOKEN", "META_ACCESS_TOKEN", "FACEBOOK_ACCESS_TOKEN"
    )
    ig_uid = _resolve_credential(instagram_user_id, "INSTAGRAM_USER_ID")

    if ig_token and ig_uid:
        items: list[dict[str, Any]] = []
        seen_ig_ids: set[str] = set()
        tags = _derive_ig_hashtags(terms, target_states, max_tags=3)
        api_errors: list[str] = []
        cache = hashtag_cache if hashtag_cache is not None else {}

        try:
            for tag in tags:
                hid = cache.get(tag)
                if not hid:
                    hr = await client.get(
                        f"{_META_GRAPH_BASE}/ig_hashtag_search",
                        params={"user_id": ig_uid, "q": tag, "access_token": ig_token},
                    )
                    if hr.status_code != 200:
                        api_errors.append(_format_meta_error(hr, "Instagram Graph API"))
                        continue
                    rows_tag = (hr.json() or {}).get("data") or []
                    if not rows_tag:
                        continue
                    hid = str(rows_tag[0].get("id") or "")
                    if hid:
                        cache[tag] = hid

                if not hid:
                    continue

                mr = await client.get(
                    f"{_META_GRAPH_BASE}/{hid}/recent_media",
                    params={
                        "user_id": ig_uid,
                        "fields": "id,caption,media_type,media_url,permalink,timestamp",
                        "limit": min(50, max(20, limit * 2)),
                        "access_token": ig_token,
                    },
                )
                if mr.status_code != 200:
                    api_errors.append(_format_meta_error(mr, "Instagram Graph API"))
                    continue
                media_rows = list((mr.json() or {}).get("data") or [])
                if not media_rows and max_age_days > 1:
                    tm = await client.get(
                        f"{_META_GRAPH_BASE}/{hid}/top_media",
                        params={
                            "user_id": ig_uid,
                            "fields": "id,caption,media_type,media_url,permalink,timestamp",
                            "limit": min(25, max(10, limit)),
                            "access_token": ig_token,
                        },
                    )
                    if tm.status_code == 200:
                        media_rows.extend((tm.json() or {}).get("data") or [])

                for row in media_rows:
                    pid = str(row.get("id") or "").strip()
                    if not pid or pid in seen_ig_ids:
                        continue
                    cap = str(row.get("caption") or "").strip()
                    if not _is_relevant_social_buyer_text(cap, terms):
                        continue
                    dt = _parse_any_datetime(row.get("timestamp"))
                    if dt and not _is_within_age_limit(dt, max_age_days):
                        continue
                    seen_ig_ids.add(pid)
                    uname = str(row.get("username") or "").strip() or f"ig_{pid}"
                    permalink = str(row.get("permalink") or "").strip()
                    items.append(
                        {
                            "platform": "instagram",
                            "username": uname,
                            "display_name": uname if not uname.startswith("ig_") else f"Instagram Lead (#{tag})",
                            "profile_url": permalink or f"https://www.instagram.com/{uname}/",
                            "external_post_id": f"ig_{pid}",
                            "post_url": permalink,
                            "post_text": cap,
                            "post_created_at": str(row.get("timestamp") or ""),
                        }
                    )

            if api_errors and not items:
                return [], api_errors[0]
            return items, f"Instagram (Meta Graph API v22.0): {len(items)} hashtag posts"
        except Exception as exc:
            return [], f"Instagram Graph API error: {exc}"

    if strict_official:
        return [], "Instagram Graph API skipped: add Instagram Access Token & Business User ID (Strict Official API mode)."

    if apify_token and dataset_ids:
        rows, msg = await _scrape_apify_async(client, apify_token, dataset_ids, limit, filter_platform="instagram")
        if rows:
            return rows, msg

    return await _discover_platform_via_framework(
        "instagram", client, sem, keywords, limit, target_states, page_offset, max_age_days, search_sem=search_sem
    )


async def _scrape_threads_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    threads_token: str = "",
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
    strict_official: bool = False,
    search_sem: Optional[asyncio.Semaphore] = None,
) -> tuple[list[dict[str, Any]], str]:
    terms = _clean_keyword_terms(keywords)
    token = _resolve_credential(threads_token, "THREADS_ACCESS_TOKEN")

    if token:
        chosen_states = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_QUERY_ANCHORS] or list(SOUTH_INDIA_STATES)
        primary_city = STATE_QUERY_ANCHORS[chosen_states[0]][0]
        threads_queries = [terms[0]]
        if len(terms) > 1:
            threads_queries.append(terms[1])
        else:
            threads_queries.append(f"{terms[0]} {primary_city}")

        now_utc = datetime.now(timezone.utc)
        since_epoch = max(int((now_utc - timedelta(days=max_age_days)).timestamp()), _THREADS_LAUNCH_EPOCH)
        until_epoch = int((now_utc - timedelta(seconds=5)).timestamp())
        items: list[dict[str, Any]] = []
        seen_th_ids: set[str] = set()
        api_errors: list[str] = []

        try:
            for tq in threads_queries[:2]:
                tr = await client.get(
                    f"{_THREADS_GRAPH_BASE}/keyword_search",
                    params={
                        "q": tq,
                        "search_type": "RECENT",
                        "search_mode": "KEYWORD",
                        "since": since_epoch,
                        "until": until_epoch,
                        "limit": min(50, max(25, limit * 2)),
                        "fields": "id,text,media_type,permalink,timestamp,username,has_replies,is_quote_post,is_reply",
                        "access_token": token,
                    },
                )
                if tr.status_code != 200:
                    api_errors.append(_format_meta_error(tr, "Meta Threads API"))
                    continue
                for row in (tr.json() or {}).get("data") or []:
                    tid = str(row.get("id") or "").strip()
                    handle = str(row.get("username") or "").strip().lstrip("@")
                    txt = str(row.get("text") or "").strip()
                    if not tid or tid in seen_th_ids or not txt:
                        continue
                    if not _is_relevant_social_buyer_text(txt, terms):
                        continue
                    dt = _parse_any_datetime(row.get("timestamp"))
                    if dt and not _is_within_age_limit(dt, max_age_days):
                        continue
                    seen_th_ids.add(tid)
                    resolved_user = handle or f"th_{tid}"
                    permalink = str(row.get("permalink") or "").strip() or f"https://www.threads.com/@{resolved_user}"
                    items.append(
                        {
                            "platform": "threads",
                            "username": resolved_user,
                            "display_name": resolved_user,
                            "profile_url": f"https://www.threads.com/@{resolved_user}",
                            "external_post_id": f"th_{tid}",
                            "post_url": permalink,
                            "post_text": txt,
                            "post_created_at": str(row.get("timestamp") or ""),
                        }
                    )
            if api_errors and not items:
                return [], api_errors[0]
            return items, f"Threads (Meta Official API): {len(items)} fresh posts"
        except Exception as exc:
            return [], f"Meta Threads API error: {exc}"

    if strict_official:
        return [], "Meta Threads API skipped: add Threads Access Token (Strict Official API mode)."

    return await _discover_platform_via_framework(
        "threads", client, sem, keywords, limit, target_states, page_offset, max_age_days, search_sem=search_sem
    )


async def _scrape_facebook_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    facebook_token: str = "",
    page_ids: Optional[list[str]] = None,
    apify_token: str = "",
    dataset_ids: Optional[list[str]] = None,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
    strict_official: bool = False,
    search_sem: Optional[asyncio.Semaphore] = None,
) -> tuple[list[dict[str, Any]], str]:
    terms = _clean_keyword_terms(keywords)
    fb_token = _resolve_credential(
        facebook_token, "FACEBOOK_ACCESS_TOKEN", "META_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN"
    )

    if fb_token:
        after_epoch = int((datetime.now(timezone.utc) - timedelta(days=max_age_days)).timestamp())
        chosen_states = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_QUERY_ANCHORS] or list(SOUTH_INDIA_STATES)
        pages_meta: dict[str, dict[str, str]] = {}
        configured_ids = _resolve_page_ids(page_ids, "FACEBOOK_PAGE_IDS")
        for pid in configured_ids:
            pages_meta[pid] = {"id": pid, "name": pid, "hint": ""}

        search_err = ""
        # Discover public South India fitness/wellness Pages via /pages/search when <2 Pages configured
        if len(pages_meta) < 2:
            city_anchor = STATE_QUERY_ANCHORS[chosen_states[0]][0]
            try:
                sr = await client.get(
                    f"{_META_GRAPH_BASE}/pages/search",
                    params={
                        "q": f"{city_anchor} fitness nutrition",
                        "fields": "id,name,location,link",
                        "limit": 5,
                        "access_token": fb_token,
                    },
                )
                if sr.status_code == 200:
                    for pg in (sr.json() or {}).get("data") or []:
                        pg_id = str(pg.get("id") or "").strip()
                        if not pg_id or pg_id in pages_meta:
                            continue
                        loc = pg.get("location") or {}
                        hint = f"{pg.get('name', '')} {loc.get('city', '')} {loc.get('state', '')}".strip()
                        pages_meta[pg_id] = {
                            "id": pg_id,
                            "name": str(pg.get("name") or pg_id),
                            "hint": hint,
                        }
                else:
                    search_err = _format_meta_error(sr, "Facebook Graph API")
            except Exception as exc:
                search_err = f"Facebook Graph API error: {exc}"

        if not pages_meta:
            msg = (
                f"{search_err}. Add Facebook Page IDs in Settings (Meta removed Groups API in v19.0)."
                if search_err
                else "Facebook Graph API ready: add local South India Page IDs in Settings to scan posts & comments."
            )
            return [], msg

        items: list[dict[str, Any]] = []
        seen_fb_ids: set[str] = set()
        page_errors: list[str] = []

        try:
            for pid, pinfo in list(pages_meta.items())[:5]:
                feed_resp = await client.get(
                    f"{_META_GRAPH_BASE}/{pid}/feed",
                    params={
                        "fields": "id,message,created_time,permalink_url,from{id,name}",
                        "since": after_epoch,
                        "limit": min(25, max(10, limit * 2)),
                        "access_token": fb_token,
                    },
                )
                if feed_resp.status_code != 200:
                    # Try /posts if /feed is restricted for this Page
                    feed_resp = await client.get(
                        f"{_META_GRAPH_BASE}/{pid}/posts",
                        params={
                            "fields": "id,message,created_time,permalink_url,from{id,name}",
                            "since": after_epoch,
                            "limit": min(25, max(10, limit * 2)),
                            "access_token": fb_token,
                        },
                    )
                if feed_resp.status_code != 200:
                    page_errors.append(_format_meta_error(feed_resp, "Facebook Graph API"))
                    continue

                posts = list((feed_resp.json() or {}).get("data") or [])
                for post in posts:
                    post_id = str(post.get("id") or "").strip()
                    msg = str(post.get("message") or "").strip()
                    permalink = str(post.get("permalink_url") or "").strip() or f"https://www.facebook.com/{pid}"
                    created_raw = str(post.get("created_time") or "")
                    dt = _parse_any_datetime(created_raw)
                    if post_id and msg and post_id not in seen_fb_ids:
                        if (not dt or _is_within_age_limit(dt, max_age_days)) and _is_relevant_social_buyer_text(msg, terms):
                            frm = post.get("from") or {}
                            from_id = str(frm.get("id") or "").strip()
                            from_name = str(frm.get("name") or "").strip()
                            # Skip posts authored by the Page itself when checking for inbound buyers
                            if from_id != pid:
                                seen_fb_ids.add(post_id)
                                uname = from_id or f"fb_{post_id}"
                                items.append(
                                    {
                                        "platform": "facebook",
                                        "username": uname,
                                        "user_external_id": from_id,
                                        "display_name": from_name or f"FB User · {pinfo['name']}",
                                        "profile_url": f"https://www.facebook.com/{from_id}" if from_id else permalink,
                                        "external_post_id": f"fb_{post_id}",
                                        "post_url": permalink,
                                        "post_text": msg,
                                        "post_created_at": created_raw,
                                        "source_hint": pinfo["hint"],
                                    }
                                )

                # Inspect buyer comments on top 3 recent posts on the Page
                for post in posts[:3]:
                    post_id = str(post.get("id") or "").strip()
                    if not post_id:
                        continue
                    cm_resp = await client.get(
                        f"{_META_GRAPH_BASE}/{post_id}/comments",
                        params={
                            "fields": "id,message,created_time,from{id,name}",
                            "limit": 25,
                            "access_token": fb_token,
                        },
                    )
                    if cm_resp.status_code != 200:
                        continue
                    parent_permalink = str(post.get("permalink_url") or "").strip() or f"https://www.facebook.com/{post_id}"
                    for cm in (cm_resp.json() or {}).get("data") or []:
                        cid = str(cm.get("id") or "").strip()
                        cmsg = str(cm.get("message") or "").strip()
                        ccreated = str(cm.get("created_time") or "")
                        if not cid or cid in seen_fb_ids or not cmsg:
                            continue
                        cdt = _parse_any_datetime(ccreated)
                        if cdt and not _is_within_age_limit(cdt, max_age_days):
                            continue
                        if not _is_relevant_social_buyer_text(cmsg, terms):
                            continue
                        frm = cm.get("from") or {}
                        from_id = str(frm.get("id") or "").strip()
                        from_name = str(frm.get("name") or "").strip()
                        if from_id and from_id == pid:
                            continue
                        seen_fb_ids.add(cid)
                        uname = from_id or f"fb_comment_{cid}"
                        items.append(
                            {
                                "platform": "facebook",
                                "username": uname,
                                "user_external_id": from_id,
                                "display_name": from_name or f"FB Commenter · {pinfo['name']}",
                                "profile_url": f"https://www.facebook.com/{from_id}" if from_id else parent_permalink,
                                "external_post_id": f"fb_{cid}",
                                "post_url": parent_permalink,
                                "post_text": cmsg,
                                "post_created_at": ccreated,
                                "source_hint": pinfo["hint"],
                            }
                        )

            if page_errors and not items:
                return [], page_errors[0]
            return items, f"Facebook (Meta Graph API v22.0): {len(items)} posts/comments from {len(pages_meta)} page(s)"
        except Exception as exc:
            return [], f"Facebook Graph API error: {exc}"

    if strict_official:
        return [], "Facebook Graph API skipped: add Facebook/Meta Access Token (Strict Official API mode)."

    if apify_token and dataset_ids:
        rows, msg = await _scrape_apify_async(client, apify_token, dataset_ids, limit, filter_platform="facebook")
        if rows:
            return rows, msg

    return await _discover_platform_via_framework(
        "facebook", client, sem, keywords, limit, target_states, page_offset, max_age_days, search_sem=search_sem
    )


async def _scrape_apify_async(
    client: httpx.AsyncClient,
    apify_token: str,
    dataset_ids: list[str],
    limit: int,
    filter_platform: Optional[str] = None,
) -> tuple[list[dict[str, Any]], str]:
    if not apify_token or not dataset_ids:
        return [], "Apify not configured."
    items: list[dict[str, Any]] = []
    for ds_id in dataset_ids[:3]:
        try:
            r = await client.get(
                f"https://api.apify.com/v2/datasets/{ds_id}/items",
                params={"token": apify_token, "limit": limit, "desc": "true"},
            )
            if r.status_code != 200:
                continue
            for row in r.json():
                url = str(row.get("url") or row.get("postUrl") or "")
                plat = (
                    "instagram" if "instagram" in url
                    else ("facebook" if "facebook" in url else ("threads" if "threads" in url else "x"))
                )
                if filter_platform and plat != filter_platform:
                    continue
                user = row.get("ownerUsername") or row.get("username") or row.get("author") or "social_lead"
                txt = row.get("caption") or row.get("text") or row.get("postText") or ""
                if not txt:
                    continue
                items.append(
                    {
                        "platform": plat,
                        "username": str(user),
                        "display_name": str(row.get("ownerFullName") or user),
                        "external_post_id": str(row.get("id") or row.get("shortCode") or ""),
                        "post_url": url,
                        "post_text": str(txt),
                        "post_created_at": row.get("timestamp") or row.get("createTimeISO") or "",
                    }
                )
        except Exception:
            continue
    return items, f"Apify: {len(items)} posts"


async def run_live_scrape_async(
    db: Session,
    platforms: list[str],
    keywords: list[str],
    limit_per_platform: int,
    min_intent_score: int,
    settings: dict[str, Any],
    reddit_subreddits: Optional[list[str]] = None,
    reddit_search_all: Optional[bool] = None,
    known_external_keys: Optional[list[str]] = None,
    target_states: Optional[list[str]] = None,
    south_india_only: Optional[bool] = None,
    max_age_days: Optional[int] = None,
) -> tuple[ScrapeRun, list[Customer]]:
    """Run South India (TN/KA/KL/AP) social discovery strictly aligned with selected products & recency."""
    norm_platforms = [normalize_platform(p) for p in platforms]
    chosen_states = target_states or settings.get("target_states") or list(SOUTH_INDIA_STATES)
    strict_south = south_india_only if south_india_only is not None else bool(settings.get("south_india_only", True))
    fresh_days = int(max_age_days if max_age_days is not None else (settings.get("max_post_age_days", 14) or 14))
    sub_list = reddit_subreddits if reddit_subreddits is not None else settings.get("reddit_subreddits")
    search_all_flag = reddit_search_all if reddit_search_all is not None else bool(settings.get("reddit_search_all", True))

    search_offsets = _get_json_setting(db, "search_page_offsets")
    reddit_cursors: dict[str, int] = {
        str(k): int(v) for k, v in _get_json_setting(db, "reddit_page_cursors").items() if str(v).isdigit()
    }
    reddit_cursors_snapshot = dict(reddit_cursors)
    graph_state = load_graph_state(_get_json_setting(db, "reddit_knowledge_graph"))
    south_authors: dict[str, str] = {
        str(k): str(v) for k, v in _get_json_setting(db, "reddit_south_authors").items() if v
    }
    south_authors_snapshot = dict(south_authors)
    rm3_state = _get_json_setting(db, "rm3_feedback_state")
    saved_rm3_terms = [str(t) for t in (rm3_state.get("terms") or []) if isinstance(t, str) and t.strip()]
    web_keywords = list(keywords)
    if len(web_keywords) > 2 and saved_rm3_terms and any(int(search_offsets.get(p, 1) or 1) > 1 for p in ("x", "instagram", "facebook", "threads", "quora")):
        for rt in saved_rm3_terms[:2]:
            if rt.lower() not in {k.lower() for k in web_keywords}:
                web_keywords.append(rt)
    ig_hashtag_cache: dict[str, str] = {
        str(k): str(v) for k, v in _get_json_setting(db, "ig_hashtag_cache").items() if v
    }
    ig_cache_snapshot = dict(ig_hashtag_cache)
    strict_official = bool(
        settings.get("strict_official_apis", False)
        or str(os.environ.get("STRICT_OFFICIAL_APIS", "")).lower() in ("1", "true", "yes")
    )
    sem = asyncio.Semaphore(4)
    search_sem = asyncio.Semaphore(4)

    async def _bounded(plat_name: str, coro):
        try:
            return await asyncio.wait_for(coro, timeout=42.0)
        except (TimeoutError, asyncio.TimeoutError, asyncio.CancelledError):
            return [], f"{plat_name.title()} timed out cleanly."
        except Exception as exc:
            return [], f"{plat_name.title()} notice: {str(exc) or type(exc).__name__}"

    async with httpx.AsyncClient(timeout=8.5) as shared_client:
        tasks = []
        for plat in norm_platforms:
            offset = int(search_offsets.get(plat, 1) or 1)
            if plat == "reddit":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_reddit_async(
                            db=db,
                            keywords=keywords,
                            limit=limit_per_platform,
                            client_id=settings.get("reddit_client_id", ""),
                            client_secret=settings.get("reddit_client_secret", ""),
                            target_states=chosen_states,
                            custom_subreddits=sub_list,
                            search_all=search_all_flag,
                            max_age_days=fresh_days,
                            search_sem=search_sem,
                            page_cursors=reddit_cursors,
                            graph_state=graph_state,
                            south_authors=south_authors,
                        ),
                    )
                )
            elif plat == "x":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_x_async(
                            shared_client, sem, web_keywords, limit_per_platform,
                            settings.get("x_bearer_token", ""),
                            target_states=chosen_states,
                            page_offset=offset,
                            max_age_days=fresh_days,
                            strict_official=strict_official,
                            search_sem=search_sem,
                        ),
                    )
                )
            elif plat == "instagram":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_instagram_async(
                            shared_client, sem, keywords=web_keywords, limit=limit_per_platform,
                            instagram_token=settings.get("instagram_access_token", ""),
                            instagram_user_id=settings.get("instagram_user_id", ""),
                            apify_token=settings.get("apify_token", ""),
                            dataset_ids=settings.get("apify_dataset_ids", []),
                            target_states=chosen_states,
                            page_offset=offset,
                            max_age_days=fresh_days,
                            strict_official=strict_official,
                            hashtag_cache=ig_hashtag_cache,
                            search_sem=search_sem,
                        ),
                    )
                )
            elif plat == "threads":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_threads_async(
                            shared_client, sem, keywords=web_keywords, limit=limit_per_platform,
                            threads_token=settings.get("threads_access_token", ""),
                            target_states=chosen_states,
                            page_offset=offset,
                            max_age_days=fresh_days,
                            strict_official=strict_official,
                            search_sem=search_sem,
                        ),
                    )
                )
            elif plat == "quora":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_quora_async(
                            shared_client, sem, keywords=web_keywords, limit=limit_per_platform,
                            target_states=chosen_states,
                            page_offset=offset,
                            max_age_days=fresh_days,
                            search_sem=search_sem,
                        ),
                    )
                )
            elif plat == "facebook":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_facebook_async(
                            shared_client, sem, keywords=web_keywords, limit=limit_per_platform,
                            facebook_token=settings.get("facebook_access_token", ""),
                            page_ids=settings.get("facebook_page_ids", []),
                            apify_token=settings.get("apify_token", ""),
                            dataset_ids=settings.get("apify_dataset_ids", []),
                            target_states=chosen_states,
                            page_offset=offset,
                            max_age_days=fresh_days,
                            strict_official=strict_official,
                            search_sem=search_sem,
                        ),
                    )
                )

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []

    if ig_hashtag_cache != ig_cache_snapshot:
        _save_json_setting(db, "ig_hashtag_cache", ig_hashtag_cache)
    if reddit_cursors != reddit_cursors_snapshot:
        _save_json_setting(db, "reddit_page_cursors", reddit_cursors)
    if "reddit" in norm_platforms:
        # Cap edges/authors cleanly so persistent JSON stays lightweight across SQLite & Firestore
        if len(graph_state.get("edges", [])) > 300:
            graph_state["edges"] = graph_state["edges"][-300:]
        _save_json_setting(db, "reddit_knowledge_graph", graph_state)
        if south_authors != south_authors_snapshot:
            trimmed_authors = dict(list(south_authors.items())[-150:])
            _save_json_setting(db, "reddit_south_authors", trimmed_authors)

    for plat in norm_platforms:
        if plat in ("x", "instagram", "threads", "facebook"):
            curr_off = int(search_offsets.get(plat, 1) or 1)
            search_offsets[plat] = (curr_off % 4) + 1
    _save_json_setting(db, "search_page_offsets", search_offsets)

    per_platform_batches: list[list[dict[str, Any]]] = []
    notes: list[str] = []
    products = db.scalars(select(Product).where(Product.active.is_(True))).all()
    effective_min = max(25, min_intent_score)

    def _filter_and_score(raw_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        scored_rows = []
        for row in raw_rows:
            post_dt = _parse_any_datetime(row.get("post_created_at"))
            if post_dt and not _is_within_age_limit(post_dt, fresh_days):
                continue
            row_hint = " ".join(
                p for p in (row.get("display_name", ""), row.get("post_url", ""), row.get("source_hint", "")) if p
            ).strip()
            analysis = analyze_lead(
                username=row.get("username", ""),
                display_name=row.get("display_name", ""),
                post_text=row.get("post_text", ""),
                target_keywords=keywords,
                products=products,
                post_created_at=post_dt,
                source_hint=row_hint,
                target_states=chosen_states,
                query_verified_region=str(row.get("query_verified_region") or ""),
            )
            if strict_south and (analysis["is_excluded_outside"] or not analysis["is_south_india"]):
                continue
            if analysis["intent_score"] >= effective_min:
                scored_rows.append((analysis["intent_score"], row))
        scored_rows.sort(key=lambda pair: pair[0], reverse=True)
        return [r for _, r in scored_rows]

    for res in results:
        if isinstance(res, BaseException):
            notes.append(f"Connector warning: {res}")
            continue
        rows, msg = res
        if rows:
            ranked = _filter_and_score(rows)
            if ranked:
                per_platform_batches.append(ranked)
        notes.append(msg)

    interleaved: list[dict[str, Any]] = []
    for group in zip_longest(*per_platform_batches):
        for item in group:
            if item is not None:
                interleaved.append(item)

    # Smart auto-top-up: if Pass 1 produced fewer than target quota, immediately sweep deeper
    # rotated South India queries/pages (only when non-strict official mode) to approach 10 leads.
    if len(interleaved) < min(8, limit_per_platform) and not strict_official:
        seen_urls = {canonicalize_url(str(it.get("post_url") or "")) for it in interleaved}
        topup_tasks = []
        async with httpx.AsyncClient(timeout=8.5) as topup_client:
            for plat in norm_platforms:
                next_off = int(search_offsets.get(plat, 2) or 2)
                if plat == "x":
                    topup_tasks.append(_bounded(plat, _scrape_x_async(topup_client, sem, keywords, limit_per_platform, settings.get("x_bearer_token", ""), target_states=chosen_states, page_offset=next_off, max_age_days=fresh_days, strict_official=strict_official, search_sem=search_sem)))
                elif plat == "instagram":
                    topup_tasks.append(_bounded(plat, _scrape_instagram_async(topup_client, sem, keywords=keywords, limit=limit_per_platform, instagram_token=settings.get("instagram_access_token", ""), instagram_user_id=settings.get("instagram_user_id", ""), apify_token=settings.get("apify_token", ""), dataset_ids=settings.get("apify_dataset_ids", []), target_states=chosen_states, page_offset=next_off, max_age_days=fresh_days, strict_official=strict_official, hashtag_cache=ig_hashtag_cache, search_sem=search_sem)))
                elif plat == "facebook":
                    topup_tasks.append(_bounded(plat, _scrape_facebook_async(topup_client, sem, keywords=keywords, limit=limit_per_platform, facebook_token=settings.get("facebook_access_token", ""), page_ids=settings.get("facebook_page_ids", []), apify_token=settings.get("apify_token", ""), dataset_ids=settings.get("apify_dataset_ids", []), target_states=chosen_states, page_offset=next_off, max_age_days=fresh_days, strict_official=strict_official, search_sem=search_sem)))
            if topup_tasks:
                topup_res = await asyncio.gather(*topup_tasks, return_exceptions=True)
                for res in topup_res:
                    if isinstance(res, tuple):
                        extra_rows, _ = res
                        for it in _filter_and_score(extra_rows):
                            cu = canonicalize_url(str(it.get("post_url") or ""))
                            if cu not in seen_urls:
                                seen_urls.add(cu)
                                interleaved.append(it)
                if reddit_cursors != reddit_cursors_snapshot:
                    _save_json_setting(db, "reddit_page_cursors", reddit_cursors)

    if interleaved:
        rm3_next = extract_rm3_expansion_terms(
            [str(it.get("post_text") or "") for it in interleaved[:16]],
            keywords,
            top_k=6,
        )
        if rm3_next:
            _save_json_setting(db, "rm3_feedback_state", {"terms": rm3_next})

    return ingest_candidates(
        db=db,
        candidates=interleaved,
        mode="live",
        platforms=norm_platforms,
        keywords=keywords,
        min_intent_score=effective_min,
        tone=settings.get("default_dm_tone", "friendly"),
        client_name=settings.get("client_name", "Maya"),
        extra_notes=" | ".join(notes),
        max_insert=limit_per_platform,
        known_external_keys=known_external_keys,
        target_states=chosen_states,
        south_india_only=strict_south,
        max_age_days=fresh_days,
    )


def run_live_scrape(
    db: Session,
    platforms: list[str],
    keywords: list[str],
    limit_per_platform: int,
    min_intent_score: int,
    settings: dict[str, Any],
    reddit_subreddits: Optional[list[str]] = None,
    reddit_search_all: Optional[bool] = None,
) -> tuple[ScrapeRun, list[Customer]]:
    """Synchronous wrapper around `run_live_scrape_async`."""
    return asyncio.run(
        run_live_scrape_async(
            db=db,
            platforms=platforms,
            keywords=keywords,
            limit_per_platform=limit_per_platform,
            min_intent_score=min_intent_score,
            settings=settings,
            reddit_subreddits=reddit_subreddits,
            reddit_search_all=reddit_search_all,
        )
    )
