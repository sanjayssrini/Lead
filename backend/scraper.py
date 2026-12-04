"""Async South-India-focused social scout (Reddit, Instagram, X, Threads, Facebook)
with strict TN/KA/KL/AP geo-filtering, recency cutoffs, dynamic Herbalife query routing,
and permanent SQLite/Firestore deduplication."""

from __future__ import annotations

import asyncio
import hashlib
import json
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

from backend.intelligence import (
    SOUTH_INDIA_STATES,
    STATE_LOCATION_SIGNALS,
    analyze_lead,
    customer_meta_key,
    get_customer_smart_meta_map,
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
    "indianfitness",
    "TwoXIndia",
    "IndianSkincareAddicts",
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
    """Filter out spam/ads/foreign noise while supporting ALL Herbalife nutrition, skin, energy & fitness needs."""
    if not text or len(text.strip()) < 20:
        return False
    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text):
        return False
    low = f" {text.lower()} "
    if sum(1 for tok in (" yang ", " enak ", " bikin ", " itu ", " bgt ", " dong ") if tok in low) >= 1:
        return False

    reject_phrases = (
        "followers ·", "followers,", "talking about this", "price index", "best price in india",
        "top 5 ", "top 7 ", "top 10 ", "brands compared", "shop now", "order now",
        "dm to order", "link in bio", "use code", "discount code", "free shipping",
        "% off", "hidden gem", "comment coach", "comment \"coach\"", "is now live",
        "program is now live", "quick-commerce", "80-90%", "dairy superpower",
        "our wide selection", "discover conversations", "sebi", "research analyst",
        "stock", "nifty", "shareholder", "become an associate", "work from home income",
    )
    if any(rp in low for rp in reject_phrases):
        return False

    wellness_cues = [
        "protein", "whey", "creatine", "workout", "gym", "fitness", "dumbbell",
        "kettlebell", "treadmill", "pre-workout", "preworkout", "supplement",
        "weight loss", "fat loss", "belly fat", "inch loss", "herbalife", "formula 1",
        "afresh", "aloe", "acidity", "bloating", "constipation", "collagen", "skin booster",
        "skin glow", "bridal", "joint pain", "knee pain", "cholesterol", "omega",
        "calcium", "pcod", "pcos", "postpartum", "energy", "fatigue", "chai", "tea",
        "hydration", "electrolyte", "bands", "running", "yoga", "pilates", "muscle",
        "dinoshake", "kids nutrition", "nutrition", "diet", "shake", "health",
    ]
    for et in extra_terms or []:
        tok = et.strip().lower()
        if len(tok) >= 3 and tok not in wellness_cues:
            wellness_cues.append(tok)

    if not any(wc in low for wc in wellness_cues):
        return False

    buyer_cues = (
        "?", "suggest", "recommend", "looking for", "which ", "anyone ", "worth ",
        "should i", "need ", "help", "started", "switched from", "under ", "budget",
        "good ", "home workout", "home gym", "how to reduce", "how to lose",
        "new member", "advice", "tried", "review", "please share", "amma", "parents",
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
        if handle.startswith("reel_") or handle.startswith("post_"):
            return post_url or profile_url
        return f"https://ig.me/m/{handle}"
    if plat == "facebook":
        if handle.startswith("group_") or handle.startswith("fb_"):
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
        source_hint = f"{display_name} {post_url}"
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
                for comp in soup.select("div.algo"):
                    a = comp.select_one("a")
                    sn = comp.select_one("div.compText, p")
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
) -> tuple[list[dict[str, Any]], str]:
    """Fetch fresh Reddit posts strictly aligned with chosen South India states & user keywords."""
    chosen_states = [s for s in (target_states or SOUTH_INDIA_STATES) if s in STATE_SUBREDDITS] or list(SOUTH_INDIA_STATES)
    state_subs: list[str] = []
    for st in chosen_states:
        state_subs.extend(STATE_SUBREDDITS[st][:2])

    subs: list[str] = []
    raw_pool = list(state_subs) + list(custom_subreddits or []) + list(INDIAN_WELLNESS_SUBREDDITS)
    for raw_sub in raw_pool:
        cleaned = normalize_subreddit(raw_sub)
        if cleaned and cleaned.lower() not in {s.lower() for s in subs}:
            subs.append(cleaned)

    terms = _clean_keyword_terms(keywords)
    after_epoch = int((datetime.now(timezone.utc) - timedelta(days=max_age_days)).timestamp())
    known_post_ids = set(db.scalars(select(SeenPost.external_post_id).where(SeenPost.platform == "reddit")).all())
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    try:
        async with httpx.AsyncClient(
            timeout=6.5,
            headers={"User-Agent": "StrideDesk-SouthIndia-Scout/3.0"},
        ) as client:
            # 1. Optional Reddit OAuth when configured
            if client_id and client_secret:
                oauth_headers = {"User-Agent": "python:stridedesk:v3.0 (by /u/stridedesk_app)"}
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
                    target_url = f"https://oauth.reddit.com/r/{'+'.join(subs[:10])}/search.json"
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

            # 2. Live public JSON search + fresh Arctic Shift (no ancient cursor backtracking!)
            kw_or = " OR ".join(f'"{t}"' if " " in t else t for t in terms[:5])

            async def _fetch_sub_fresh(sub: str) -> list[dict[str, Any]]:
                out: list[dict[str, Any]] = []
                # Live Reddit JSON keyword search sorted newest first
                for url, params in [
                    (f"https://www.reddit.com/r/{sub}/search.json", {"q": kw_or, "restrict_sr": "1", "sort": "new", "t": "month", "limit": 15}),
                    ("https://arctic-shift.photon-reddit.com/api/posts/search", {"subreddit": sub, "after": after_epoch, "sort": "desc", "limit": 15}),
                ]:
                    try:
                        resp = await client.get(url, params=params, follow_redirects=True)
                        if resp.status_code != 200:
                            continue
                        raw_json = resp.json()
                        rows = (
                            [c.get("data") or {} for c in raw_json.get("data", {}).get("children", [])]
                            if isinstance(raw_json.get("data"), dict)
                            else (raw_json.get("data") or [])
                        )
                        for d in rows:
                            author = d.get("author") or ""
                            pid = str(d.get("id") or "")
                            utc = float(d.get("created_utc") or 0)
                            if not author or author in ("[deleted]", "AutoModerator") or "modteam" in author.lower():
                                continue
                            if not pid or pid in known_post_ids or (utc and utc < after_epoch):
                                continue
                            title = (d.get("title") or "").strip()
                            body = (d.get("selftext") or "").strip()
                            text = f"{title}\n{body}".strip() if body else title
                            if not _is_relevant_social_buyer_text(text, terms):
                                continue
                            permalink = d.get("permalink") or f"/r/{sub}/comments/{pid}/"
                            out.append(
                                {
                                    "platform": "reddit",
                                    "username": author,
                                    "display_name": f"u/{author} (r/{sub})",
                                    "profile_url": f"https://www.reddit.com/user/{author}",
                                    "external_post_id": pid,
                                    "post_url": f"https://www.reddit.com{permalink}",
                                    "post_text": text,
                                    "post_created_at": utc if utc else None,
                                }
                            )
                    except Exception:
                        continue
                return out

            batches = await asyncio.gather(*[_fetch_sub_fresh(s) for s in subs[:10]])
            for sub_items in batches:
                for it in sub_items:
                    if it["external_post_id"] not in seen_ids:
                        seen_ids.add(it["external_post_id"])
                        items.append(it)
    except Exception as exc:
        return items, f"Reddit notice: {exc}"

    return items, f"Reddit (South India fresh <={max_age_days}d): {len(items)} posts"


async def _scrape_x_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    bearer_token: str,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
) -> tuple[list[dict[str, Any]], str]:
    state_frag = _build_state_query_fragment(target_states)
    terms = _clean_keyword_terms(keywords)

    if bearer_token:
        kw_part = " OR ".join(f'"{t}"' if " " in t else t for t in terms[:5])
        query = f"({kw_part}) (recommend OR suggest OR \"looking for\" OR help) {state_frag} -is:retweet lang:en"
        items: list[dict[str, Any]] = []
        try:
            r = await client.get(
                "https://api.x.com/2/tweets/search/recent",
                headers={"Authorization": f"Bearer {bearer_token}"},
                params={
                    "query": query,
                    "max_results": max(10, min(50, limit)),
                    "tweet.fields": "created_at,author_id",
                    "expansions": "author_id",
                    "user.fields": "username,name,profile_image_url",
                },
            )
            if r.status_code != 200:
                return [], f"X API returned HTTP {r.status_code}."
            payload = r.json()
            users = {u["id"]: u for u in payload.get("includes", {}).get("users", [])}
            for tw in payload.get("data", []):
                u = users.get(tw.get("author_id"), {})
                handle = u.get("username") or ""
                if not handle:
                    continue
                items.append(
                    {
                        "platform": "x",
                        "username": handle,
                        "user_external_id": str(tw.get("author_id") or ""),
                        "display_name": u.get("name") or handle,
                        "avatar_url": u.get("profile_image_url") or "",
                        "profile_url": f"https://x.com/{handle}",
                        "external_post_id": str(tw.get("id") or ""),
                        "post_url": f"https://x.com/{handle}/status/{tw.get('id')}",
                        "post_text": tw.get("text") or "",
                        "post_created_at": tw.get("created_at") or "",
                    }
                )
            return items, f"X (API v2 South India): {len(items)} posts"
        except Exception as exc:
            return [], f"X error: {exc}"

    q1 = f"site:x.com {terms[0]} (suggest OR recommend OR looking for) {state_frag}"
    q2 = f"site:x.com {terms[1] if len(terms) > 1 else terms[0]} (help OR review OR need) {state_frag}"
    items = []
    seen_ids: set[str] = set()
    fresh_flag = "w" if max_age_days <= 7 else "m"

    for q in (q1, q2):
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset, freshness=fresh_flag):
            m = re.match(r"https?://(?:x|twitter)\.com/([A-Za-z0-9_]+)/status/(\d+)", real)
            if not m:
                continue
            handle, status_id = m.group(1), m.group(2)
            if handle.lower() in ("status", "i", "search", "home", "explore") or status_id in seen_ids:
                continue
            post_text = snippet or title
            if not _is_relevant_social_buyer_text(post_text, terms):
                continue
            dt_iso = extract_x_snowflake_iso(status_id) or parse_snippet_datetime(snippet)
            dt = _parse_any_datetime(dt_iso)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            seen_ids.add(status_id)
            display_name = title.split(" on X:", 1)[0].strip() if " on X:" in title else handle
            items.append(
                {
                    "platform": "x",
                    "username": handle,
                    "display_name": display_name or handle,
                    "profile_url": f"https://x.com/{handle}",
                    "external_post_id": status_id,
                    "post_url": f"https://x.com/{handle}/status/{status_id}",
                    "post_text": post_text,
                    "post_created_at": dt_iso,
                }
            )
    return items, f"X (South India): {len(items)} fresh posts"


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
) -> tuple[list[dict[str, Any]], str]:
    terms = _clean_keyword_terms(keywords)
    if instagram_token and instagram_user_id:
        items: list[dict[str, Any]] = []
        tags = [re.sub(r"[^a-zA-Z0-9]", "", kw.lower()) for kw in terms[:2]] or ["chennaifitness", "bangalorefitness"]
        try:
            for tag in tags:
                if not tag:
                    continue
                hr = await client.get(
                    "https://graph.facebook.com/v21.0/ig_hashtag_search",
                    params={"user_id": instagram_user_id, "q": tag, "access_token": instagram_token},
                )
                if hr.status_code != 200 or not hr.json().get("data"):
                    continue
                hid = hr.json()["data"][0]["id"]
                mr = await client.get(
                    f"https://graph.facebook.com/v21.0/{hid}/recent_media",
                    params={"user_id": instagram_user_id, "fields": "id,caption,permalink,timestamp", "access_token": instagram_token},
                )
                if mr.status_code == 200:
                    for row in mr.json().get("data", []):
                        cap = row.get("caption") or ""
                        if not _is_relevant_social_buyer_text(cap, terms):
                            continue
                        items.append(
                            {
                                "platform": "instagram",
                                "username": f"ig_{row.get('id')}",
                                "display_name": "Instagram Lead",
                                "external_post_id": f"ig_{row.get('id')}",
                                "post_url": row.get("permalink") or "",
                                "post_text": cap,
                                "post_created_at": row.get("timestamp") or "",
                            }
                        )
            if items:
                return items, f"Instagram Graph API: {len(items)} posts"
        except Exception:
            pass

    if apify_token and dataset_ids:
        rows, msg = await _scrape_apify_async(client, apify_token, dataset_ids, limit, filter_platform="instagram")
        if rows:
            return rows, msg

    state_frag = _build_state_query_fragment(target_states)
    queries = [
        f"site:instagram.com/p (looking for OR suggest OR recommend) {terms[0]} {state_frag}",
        f"site:instagram.com/p {terms[1] if len(terms) > 1 else terms[0]} {state_frag}",
    ]
    reserved = {"p", "reel", "reels", "explore", "popular", "accounts", "stories", "tv", "tags", "about"}
    items = []
    seen_ids: set[str] = set()
    fresh_flag = "w" if max_age_days <= 7 else "m"

    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset, freshness=fresh_flag):
            if "instagram.com/" not in real.lower():
                continue
            parsed = urlparse(real)
            parts = [p for p in parsed.path.split("/") if p]
            if not parts or parts[0].lower() in ("popular", "explore", "accounts", "tags"):
                continue
            clean_text = snippet or title
            if not _is_relevant_social_buyer_text(clean_text, terms):
                continue

            dt = _parse_any_datetime(snippet)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue

            handle = ""
            post_id = ""
            if parts[0].lower() not in reserved:
                handle = parts[0]
                post_id = parts[2] if len(parts) >= 3 and parts[1].lower() in ("p", "reel") else handle
            else:
                m_handle = (
                    re.search(r"([A-Za-z0-9._]{3,30})\s+on\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", snippet)
                    or re.search(r"comments?\s*-\s*([A-Za-z0-9._]{3,30})\s+on\s+", snippet)
                    or re.search(r"\(@([A-Za-z0-9._]{2,30})\)", snippet)
                    or re.search(r"\bFollow\s+([A-Za-z0-9._]{2,30})\b", snippet)
                    or re.search(r"@([A-Za-z0-9._]{3,30})", snippet)
                )
                if m_handle:
                    handle = m_handle.group(1)
                    post_id = parts[1] if len(parts) >= 2 else handle
                elif len(parts) >= 2:
                    post_id = parts[1]
                    handle = f"post_{post_id}"

            if not handle or post_id in seen_ids:
                continue
            store_tokens = ("sups", "supplement", "nutrition", "store", "shop", "mart", "pharma", "official", "deals", "talks", "clinic")
            if any(tok in handle.lower() for tok in store_tokens):
                continue
            seen_ids.add(post_id)
            display = handle if not handle.startswith("post_") else "Instagram User"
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
                }
            )
    return items, f"Instagram (South India): {len(items)} fresh posts"


async def _scrape_threads_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    threads_token: str = "",
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
) -> tuple[list[dict[str, Any]], str]:
    terms = _clean_keyword_terms(keywords)
    state_frag = _build_state_query_fragment(target_states)
    queries = [
        f"(site:threads.net OR site:threads.com) (recommend OR suggest OR looking) {terms[0]} {state_frag}",
        f"(site:threads.net OR site:threads.com) {terms[1] if len(terms) > 1 else terms[0]} {state_frag}",
    ]
    items = []
    seen_ids: set[str] = set()
    fresh_flag = "w" if max_age_days <= 7 else "m"

    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset, freshness=fresh_flag):
            if "threads.com/" not in real.lower() and "threads.net/" not in real.lower():
                continue
            m = re.search(r"threads\.(?:com|net)/@([A-Za-z0-9._]+)(?:/post/([A-Za-z0-9_-]+))?", real)
            if not m:
                continue
            handle = m.group(1)
            post_id = m.group(2) or handle
            if post_id in seen_ids:
                continue
            clean_text = snippet or title
            if not _is_relevant_social_buyer_text(clean_text, terms):
                continue
            dt = _parse_any_datetime(snippet)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            seen_ids.add(post_id)
            items.append(
                {
                    "platform": "threads",
                    "username": handle,
                    "display_name": handle,
                    "profile_url": f"https://www.threads.com/@{handle}",
                    "external_post_id": f"th_{post_id}",
                    "post_url": real,
                    "post_text": clean_text,
                    "post_created_at": dt.isoformat() if dt else "",
                }
            )
    return items, f"Threads (South India): {len(items)} fresh posts"


async def _scrape_facebook_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    apify_token: str = "",
    dataset_ids: Optional[list[str]] = None,
    target_states: Optional[list[str]] = None,
    page_offset: int = 1,
    max_age_days: int = 14,
) -> tuple[list[dict[str, Any]], str]:
    if apify_token and dataset_ids:
        rows, msg = await _scrape_apify_async(client, apify_token, dataset_ids, limit, filter_platform="facebook")
        if rows:
            return rows, msg

    terms = _clean_keyword_terms(keywords)
    state_frag = _build_state_query_fragment(target_states)
    queries = [
        f"site:facebook.com/groups (suggest OR recommend OR looking) {terms[0]} {state_frag}",
        f"site:facebook.com/groups {terms[1] if len(terms) > 1 else terms[0]} {state_frag}",
    ]
    reserved = {"groups", "share", "watch", "marketplace", "events", "pages", "hashtag", "login", "help", "policies"}
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    fresh_flag = "w" if max_age_days <= 7 else "m"

    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset, freshness=fresh_flag):
            if "facebook.com/" not in real.lower() or "business.facebook.com" in real.lower():
                continue
            clean_text = snippet or title
            if not _is_relevant_social_buyer_text(clean_text, terms):
                continue
            dt = _parse_any_datetime(snippet)
            if dt and not _is_within_age_limit(dt, max_age_days):
                continue
            parsed = urlparse(real)
            parts = [p for p in parsed.path.split("/") if p]
            if not parts:
                continue
            if parts[0].lower() == "groups" and len(parts) >= 2:
                handle = f"group_{parts[1]}"
                post_id = parts[3] if len(parts) >= 4 else parts[1]
                display_name = "Facebook Community Group"
            elif parts[0].lower() not in reserved:
                handle = parts[0]
                post_id = parts[2] if len(parts) >= 3 and parts[1].lower() in ("posts", "videos") else handle
                display_name = handle
            else:
                continue

            if post_id in seen_ids:
                continue
            seen_ids.add(post_id)
            items.append(
                {
                    "platform": "facebook",
                    "username": handle,
                    "display_name": display_name,
                    "profile_url": real,
                    "external_post_id": f"fb_{post_id}",
                    "post_url": real,
                    "post_text": clean_text,
                    "post_created_at": dt.isoformat() if dt else "",
                }
            )
    return items, f"Facebook Groups (South India): {len(items)} fresh posts"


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
    sem = asyncio.Semaphore(4)

    async def _bounded(plat_name: str, coro):
        try:
            return await asyncio.wait_for(coro, timeout=9.0)
        except (TimeoutError, asyncio.CancelledError):
            return [], f"{plat_name.title()} timed out cleanly."
        except Exception as exc:
            return [], f"{plat_name.title()} notice: {exc}"

    async with httpx.AsyncClient(timeout=6.5) as shared_client:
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
                        ),
                    )
                )
            elif plat == "x":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_x_async(
                            shared_client, sem, keywords, limit_per_platform,
                            settings.get("x_bearer_token", ""),
                            target_states=chosen_states, page_offset=offset, max_age_days=fresh_days,
                        ),
                    )
                )
            elif plat == "instagram":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_instagram_async(
                            shared_client, sem, keywords=keywords, limit=limit_per_platform,
                            instagram_token=settings.get("instagram_access_token", ""),
                            instagram_user_id=settings.get("instagram_user_id", ""),
                            apify_token=settings.get("apify_token", ""),
                            dataset_ids=settings.get("apify_dataset_ids", []),
                            target_states=chosen_states, page_offset=offset, max_age_days=fresh_days,
                        ),
                    )
                )
            elif plat == "threads":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_threads_async(
                            shared_client, sem, keywords=keywords, limit=limit_per_platform,
                            threads_token=settings.get("threads_access_token", ""),
                            target_states=chosen_states, page_offset=offset, max_age_days=fresh_days,
                        ),
                    )
                )
            elif plat == "facebook":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_facebook_async(
                            shared_client, sem, keywords=keywords, limit=limit_per_platform,
                            apify_token=settings.get("apify_token", ""),
                            dataset_ids=settings.get("apify_dataset_ids", []),
                            target_states=chosen_states, page_offset=offset, max_age_days=fresh_days,
                        ),
                    )
                )

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []

    for plat in norm_platforms:
        if plat in ("x", "instagram", "threads", "facebook"):
            curr_off = int(search_offsets.get(plat, 1) or 1)
            search_offsets[plat] = 11 if curr_off == 1 else 1
    _save_json_setting(db, "search_page_offsets", search_offsets)

    per_platform_batches: list[list[dict[str, Any]]] = []
    notes: list[str] = []
    products = db.scalars(select(Product).where(Product.active.is_(True))).all()
    effective_min = max(30, min_intent_score)

    for res in results:
        if isinstance(res, BaseException):
            notes.append(f"Connector warning: {res}")
            continue
        rows, msg = res
        if rows:
            scored_rows = []
            for row in rows:
                post_dt = _parse_any_datetime(row.get("post_created_at"))
                if post_dt and not _is_within_age_limit(post_dt, fresh_days):
                    continue
                analysis = analyze_lead(
                    username=row.get("username", ""),
                    display_name=row.get("display_name", ""),
                    post_text=row.get("post_text", ""),
                    target_keywords=keywords,
                    products=products,
                    post_created_at=post_dt,
                    source_hint=f"{row.get('display_name', '')} {row.get('post_url', '')}",
                    target_states=chosen_states,
                )
                if strict_south and (analysis["is_excluded_outside"] or not analysis["is_south_india"]):
                    continue
                if analysis["intent_score"] >= effective_min:
                    scored_rows.append((analysis["intent_score"], row))
            scored_rows.sort(key=lambda pair: pair[0], reverse=True)
            if scored_rows:
                per_platform_batches.append([r for _, r in scored_rows])
        notes.append(msg)

    interleaved: list[dict[str, Any]] = []
    for group in zip_longest(*per_platform_batches):
        for item in group:
            if item is not None:
                interleaved.append(item)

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
