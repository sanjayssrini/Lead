"""Multi-platform social scout engine with atomic permanent post & user deduplication."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from itertools import zip_longest
from typing import Any, Optional
from urllib.parse import quote, urlparse, urlunparse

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
        "bsky": "bluesky",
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


def build_profile_url(platform: str, username: str, fallback: str = "") -> str:
    if fallback:
        return fallback
    handle = username.lstrip("@")
    plat = normalize_platform(platform)
    mapping = {
        "instagram": f"https://www.instagram.com/{handle}/",
        "x": f"https://x.com/{handle}",
        "reddit": f"https://www.reddit.com/user/{handle}",
        "tiktok": f"https://www.tiktok.com/@{handle}",
        "facebook": f"https://www.facebook.com/{handle}",
        "linkedin": f"https://www.linkedin.com/in/{handle}/",
        "threads": f"https://www.threads.net/@{handle}",
        "bluesky": f"https://bsky.app/profile/{handle}",
    }
    return mapping.get(plat, "")


def build_dm_url(
    platform: str,
    username: str,
    user_external_id: str = "",
    profile_url: str = "",
    post_url: str = "",
) -> str:
    """Build the best direct DM / Messaging destination URL for each social platform."""
    plat = normalize_platform(platform)
    handle = username.lstrip("@")
    if plat == "instagram":
        return f"https://ig.me/m/{handle}"
    if plat == "facebook":
        return f"https://m.me/{handle}"
    if plat == "reddit":
        return f"https://www.reddit.com/message/compose/?to={quote(handle)}"
    if plat == "x":
        if user_external_id and user_external_id.isdigit():
            return f"https://x.com/messages/compose?recipient_id={user_external_id}"
        return f"https://x.com/{handle}"
    if plat == "tiktok":
        return f"https://www.tiktok.com/@{handle}"
    if plat == "linkedin":
        return profile_url or f"https://www.linkedin.com/in/{handle}/"
    if plat == "threads":
        return f"https://www.threads.net/@{handle}"
    if plat == "bluesky":
        return profile_url or f"https://bsky.app/profile/{handle}"
    if plat in ("mastodon", "lemmy"):
        return profile_url or post_url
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
) -> tuple[ScrapeRun, list[Customer]]:
    """
    Atomically deduplicate and store candidate leads.

    Guarantee: Once a post (platform + external_post_id OR canonical URL) OR a user
    (platform + normalized username / user_external_id) has been scraped into the system,
    neither that post nor that user will EVER be scraped again—even if their card is
    later marked rejected or deleted.
    """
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
                        summary=f"Captured from {platform.title()} ({mode}) · Intent {analysis['intent_score']}/100",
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
# Live Public Platform Scrapers
# ---------------------------------------------------------------------------

def _get_reddit_cursors(db: Session) -> dict[str, str]:
    row = db.get(AppSetting, "reddit_cursors")
    if not row:
        return {}
    try:
        val = json.loads(row.value_json or "{}")
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


def _save_reddit_cursors(db: Session, cursors: dict[str, str]) -> None:
    row = db.get(AppSetting, "reddit_cursors")
    if row is None:
        row = AppSetting(key="reddit_cursors", value_json=json.dumps(cursors))
        db.add(row)
    else:
        row.value_json = json.dumps(cursors)
    db.flush()


def _discover_subreddits_across_reddit(
    client: httpx.Client, keywords: list[str], existing: list[str]
) -> list[str]:
    """Use Arctic Shift subreddit discovery to expand across Reddit based on active keywords."""
    discovered: list[str] = []
    seen_lower = {s.lower() for s in existing}
    skip_tokens = ("nsfw", "circlejerk", "meme", "porn", "gonewild", "stock", "cricket")
    prefixes = []
    for kw in keywords[:4]:
        tok = re.sub(r"[^a-zA-Z]", "", kw.split()[0].lower())
        if len(tok) >= 4 and tok not in prefixes:
            prefixes.append(tok)
    for fallback in ("fitness", "workout", "protein", "supplements"):
        if fallback not in prefixes:
            prefixes.append(fallback)

    for pfx in prefixes[:3]:
        try:
            r = client.get(
                "https://arctic-shift.photon-reddit.com/api/subreddits/search",
                params={"subreddit_prefix": pfx, "limit": 5},
            )
            if r.status_code != 200:
                continue
            for sub in r.json().get("data", []) or []:
                name = sub.get("display_name") or ""
                if not name or sub.get("over18") or any(t in name.lower() for t in skip_tokens):
                    continue
                if name.lower() not in seen_lower:
                    seen_lower.add(name.lower())
                    discovered.append(name)
        except Exception:
            continue
    return discovered[:4]


def _scrape_reddit(
    db: Session,
    keywords: list[str],
    limit: int,
    client_id: str = "",
    client_secret: str = "",
    target_region: str = "India",
    custom_subreddits: Optional[list[str]] = None,
    search_all: bool = True,
) -> tuple[list[dict[str, Any]], str]:
    """
    Fetch Reddit posts from client-configured subreddits + optionally across entire Reddit,
    walking `before` pagination cursors cleanly so each run yields ~10 fresh unseen posts.
    """
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    is_india = target_region.lower() == "india"

    default_subs = (
        ["Fitness_India", "indianfitness", "TwoXIndia", "Fitness", "homegym", "Supplements"]
        if is_india
        else ["Fitness", "homegym", "Supplements", "loseit", "xxfitness", "running"]
    )
    subs: list[str] = []
    for raw_sub in (custom_subreddits if custom_subreddits is not None and len(custom_subreddits) > 0 else default_subs):
        cleaned = normalize_subreddit(raw_sub)
        if cleaned and cleaned.lower() not in {s.lower() for s in subs}:
            subs.append(cleaned)

    fitness_filter = (
        "fitness", "protein", "whey", "creatine", "gym", "workout", "weight",
        "dumbbell", "dumbbells", "kettlebell", "bands", "preworkout", "pre-workout",
        "running", "fat loss", "calorie", "diet", "supplement", "sore", "recovery",
        "yoga", "pilates", "cardio", "muscle", "strength",
    )

    try:
        with httpx.Client(timeout=12, headers={"User-Agent": "StrideDesk-Scout/1.0"}) as client:
            if client_id and client_secret:
                oauth_headers = {"User-Agent": "python:stridedesk:v1.0 (by /u/stridedesk_app)"}
                query = " OR ".join(keywords[:4]) if keywords else "protein OR workout OR creatine"
                auth_r = client.post(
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
                    params = {"q": query, "sort": "new", "limit": min(25, max(10, limit))}
                    if not search_all:
                        params["restrict_sr"] = "on"
                    r = client.get(target_url, headers=oauth_headers, params=params)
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
                        return items[:limit], f"Reddit OAuth ({scope_desc}): fetched {len(items)} posts"

            # Public Arctic Shift discovery: custom subreddits + optional Reddit-wide expansion
            search_subs = list(subs)
            if search_all:
                broad_subs = (
                    ["indiasocial", "AskIndia", "bangalore", "mumbai", "delhi", "WeightLossAdvice", "running"]
                    if is_india
                    else ["WeightLossAdvice", "nutrition", "running", "gainit", "bodyweightfitness"]
                )
                extra_discovered = _discover_subreddits_across_reddit(client, keywords, search_subs)
                for extra in [*extra_discovered, *broad_subs]:
                    if extra.lower() not in {s.lower() for s in search_subs}:
                        search_subs.append(extra)

            cursors = _get_reddit_cursors(db)
            known_post_ids = set(
                db.scalars(select(SeenPost.external_post_id).where(SeenPost.platform == "reddit")).all()
            )
            fitness_core_subs = {"fitness_india", "indianfitness", "fitness", "homegym", "supplements", "loseit", "xxfitness", "workout", "running", "protein"}

            # Interleave across subreddits with pagination cursors (fetch 10 at a time per sub page)
            for sub in search_subs[:8]:
                if len(items) >= max(limit * 2, 16):
                    break
                before_cursor = cursors.get(sub.lower(), "")
                for _hop in range(2):
                    params: dict[str, Any] = {"subreddit": sub, "limit": 10, "sort": "desc"}
                    if before_cursor:
                        params["before"] = before_cursor
                    r = client.get("https://arctic-shift.photon-reddit.com/api/posts/search", params=params)
                    if r.status_code != 200:
                        break
                    rows = r.json().get("data", []) or []
                    if not rows:
                        # Reset cursor back to latest if we hit bottom
                        cursors.pop(sub.lower(), None)
                        break

                    oldest_utc: Optional[float] = None
                    added_this_page = 0
                    for d in rows:
                        utc = d.get("created_utc")
                        if utc:
                            f_utc = float(utc)
                            if oldest_utc is None or f_utc < oldest_utc:
                                oldest_utc = f_utc
                        author = d.get("author") or ""
                        pid = str(d.get("id") or "")
                        if not author or author in ("[deleted]", "AutoModerator") or pid in seen_ids or pid in known_post_ids:
                            continue
                        title = (d.get("title") or "").strip()
                        body = (d.get("selftext") or "").strip()
                        text = f"{title}\n{body}".strip() if body else title
                        if sub.lower() not in fitness_core_subs and not any(w in text.lower() for w in fitness_filter):
                            continue
                        seen_ids.add(pid)
                        added_this_page += 1
                        permalink = d.get("permalink") or f"/r/{sub}/comments/{pid}/"
                        items.append(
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
                    if oldest_utc is not None:
                        before_iso = datetime.fromtimestamp(oldest_utc - 1, tz=timezone.utc).isoformat()
                        cursors[sub.lower()] = before_iso
                        before_cursor = before_iso
                    if added_this_page > 0:
                        break

            _save_reddit_cursors(db, cursors)
    except Exception as exc:
        return items, f"Reddit connector notice: {exc}"

    used_label = ", ".join(f"r/{s}" for s in search_subs[:4]) + (" + Reddit-wide" if search_all else "")
    return items, f"Reddit ({used_label}): fetched {len(items)} posts"


def _scrape_bluesky(
    keywords: list[str], limit: int, target_region: str = "India"
) -> tuple[list[dict[str, Any]], str]:
    """Fetch public fitness posts from Bluesky custom feeds and fitness creators."""
    items: list[dict[str, Any]] = []
    headers = {"User-Agent": "StrideDesk-Scout/1.0"}
    base = "https://public.api.bsky.app/xrpc"
    seen_uris: set[str] = set()
    actor_queries = (
        ["india fitness", "fitness india", *(keywords[:1] or ["protein"])]
        if target_region.lower() == "india"
        else (keywords[:2] or ["fitness"])
    )

    with httpx.Client(headers=headers, timeout=10) as client:
        try:
            feeds_r = client.get(
                f"{base}/app.bsky.unspecced.getPopularFeedGenerators",
                params={"query": "fitness", "limit": 3},
            )
            if feeds_r.status_code == 200:
                for fg in feeds_r.json().get("feeds", []):
                    feed_uri = fg.get("uri")
                    if not feed_uri:
                        continue
                    posts_r = client.get(
                        f"{base}/app.bsky.feed.getFeed",
                        params={"feed": feed_uri, "limit": min(15, max(10, limit))},
                    )
                    if posts_r.status_code == 200:
                        for entry in posts_r.json().get("feed", []):
                            post = entry.get("post", {})
                            uri = post.get("uri", "")
                            if not uri or uri in seen_uris:
                                continue
                            seen_uris.add(uri)
                            parsed = _parse_bsky_post(post)
                            if parsed:
                                items.append(parsed)
        except Exception:
            pass

        if len(items) < limit:
            for query in actor_queries[:2]:
                try:
                    act_r = client.get(
                        f"{base}/app.bsky.actor.searchActors",
                        params={"q": query, "limit": 5},
                    )
                    if act_r.status_code != 200:
                        continue
                    for actor in act_r.json().get("actors", [])[:4]:
                        did = actor.get("did")
                        if not did:
                            continue
                        af_r = client.get(
                            f"{base}/app.bsky.feed.getAuthorFeed",
                            params={"actor": did, "limit": 4},
                        )
                        if af_r.status_code == 200:
                            for entry in af_r.json().get("feed", []):
                                post = entry.get("post", {})
                                uri = post.get("uri", "")
                                if not uri or uri in seen_uris:
                                    continue
                                seen_uris.add(uri)
                                parsed = _parse_bsky_post(post)
                                if parsed:
                                    items.append(parsed)
                except Exception:
                    continue

    return items[: max(limit, 10)], f"Bluesky: fetched {len(items)} public posts"


def _parse_bsky_post(post: dict[str, Any]) -> Optional[dict[str, Any]]:
    author = post.get("author") or {}
    record = post.get("record") or {}
    text = (record.get("text") or "").strip()
    handle = (author.get("handle") or "").strip()
    uri = post.get("uri", "")
    if not text or not handle or not uri:
        return None
    rkey = uri.rsplit("/", 1)[-1]
    post_url = f"https://bsky.app/profile/{handle}/post/{rkey}"
    return {
        "platform": "bluesky",
        "username": handle,
        "user_external_id": author.get("did", ""),
        "display_name": author.get("displayName") or handle,
        "avatar_url": author.get("avatar") or "",
        "profile_url": f"https://bsky.app/profile/{handle}",
        "external_post_id": uri,
        "post_url": post_url,
        "post_text": text,
        "post_created_at": record.get("createdAt") or "",
    }


def _scrape_mastodon(keywords: list[str], limit: int) -> tuple[list[dict[str, Any]], str]:
    """Fetch public fitness hashtag timelines from mastodon.social."""
    tags = []
    for kw in keywords:
        cleaned = re.sub(r"[^a-zA-Z0-9]", "", kw.lower())
        if cleaned and cleaned not in tags:
            tags.append(cleaned)
    for fallback in ("fitness", "workout", "gym", "homegym", "running", "weightloss"):
        if fallback not in tags:
            tags.append(fallback)

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    headers = {"User-Agent": "StrideDesk-Scout/1.0"}
    with httpx.Client(headers=headers, timeout=10) as client:
        for tag in tags[:4]:
            try:
                r = client.get(
                    f"https://mastodon.social/api/v1/timelines/tag/{tag}",
                    params={"limit": min(15, max(10, limit))},
                )
                if r.status_code != 200:
                    continue
                for status in r.json():
                    sid = str(status.get("id") or "")
                    if not sid or sid in seen_ids:
                        continue
                    acct = status.get("account") or {}
                    if acct.get("bot"):
                        continue
                    raw_html = status.get("content") or ""
                    text = BeautifulSoup(raw_html, "html.parser").get_text(" ", strip=True)
                    username = acct.get("acct") or acct.get("username") or ""
                    if not text or not username:
                        continue
                    seen_ids.add(sid)
                    items.append(
                        {
                            "platform": "mastodon",
                            "username": username,
                            "user_external_id": str(acct.get("id") or ""),
                            "display_name": acct.get("display_name") or username,
                            "avatar_url": acct.get("avatar") or "",
                            "profile_url": acct.get("url") or "",
                            "external_post_id": sid,
                            "post_url": status.get("url") or "",
                            "post_text": text,
                            "post_created_at": status.get("created_at") or "",
                        }
                    )
            except Exception:
                continue

    return items[: max(limit, 10)], f"Mastodon: fetched {len(items)} public posts"


def _scrape_lemmy(keywords: list[str], limit: int) -> tuple[list[dict[str, Any]], str]:
    """Fetch public fitness discussions via Lemmy's open v3 search API."""
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    headers = {"User-Agent": "StrideDesk-Scout/1.0"}
    queries = keywords[:3] or ["fitness", "protein", "workout"]

    with httpx.Client(headers=headers, timeout=10) as client:
        for q in queries:
            try:
                r = client.get(
                    "https://lemmy.world/api/v3/search",
                    params={"q": q, "type_": "Posts", "sort": "New", "limit": min(15, max(10, limit))},
                )
                if r.status_code != 200:
                    continue
                for entry in r.json().get("posts", []):
                    post = entry.get("post") or {}
                    creator = entry.get("creator") or {}
                    pid = str(post.get("id") or "")
                    if not pid or pid in seen_ids or creator.get("bot_account"):
                        continue
                    title = (post.get("name") or "").strip()
                    body = (post.get("body") or "").strip()
                    text = f"{title}\n{body}".strip() if body else title
                    username = creator.get("name") or ""
                    if not text or not username:
                        continue
                    seen_ids.add(pid)
                    items.append(
                        {
                            "platform": "lemmy",
                            "username": username,
                            "user_external_id": str(creator.get("id") or ""),
                            "display_name": creator.get("display_name") or username,
                            "avatar_url": creator.get("avatar") or "",
                            "profile_url": creator.get("actor_id") or f"https://lemmy.world/u/{username}",
                            "external_post_id": pid,
                            "post_url": post.get("ap_id") or "",
                            "post_text": text,
                            "post_created_at": post.get("published") or "",
                        }
                    )
            except Exception:
                continue

    return items[: max(limit, 10)], f"Lemmy: fetched {len(items)} public posts"


def _scrape_x(
    keywords: list[str], limit: int, bearer_token: str, target_region: str = "India"
) -> tuple[list[dict[str, Any]], str]:
    """
    Fetch public X (Twitter) fitness posts via official X API v2 (when Bearer token is configured)
    or via public web search indexing (extracting exact post time from Snowflake status ID).
    """
    is_india = target_region.lower() == "india"
    if bearer_token:
        kw_part = " OR ".join(keywords[:5] or ["whey protein", "creatine", "home gym"])
        region_part = " (India OR Indian OR Bangalore OR Mumbai OR Delhi OR Pune OR Hyderabad)" if is_india else ""
        query = f"({kw_part}){region_part} -is:retweet lang:en"
        items: list[dict[str, Any]] = []
        try:
            r = httpx.get(
                "https://api.x.com/2/tweets/search/recent",
                headers={"Authorization": f"Bearer {bearer_token}"},
                params={
                    "query": query,
                    "max_results": max(10, min(50, limit)),
                    "tweet.fields": "created_at,author_id",
                    "expansions": "author_id",
                    "user.fields": "username,name,profile_image_url",
                },
                timeout=10,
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
            return items, f"X (API v2): fetched {len(items)} posts"
        except Exception as exc:
            return [], f"X connector error: {exc}"

    items = []
    seen_ids: set[str] = set()
    top_kws = " OR ".join(keywords[:3] or ["whey protein", "creatine", "home gym"])
    region_kw = " india" if is_india else ""
    ddg_query = f"site:x.com inurl:status ({top_kws}){region_kw}"
    try:
        r = httpx.post(
            "https://lite.duckduckgo.com/lite/",
            data={"q": ddg_query},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
            timeout=10,
        )
        if r.status_code == 202:
            return [], "X public search rate-limited (HTTP 202) — retry shortly, add X Bearer Token in Setup, or use Quick Capture."
        if r.status_code != 200:
            return [], f"X public search returned HTTP {r.status_code}."

        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.select("a.result-link"):
            href = (a.get("href") or "").strip()
            m = re.match(r"https?://(?:x|twitter)\.com/([A-Za-z0-9_]+)/status/(\d+)", href)
            if not m:
                continue
            handle, status_id = m.group(1), m.group(2)
            if handle.lower() in ("status", "i", "search", "home", "explore") or status_id in seen_ids:
                continue
            seen_ids.add(status_id)
            title = a.get_text(" ", strip=True)
            tr = a.find_parent("tr")
            snip_tr = tr.find_next_sibling("tr") if tr else None
            snippet = snip_tr.get_text(" ", strip=True) if snip_tr else ""
            display_name = handle
            if " on X:" in title:
                display_name = title.split(" on X:", 1)[0].strip() or handle
            items.append(
                {
                    "platform": "x",
                    "username": handle,
                    "display_name": display_name,
                    "profile_url": f"https://x.com/{handle}",
                    "external_post_id": status_id,
                    "post_url": f"https://x.com/{handle}/status/{status_id}",
                    "post_text": snippet or title,
                    "post_created_at": extract_x_snowflake_iso(status_id),
                }
            )
            if len(items) >= limit:
                break
    except Exception as exc:
        return [], f"X public discovery notice: {exc}"

    return items, f"X ({target_region} public index): fetched {len(items)} posts"


def _scrape_apify(apify_token: str, dataset_ids: list[str], limit: int) -> tuple[list[dict[str, Any]], str]:
    if not apify_token or not dataset_ids:
        return [], "Instagram/TikTok/Facebook: connect an Apify Dataset or use Quick Capture / Bookmarklet."
    items: list[dict[str, Any]] = []
    try:
        with httpx.Client(timeout=12) as client:
            for dsid in dataset_ids:
                dsid = dsid.strip()
                if not dsid:
                    continue
                r = client.get(
                    f"https://api.apify.com/v2/datasets/{dsid}/items",
                    params={"token": apify_token, "limit": limit},
                )
                if r.status_code != 200:
                    continue
                for row in r.json():
                    plat = normalize_platform(
                        row.get("platform") or ("instagram" if "instagram.com" in str(row.get("url", "")) else "tiktok")
                    )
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
                            "post_url": str(row.get("url") or ""),
                            "post_text": str(text),
                            "post_created_at": row.get("timestamp") or row.get("createTimeISO") or "",
                        }
                    )
    except Exception as exc:
        return [], f"Apify import error: {exc}"
    return items, f"Apify datasets: fetched {len(items)} posts"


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
    """Execute live discovery across requested platforms, fetching `limit_per_platform` (default 10) at a time."""
    per_platform_batches: list[list[dict[str, Any]]] = []
    notes: list[str] = []
    norm_platforms = [normalize_platform(p) for p in platforms]
    target_region = settings.get("target_region", "India")
    sub_list = reddit_subreddits if reddit_subreddits is not None else settings.get("reddit_subreddits")
    search_all_flag = reddit_search_all if reddit_search_all is not None else bool(settings.get("reddit_search_all", True))

    for plat in norm_platforms:
        if plat == "reddit":
            rows, msg = _scrape_reddit(
                db=db,
                keywords=keywords,
                limit=limit_per_platform,
                client_id=settings.get("reddit_client_id", ""),
                client_secret=settings.get("reddit_client_secret", ""),
                target_region=target_region,
                custom_subreddits=sub_list,
                search_all=search_all_flag,
            )
        elif plat == "x":
            rows, msg = _scrape_x(
                keywords,
                limit_per_platform,
                settings.get("x_bearer_token", ""),
                target_region=target_region,
            )
        elif plat == "bluesky":
            rows, msg = _scrape_bluesky(keywords, limit_per_platform, target_region=target_region)
        elif plat == "mastodon":
            rows, msg = _scrape_mastodon(keywords, limit_per_platform)
        elif plat == "lemmy":
            rows, msg = _scrape_lemmy(keywords, limit_per_platform)
        elif plat in ("instagram", "tiktok", "facebook", "apify"):
            if settings.get("apify_token") and settings.get("apify_dataset_ids"):
                rows, msg = _scrape_apify(
                    settings.get("apify_token", ""),
                    settings.get("apify_dataset_ids", []),
                    limit_per_platform,
                )
            else:
                rows, msg = (
                    [],
                    f"{plat.title()}: gated platform — use Quick Capture, Bookmarklet, or Apify Dataset in Setup.",
                )
        else:
            rows, msg = [], f"{plat}: unsupported live scraper (use Quick Capture)."

        if rows:
            per_platform_batches.append(rows)
        notes.append(msg)

    # Interleave across platforms so each batch of 10 leads stays balanced across active networks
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
        min_intent_score=min_intent_score,
        tone=settings.get("default_dm_tone", "friendly"),
        client_name=settings.get("client_name", "Maya"),
        extra_notes=" | ".join(notes),
        max_insert=limit_per_platform,
    )
