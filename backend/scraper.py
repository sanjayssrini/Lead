"""Async multi-platform social scout engine (Reddit, Instagram, X, Threads, Facebook) with permanent SQLite dedupe."""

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

from backend.intelligence import analyze_lead
from backend.models import ActivityLog, AppSetting, Customer, Product, ScrapeRun, SeenPost, SeenUser

TWITTER_EPOCH_MS = 1288834974657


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
        return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()
    except Exception:
        return ""


def parse_snippet_datetime(text: str) -> str:
    """Extract post date from search snippet prefixes like 'Aug 29, 2026' or '3 days ago'."""
    if not text:
        return ""
    now = datetime.now(timezone.utc)
    m_rel = re.search(r"\b(\d+)\s+(minute|minutes|hour|hours|day|days)\s+ago\b", text, re.I)
    if m_rel:
        qty = int(m_rel.group(1))
        unit = m_rel.group(2).lower()
        if "minute" in unit:
            return (now - timedelta(minutes=qty)).isoformat()
        if "hour" in unit:
            return (now - timedelta(hours=qty)).isoformat()
        if "day" in unit:
            return (now - timedelta(days=qty)).isoformat()

    m_date = re.search(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2}),\s+(20\d{2})\b",
        text,
        re.I,
    )
    if m_date:
        try:
            dt = datetime.strptime(f"{m_date.group(1)[:3]} {m_date.group(2)} {m_date.group(3)}", "%b %d %Y")
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except Exception:
            pass
    return ""


def _is_relevant_social_buyer_text(text: str) -> bool:
    """Strict filter ensuring search-indexed IG/Threads/FB/X posts are fitness buyer discussions."""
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
        "stock", "nifty", "shareholder", "our supplements", "your fitness goals,",
    )
    if any(rp in low for rp in reject_phrases):
        return False
    fitness_cues = (
        "protein", "whey", "creatine", "workout", "gym", "fitness", "dumbbell",
        "kettlebell", "treadmill", "pre-workout", "preworkout", "supplement",
        "weight loss", "fat loss", "bands", "running", "yoga", "pilates", "muscle",
    )
    if not any(fc in low for fc in fitness_cues):
        return False
    buyer_cues = (
        "?", "suggest", "recommend", "looking for", "which ", "anyone ", "worth ",
        "should i", "need ", "help", "started", "switched from", "under ", "budget",
        "good protein", "good whey", "good gym", "home workout", "home gym",
        "new member", "koi ", "advice", "tried",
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
) -> tuple[ScrapeRun, list[Customer]]:
    """
    Atomically deduplicate and store candidate leads.

    Once a post (platform + external_post_id OR canonical URL) OR a user
    (platform + normalized username / user_external_id) has been scraped into the system,
    neither that post nor that user will EVER be scraped again—even if their card is
    later marked rejected or deleted.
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

        # 0. Browser-carried dedupe keys (protects across stateless Vercel containers)
        if f"post:{platform}:{ext_post_id}".lower() in known_key_set or f"{platform}:{ext_post_id}".lower() in known_key_set:
            skipped_post += 1
            continue
        if f"user:{platform}:{username_norm}".lower() in known_key_set:
            skipped_user += 1
            continue

        # 1. Permanent Post Deduplication Check
        post_filters = [
            (SeenPost.platform == platform) & (SeenPost.external_post_id == ext_post_id)
        ]
        if canon_url:
            post_filters.append(
                (SeenPost.platform == platform) & (SeenPost.post_url_canonical == canon_url)
            )
        existing_post = db.scalar(select(SeenPost).where(or_(*post_filters)).limit(1))
        if existing_post is not None:
            skipped_post += 1
            continue

        # 2. Permanent User Deduplication Check
        user_filters = [
            (SeenUser.platform == platform) & (SeenUser.username_norm == username_norm)
        ]
        if user_ext_id:
            user_filters.append(
                (SeenUser.platform == platform) & (SeenUser.user_external_id == user_ext_id)
            )
        existing_user = db.scalar(select(SeenUser).where(or_(*user_filters)).limit(1))
        if existing_user is not None:
            skipped_user += 1
            continue

        existing_cust = db.scalar(
            select(Customer)
            .where((Customer.platform == platform) & (Customer.username_norm == username_norm))
            .limit(1)
        )
        if existing_cust is not None:
            skipped_user += 1
            continue

        display_name = (raw.get("display_name") or username.lstrip("@")).strip()
        analysis = analyze_lead(
            username=username,
            display_name=display_name,
            post_text=post_text,
            target_keywords=keywords,
            products=products,
            tone=tone,
            client_name=client_name,
        )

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

        post_created_at = raw.get("post_created_at")
        if isinstance(post_created_at, str) and post_created_at:
            try:
                post_created_at = datetime.fromisoformat(post_created_at.replace("Z", "+00:00"))
            except ValueError:
                post_created_at = None
        elif isinstance(post_created_at, (int, float)) and post_created_at > 0:
            post_created_at = datetime.fromtimestamp(float(post_created_at), tz=timezone.utc)
        else:
            post_created_at = None

        if post_created_at is None and platform == "x" and ext_post_id.isdigit():
            iso = extract_x_snowflake_iso(ext_post_id)
            if iso:
                post_created_at = datetime.fromisoformat(iso)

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
                db.add(
                    ActivityLog(
                        customer_id=customer.id,
                        event_type="scraped",
                        summary=f"Captured from {platform.title()} ({mode}) · Match {analysis['intent_score']}%",
                    )
                )
                db.flush()
            inserted.append(customer)
        except IntegrityError:
            skipped_user += 1

    run.inserted_new = len(inserted)
    run.skipped_duplicate_post = skipped_post
    run.skipped_duplicate_user = skipped_user
    run.skipped_low_relevance = skipped_low
    run.finished_at = datetime.now(timezone.utc)
    run.status = "completed"
    db.commit()
    return run, inserted


# ---------------------------------------------------------------------------
# Cursor Helpers & Rate-Controlled Shared Search Helper
# ---------------------------------------------------------------------------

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
        row = AppSetting(key=key, value_json=json.dumps(data))
        db.add(row)
    else:
        row.value_json = json.dumps(data)
    db.flush()


async def _web_search_algos(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    query: str,
    offset_start: int = 1,
) -> list[tuple[str, str, str]]:
    """
    Rate-controlled public search via Yahoo (with retry on transient HTTP 500)
    and DuckDuckGo HTML fallback. Prevents simultaneous burst HTTP 500 errors.
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    }

    async with sem:
        try:
            params: dict[str, Any] = {"p": query}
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

        # Fallback: DuckDuckGo HTML if Yahoo failed or returned empty
        try:
            rd = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query},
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


# ---------------------------------------------------------------------------
# Platform Scrapers (Reddit, X, Instagram, Threads, Facebook)
# ---------------------------------------------------------------------------

async def _discover_subreddits_async(
    client: httpx.AsyncClient, keywords: list[str], existing: list[str]
) -> list[str]:
    seen_lower = {s.lower() for s in existing}
    skip_tokens = ("nsfw", "circlejerk", "meme", "porn", "gonewild", "stock", "cricket", "deals")
    prefixes: list[str] = []
    for kw in keywords[:4]:
        tok = re.sub(r"[^a-zA-Z]", "", kw.split()[0].lower())
        if len(tok) >= 4 and tok not in prefixes:
            prefixes.append(tok)
    for fallback in ("fitness", "workout", "protein", "supplements"):
        if fallback not in prefixes:
            prefixes.append(fallback)

    async def _fetch_prefix(pfx: str):
        try:
            r = await client.get(
                "https://arctic-shift.photon-reddit.com/api/subreddits/search",
                params={"subreddit_prefix": pfx, "limit": 5},
            )
            return r.json().get("data", []) if r.status_code == 200 else []
        except Exception:
            return []

    results = await asyncio.gather(*[_fetch_prefix(p) for p in prefixes[:3]])
    discovered: list[str] = []
    for batch in results:
        for sub in batch or []:
            name = sub.get("display_name") or ""
            if not name or sub.get("over18") or any(t in name.lower() for t in skip_tokens):
                continue
            if name.lower() not in seen_lower:
                seen_lower.add(name.lower())
                discovered.append(name)
    return discovered[:5]


async def _scrape_reddit_async(
    db: Session,
    keywords: list[str],
    limit: int,
    client_id: str = "",
    client_secret: str = "",
    target_region: str = "India",
    custom_subreddits: Optional[list[str]] = None,
    search_all: bool = True,
) -> tuple[list[dict[str, Any]], str]:
    is_india = target_region.lower() == "india"
    default_subs = (
        ["Fitness_India", "indianfitness", "TwoXIndia", "Fitness", "homegym", "Supplements"]
        if is_india
        else ["Fitness", "homegym", "Supplements", "loseit", "xxfitness", "running"]
    )
    subs: list[str] = []
    for raw_sub in (custom_subreddits if custom_subreddits else default_subs):
        cleaned = normalize_subreddit(raw_sub)
        if cleaned and cleaned.lower() not in {s.lower() for s in subs}:
            subs.append(cleaned)

    fitness_filter = (
        "whey", "protein", "creatine", "preworkout", "pre-workout",
        "dumbbell", "dumbbells", "kettlebell", "resistance band", "resistance bands",
        "home gym", "gym membership", "treadmill", "fat loss", "weight loss",
        "muscle gain", "muscle recovery", "supplement", "supplements",
        "yoga", "pilates", "fitness",
    )
    intent_words = ("?", "recommend", "looking for", "which", "suggest", "worth", "anyone tried", "best ")

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    try:
        async with httpx.AsyncClient(timeout=6.5, headers={"User-Agent": "StrideDesk-Scout/2.0"}) as client:
            if client_id and client_secret:
                oauth_headers = {"User-Agent": "python:stridedesk:v2.0 (by /u/stridedesk_app)"}
                query = " OR ".join(keywords[:4]) if keywords else "protein OR workout OR creatine"
                auth_r = await client.post(
                    "https://www.reddit.com/api/v1/access_token",
                    auth=(client_id, client_secret),
                    data={"grant_type": "client_credentials"},
                    headers=oauth_headers,
                )
                if auth_r.status_code == 200:
                    token = auth_r.json().get("access_token")
                    oauth_headers["Authorization"] = f"Bearer {token}"
                    target_url = (
                        "https://oauth.reddit.com/search.json"
                        if search_all
                        else f"https://oauth.reddit.com/r/{'+'.join(subs)}/search.json"
                    )
                    params: dict[str, Any] = {"q": query, "sort": "new", "limit": min(25, max(12, limit * 2))}
                    if not search_all:
                        params["restrict_sr"] = "on"
                    r = await client.get(target_url, headers=oauth_headers, params=params)
                    if r.status_code == 200:
                        for child in r.json().get("data", {}).get("children", []):
                            d = child.get("data") or {}
                            author = d.get("author") or ""
                            pid = str(d.get("id") or "")
                            if not author or author in ("[deleted]", "AutoModerator") or pid in seen_ids:
                                continue
                            seen_ids.add(pid)
                            title = (d.get("title") or "").strip()
                            body = (d.get("selftext") or "").strip()
                            text = f"{title}\n{body}".strip() if body else title
                            permalink = d.get("permalink") or ""
                            utc = d.get("created_utc")
                            items.append(
                                {
                                    "platform": "reddit",
                                    "username": author,
                                    "display_name": f"u/{author} (r/{d.get('subreddit', 'reddit')})",
                                    "profile_url": f"https://www.reddit.com/user/{author}",
                                    "external_post_id": pid,
                                    "post_url": f"https://www.reddit.com{permalink}" if permalink else "",
                                    "post_text": text,
                                    "post_created_at": float(utc) if utc else None,
                                }
                            )
                        scope_desc = "All of Reddit" if search_all else "+".join(subs)
                        return items, f"Reddit OAuth ({scope_desc}): {len(items)} posts"

            search_subs = list(subs)
            if search_all:
                broad_subs = (
                    ["xxfitness", "WeightLossAdvice", "nutrition", "running", "gainit", "bodyweightfitness", "workout", "yoga"]
                    if is_india
                    else ["xxfitness", "WeightLossAdvice", "nutrition", "running", "gainit", "bodyweightfitness", "workout"]
                )
                extra_discovered = await _discover_subreddits_async(client, keywords, search_subs)
                for extra in [*extra_discovered, *broad_subs]:
                    if extra.lower() not in {s.lower() for s in search_subs}:
                        search_subs.append(extra)

            cursors = _get_json_setting(db, "reddit_cursors")
            known_post_ids = set(
                db.scalars(select(SeenPost.external_post_id).where(SeenPost.platform == "reddit")).all()
            )
            fitness_core_subs = {
                "fitness_india", "indianfitness", "fitness", "homegym",
                "supplements", "loseit", "xxfitness", "workout", "running", "protein",
            }

            async def _fetch_sub_posts_and_comments(sub: str):
                collected: list[dict[str, Any]] = []
                before_cursor = cursors.get(sub.lower(), "")
                new_cursor: Optional[str] = None
                for _hop in range(2):
                    p_params: dict[str, Any] = {"subreddit": sub, "limit": 10, "sort": "desc"}
                    if before_cursor:
                        p_params["before"] = before_cursor
                    c_params: dict[str, Any] = {"subreddit": sub, "limit": 10, "sort": "desc"}

                    post_res, comm_res = await asyncio.gather(
                        client.get("https://arctic-shift.photon-reddit.com/api/posts/search", params=p_params),
                        client.get("https://arctic-shift.photon-reddit.com/api/comments/search", params=c_params)
                        if sub.lower() in fitness_core_subs or sub.lower() in {s.lower() for s in subs}
                        else asyncio.sleep(0, result=None),
                        return_exceptions=True,
                    )

                    rows = (
                        post_res.json().get("data", []) or []
                        if isinstance(post_res, httpx.Response) and post_res.status_code == 200
                        else []
                    )
                    oldest_utc: Optional[float] = None
                    added_here = 0
                    for d in rows:
                        utc = d.get("created_utc")
                        if utc:
                            f_utc = float(utc)
                            if oldest_utc is None or f_utc < oldest_utc:
                                oldest_utc = f_utc
                        author = d.get("author") or ""
                        pid = str(d.get("id") or "")
                        if not author or author in ("[deleted]", "AutoModerator") or "modteam" in author.lower():
                            continue
                        if pid in known_post_ids:
                            continue
                        title = (d.get("title") or "").strip()
                        body = (d.get("selftext") or "").strip()
                        text = f"{title}\n{body}".strip() if body else title
                        if sub.lower() not in fitness_core_subs and not any(w in text.lower() for w in fitness_filter):
                            continue
                        added_here += 1
                        permalink = d.get("permalink") or f"/r/{sub}/comments/{pid}/"
                        collected.append(
                            {
                                "platform": "reddit",
                                "username": author,
                                "display_name": f"u/{author} (r/{sub})",
                                "profile_url": f"https://www.reddit.com/user/{author}",
                                "external_post_id": pid,
                                "post_url": f"https://www.reddit.com{permalink}",
                                "post_text": text,
                                "post_created_at": float(utc) if utc else None,
                            }
                        )

                    if isinstance(comm_res, httpx.Response) and comm_res.status_code == 200:
                        for cm in comm_res.json().get("data", []) or []:
                            author = cm.get("author") or ""
                            cid = str(cm.get("id") or "")
                            body = (cm.get("body") or "").strip()
                            if (
                                not author
                                or author in ("[deleted]", "AutoModerator")
                                or "modteam" in author.lower()
                                or len(body) < 35
                                or cid in known_post_ids
                            ):
                                continue
                            low_b = body.lower()
                            if any(w in low_b for w in fitness_filter) and any(iw in low_b for iw in intent_words):
                                permalink = cm.get("permalink") or ""
                                utc = cm.get("created_utc")
                                collected.append(
                                    {
                                        "platform": "reddit",
                                        "username": author,
                                        "display_name": f"u/{author} (r/{sub} comment)",
                                        "profile_url": f"https://www.reddit.com/user/{author}",
                                        "external_post_id": f"c_{cid}",
                                        "post_url": f"https://www.reddit.com{permalink}" if permalink else "",
                                        "post_text": body,
                                        "post_created_at": float(utc) if utc else None,
                                    }
                                )
                                added_here += 1

                    if oldest_utc is not None:
                        new_cursor = datetime.fromtimestamp(oldest_utc - 1, tz=timezone.utc).isoformat()
                        before_cursor = new_cursor
                    elif not rows:
                        new_cursor = ""
                        break
                    if added_here > 0:
                        break
                return sub, collected, new_cursor

            batches = await asyncio.gather(*[_fetch_sub_posts_and_comments(s) for s in search_subs[:8]])
            for sub, sub_items, next_c in batches:
                if next_c is not None:
                    if next_c == "":
                        cursors.pop(sub.lower(), None)
                    else:
                        cursors[sub.lower()] = next_c
                for it in sub_items:
                    if it["external_post_id"] not in seen_ids:
                        seen_ids.add(it["external_post_id"])
                        items.append(it)

            _save_json_setting(db, "reddit_cursors", cursors)
    except Exception as exc:
        return items, f"Reddit notice: {exc}"

    used_label = ", ".join(f"r/{s}" for s in search_subs[:4]) + (" + All Reddit" if search_all else "")
    return items, f"Reddit ({used_label}): {len(items)} posts & comments"


def _clean_keyword_terms(keywords: list[str]) -> list[str]:
    terms: list[str] = []
    for kw in keywords:
        cleaned = re.sub(r"[^A-Za-z0-9\s-]", "", kw).strip()
        if cleaned and cleaned.lower() not in {t.lower() for t in terms}:
            terms.append(cleaned)
    return terms or ["whey protein", "fitness", "home gym"]


async def _scrape_x_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    bearer_token: str,
    target_region: str = "India",
    page_offset: int = 1,
) -> tuple[list[dict[str, Any]], str]:
    is_india = target_region.lower() == "india"
    if bearer_token:
        kw_part = " OR ".join(keywords[:5] or ["whey protein", "creatine", "home gym"])
        region_part = (
            " (India OR Indian OR Bangalore OR Mumbai OR Delhi OR Pune OR Hyderabad)"
            if is_india
            else ""
        )
        query = f"({kw_part}) (recommend OR suggest OR \"looking for\" OR which){region_part} -is:retweet lang:en"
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
            return items, f"X (API v2): {len(items)} posts"
        except Exception as exc:
            return [], f"X error: {exc}"

    terms = _clean_keyword_terms(keywords)
    region_kw = " india" if is_india else ""
    queries = [
        f"site:x.com suggest protein powder{region_kw}",
        f"site:x.com suggest {terms[0]}{region_kw}",
        f"site:x.com recommend creatine{region_kw}",
    ]
    items = []
    seen_ids: set[str] = set()
    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset):
            m = re.match(r"https?://(?:x|twitter)\.com/([A-Za-z0-9_]+)/status/(\d+)", real)
            if not m:
                continue
            handle, status_id = m.group(1), m.group(2)
            if handle.lower() in ("status", "i", "search", "home", "explore") or status_id in seen_ids:
                continue
            post_text = snippet or title
            if not _is_relevant_social_buyer_text(post_text):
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
                    "post_created_at": extract_x_snowflake_iso(status_id) or parse_snippet_datetime(snippet),
                }
            )
    return items, f"X ({target_region}): {len(items)} relevant posts"


async def _scrape_instagram_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    instagram_token: str = "",
    instagram_user_id: str = "",
    apify_token: str = "",
    dataset_ids: Optional[list[str]] = None,
    target_region: str = "India",
    page_offset: int = 1,
) -> tuple[list[dict[str, Any]], str]:
    if instagram_token and instagram_user_id:
        items: list[dict[str, Any]] = []
        tags = [re.sub(r"[^a-zA-Z0-9]", "", kw.lower()) for kw in keywords[:2]] or ["wheyprotein", "homegym"]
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
                    params={
                        "user_id": instagram_user_id,
                        "fields": "id,caption,permalink,timestamp",
                        "limit": min(25, limit * 2),
                        "access_token": instagram_token,
                    },
                )
                if mr.status_code == 200:
                    for media in mr.json().get("data", []):
                        caption = (media.get("caption") or "").strip()
                        if not _is_relevant_social_buyer_text(caption):
                            continue
                        mid = str(media.get("id") or "")
                        items.append(
                            {
                                "platform": "instagram",
                                "username": f"ig_post_{mid[-8:]}",
                                "display_name": f"Instagram #{tag}",
                                "external_post_id": f"ig_{mid}",
                                "post_url": media.get("permalink") or "",
                                "post_text": caption,
                                "post_created_at": media.get("timestamp") or "",
                            }
                        )
            if items:
                return items, f"Instagram Graph API: {len(items)} buyer posts"
        except Exception:
            pass

    if apify_token and dataset_ids:
        rows, msg = await _scrape_apify_async(client, apify_token, dataset_ids, limit, filter_platform="instagram")
        if rows:
            return rows, msg

    terms = _clean_keyword_terms(keywords)
    region_kw = " india" if target_region.lower() == "india" else ""
    queries = [
        f"site:instagram.com/p looking for whey",
        f"site:instagram.com/p suggest {terms[0]}{region_kw}",
    ]
    reserved = {"p", "reel", "reels", "explore", "popular", "accounts", "stories", "tv", "tags", "about"}
    items = []
    seen_ids: set[str] = set()

    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset):
            if "instagram.com/" not in real.lower():
                continue
            parsed = urlparse(real)
            parts = [p for p in parsed.path.split("/") if p]
            if not parts or parts[0].lower() in ("popular", "explore", "accounts", "tags"):
                continue

            clean_text = snippet or title
            if not _is_relevant_social_buyer_text(clean_text):
                continue

            handle = ""
            post_id = ""
            if parts[0].lower() not in reserved:
                handle = parts[0]
                post_id = parts[2] if len(parts) >= 3 and parts[1].lower() in ("p", "reel") else handle
            else:
                # Match "username on July 19, 2026:", " - username on ", "(@username)", or "Follow username"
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
                    "post_created_at": parse_snippet_datetime(snippet),
                }
            )

    return items, f"Instagram: {len(items)} relevant posts"


async def _scrape_threads_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    threads_token: str = "",
    target_region: str = "India",
    page_offset: int = 1,
) -> tuple[list[dict[str, Any]], str]:
    if threads_token:
        items: list[dict[str, Any]] = []
        try:
            for kw in (keywords[:3] or ["whey protein", "home workout"]):
                r = await client.get(
                    "https://graph.threads.net/v1.0/keyword_search",
                    params={
                        "q": kw,
                        "search_type": "RECENT",
                        "fields": "id,text,username,permalink,timestamp",
                        "limit": min(25, limit * 2),
                        "access_token": threads_token,
                    },
                )
                if r.status_code != 200:
                    continue
                for post in r.json().get("data", []):
                    text = (post.get("text") or "").strip()
                    handle = (post.get("username") or "").strip()
                    pid = str(post.get("id") or "")
                    if not handle or not _is_relevant_social_buyer_text(text):
                        continue
                    items.append(
                        {
                            "platform": "threads",
                            "username": handle,
                            "display_name": handle,
                            "profile_url": f"https://www.threads.com/@{handle}",
                            "external_post_id": f"th_{pid}",
                            "post_url": post.get("permalink") or f"https://www.threads.com/@{handle}",
                            "post_text": text,
                            "post_created_at": post.get("timestamp") or "",
                        }
                    )
            if items:
                return items, f"Threads Official API: {len(items)} relevant posts"
        except Exception:
            pass

    terms = _clean_keyword_terms(keywords)
    queries = [
        f"(site:threads.net OR site:threads.com) recommend {terms[0]}",
        f"(site:threads.net OR site:threads.com) looking for protein",
        f"(site:threads.net OR site:threads.com) home workout suggest",
    ]
    items = []
    seen_ids: set[str] = set()
    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset):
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
            if not _is_relevant_social_buyer_text(clean_text):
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
                    "post_created_at": parse_snippet_datetime(snippet),
                }
            )

    return items, f"Threads: {len(items)} relevant posts"


async def _scrape_facebook_async(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    keywords: list[str],
    limit: int,
    apify_token: str = "",
    dataset_ids: Optional[list[str]] = None,
    target_region: str = "India",
    page_offset: int = 1,
) -> tuple[list[dict[str, Any]], str]:
    if apify_token and dataset_ids:
        rows, msg = await _scrape_apify_async(client, apify_token, dataset_ids, limit, filter_platform="facebook")
        if rows:
            return rows, msg

    terms = _clean_keyword_terms(keywords)
    queries = [
        f"site:facebook.com/groups suggest {terms[0]}",
        f"site:facebook.com/groups recommend home workout",
    ]
    reserved = {"groups", "share", "watch", "marketplace", "events", "pages", "hashtag", "login", "help", "policies"}
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for q in queries:
        for real, title, snippet in await _web_search_algos(client, sem, q, offset_start=page_offset):
            if "facebook.com/" not in real.lower() or "business.facebook.com" in real.lower():
                continue
            clean_text = snippet or title
            if not _is_relevant_social_buyer_text(clean_text):
                continue
            parsed = urlparse(real)
            parts = [p for p in parsed.path.split("/") if p]
            if not parts:
                continue
            if parts[0].lower() == "groups" and len(parts) >= 2:
                handle = f"group_{parts[1]}"
                post_id = parts[3] if len(parts) >= 4 else parts[1]
                display_name = "Facebook Fitness Group"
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
                    "post_created_at": parse_snippet_datetime(snippet),
                }
            )

    return items, f"Facebook Groups: {len(items)} relevant posts"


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
    try:
        responses = await asyncio.gather(
            *[
                client.get(
                    f"https://api.apify.com/v2/datasets/{dsid.strip()}/items",
                    params={"token": apify_token, "limit": limit * 2},
                )
                for dsid in dataset_ids
                if dsid.strip()
            ],
            return_exceptions=True,
        )
        for r in responses:
            if not (isinstance(r, httpx.Response) and r.status_code == 200):
                continue
            for row in r.json():
                url_str = str(row.get("url") or "")
                plat = normalize_platform(
                    row.get("platform")
                    or (
                        "instagram"
                        if "instagram.com" in url_str
                        else (
                            "threads"
                            if "threads." in url_str
                            else ("facebook" if "facebook.com" in url_str else "x")
                        )
                    )
                )
                if filter_platform and plat != filter_platform:
                    continue
                username = row.get("ownerUsername") or row.get("authorMeta", {}).get("name") or row.get("username") or ""
                text = row.get("caption") or row.get("text") or row.get("title") or ""
                if not username or not text:
                    continue
                items.append(
                    {
                        "platform": plat,
                        "username": str(username),
                        "display_name": str(row.get("ownerFullName") or username),
                        "external_post_id": str(row.get("id") or row.get("shortCode") or ""),
                        "post_url": url_str,
                        "post_text": str(text),
                        "post_created_at": row.get("timestamp") or row.get("createTimeISO") or "",
                    }
                )
    except Exception as exc:
        return [], f"Apify error: {exc}"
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
) -> tuple[ScrapeRun, list[Customer]]:
    """Run Reddit, Instagram, X, Threads, and Facebook scrapers concurrently with rate control."""
    norm_platforms = [normalize_platform(p) for p in platforms]
    target_region = settings.get("target_region", "India")
    sub_list = reddit_subreddits if reddit_subreddits is not None else settings.get("reddit_subreddits")
    search_all_flag = reddit_search_all if reddit_search_all is not None else bool(settings.get("reddit_search_all", True))

    search_offsets = _get_json_setting(db, "search_page_offsets")
    sem = asyncio.Semaphore(4)

    async def _bounded(plat_name: str, coro):
        try:
            return await asyncio.wait_for(coro, timeout=8.5)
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
                            target_region=target_region,
                            custom_subreddits=sub_list,
                            search_all=search_all_flag,
                        ),
                    )
                )
            elif plat == "x":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_x_async(
                            shared_client,
                            sem,
                            keywords,
                            limit_per_platform,
                            settings.get("x_bearer_token", ""),
                            target_region=target_region,
                            page_offset=offset,
                        ),
                    )
                )
            elif plat == "instagram":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_instagram_async(
                            shared_client,
                            sem,
                            keywords=keywords,
                            limit=limit_per_platform,
                            instagram_token=settings.get("instagram_access_token", ""),
                            instagram_user_id=settings.get("instagram_user_id", ""),
                            apify_token=settings.get("apify_token", ""),
                            dataset_ids=settings.get("apify_dataset_ids", []),
                            target_region=target_region,
                            page_offset=offset,
                        ),
                    )
                )
            elif plat == "threads":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_threads_async(
                            shared_client,
                            sem,
                            keywords=keywords,
                            limit=limit_per_platform,
                            threads_token=settings.get("threads_access_token", ""),
                            target_region=target_region,
                            page_offset=offset,
                        ),
                    )
                )
            elif plat == "facebook":
                tasks.append(
                    _bounded(
                        plat,
                        _scrape_facebook_async(
                            shared_client,
                            sem,
                            keywords=keywords,
                            limit=limit_per_platform,
                            apify_token=settings.get("apify_token", ""),
                            dataset_ids=settings.get("apify_dataset_ids", []),
                            target_region=target_region,
                            page_offset=offset,
                        ),
                    )
                )

        results = await asyncio.gather(*tasks, return_exceptions=True) if tasks else []

    # Advance web search offsets cleanly so consecutive clicks inspect deeper pages
    for plat in norm_platforms:
        if plat in ("x", "instagram", "threads", "facebook"):
            curr_off = int(search_offsets.get(plat, 1) or 1)
            search_offsets[plat] = 11 if curr_off == 1 else 1
    _save_json_setting(db, "search_page_offsets", search_offsets)

    per_platform_batches: list[list[dict[str, Any]]] = []
    notes: list[str] = []
    products = db.scalars(select(Product).where(Product.active.is_(True))).all()
    effective_min = max(35, min_intent_score)

    for res in results:
        if isinstance(res, BaseException):
            notes.append(f"Connector warning: {res}")
            continue
        rows, msg = res
        if rows:
            scored_rows = []
            for row in rows:
                sc = analyze_lead(
                    username=row.get("username", ""),
                    display_name=row.get("display_name", ""),
                    post_text=row.get("post_text", ""),
                    target_keywords=keywords,
                    products=products,
                )["intent_score"]
                if sc >= effective_min:
                    scored_rows.append((sc, row))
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
    """Synchronous convenience wrapper around `run_live_scrape_async`."""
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
