"""Tests for official Meta (Threads, Instagram, Facebook Graph API) & X API v2 search connectors."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx

from backend.scraper import (
    _build_x_v2_query,
    _resolve_page_ids,
    _scrape_facebook_async,
    _scrape_instagram_async,
    _scrape_threads_async,
    _scrape_x_async,
    build_dm_url,
    run_live_scrape_async,
)


def _fresh_iso(hours_ago: int = 2) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_x_v2_official_api_uses_location_field_and_enforces_query_limit():
    q = _build_x_v2_query(
        ["weight loss", "belly fat", "formula 1", "afresh", "skin booster", "joint pain"],
        ["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"],
    )
    assert len(q) <= 512
    assert "lang:en" not in q

    seen_requests: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((str(request.url), dict(request.headers)))
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "2065657123619697300",
                        "author_id": "998877",
                        "text": "Looking for good Formula 1 weight loss shake under 2500?",
                        "created_at": _fresh_iso(1),
                    }
                ],
                "includes": {
                    "users": [
                        {
                            "id": "998877",
                            "username": "karthik_blr",
                            "name": "Karthik R",
                            "location": "Whitefield, Bengaluru",
                            "description": "Runner in Karnataka",
                            "profile_image_url": "https://pbs.twimg.com/a.jpg",
                        }
                    ]
                },
            },
        )

    async def _run():
        sem = asyncio.Semaphore(2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cli:
            return await _scrape_x_async(
                cli,
                sem,
                keywords=["weight loss", "formula 1"],
                limit=10,
                bearer_token="tok_x_123",
                target_states=["Karnataka"],
                max_age_days=7,
                strict_official=True,
            )

    items, msg = asyncio.run(_run())
    assert len(seen_requests) == 1
    req_url, req_headers = seen_requests[0]
    assert req_url.startswith("https://api.x.com/2/tweets/search/recent")
    assert req_headers.get("authorization") == "Bearer tok_x_123"
    qs = parse_qs(urlparse(req_url).query)
    assert "location" in qs["user.fields"][0]
    assert "start_time" in qs
    assert "Official API v2" in msg
    assert len(items) == 1
    assert items[0]["username"] == "karthik_blr"
    assert "Whitefield, Bengaluru" in items[0]["source_hint"]


def test_threads_official_keyword_search_api_used_and_errors_surfaced():
    calls: list[str] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "178900112233",
                        "text": "Vanakkam Chennai friends — anyone tried Afresh tea for 3pm fatigue?",
                        "media_type": "TEXT_POST",
                        "permalink": "https://www.threads.com/@divya_tn/post/ABC123",
                        "timestamp": _fresh_iso(3),
                        "username": "divya_tn",
                    }
                ]
            },
        )

    async def _run_ok():
        sem = asyncio.Semaphore(2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as cli:
            return await _scrape_threads_async(
                cli,
                sem,
                keywords=["afresh"],
                limit=10,
                threads_token="th_tok_abc",
                target_states=["Tamil Nadu"],
                max_age_days=7,
            )

    items, msg = asyncio.run(_run_ok())
    assert any(u.startswith("https://graph.threads.net/v1.0/keyword_search") for u in calls)
    qs = parse_qs(urlparse(calls[0]).query)
    assert qs["search_type"][0] == "RECENT"
    assert qs["search_mode"][0] == "KEYWORD"
    assert "Meta Official API" in msg
    assert len(items) == 1
    assert items[0]["username"] == "divya_tn"
    assert items[0]["post_url"] == "https://www.threads.com/@divya_tn/post/ABC123"

    def err_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"message": "Requires threads_keyword_search approval", "code": 10}},
        )

    async def _run_err():
        sem = asyncio.Semaphore(2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as cli:
            return await _scrape_threads_async(
                cli, sem, keywords=["afresh"], limit=5, threads_token="th_tok_bad"
            )

    err_items, err_msg = asyncio.run(_run_err())
    assert err_items == []
    assert "threads_keyword_search" in err_msg
    assert "App Review" in err_msg


def test_instagram_graph_api_cache_and_dm_url_permalink_fix():
    # Official Instagram hashtag search omits username; DM URL must fall back to permalink
    dm = build_dm_url(
        platform="instagram",
        username="ig_17840099",
        post_url="https://www.instagram.com/p/C9xyz123/",
    )
    assert dm == "https://www.instagram.com/p/C9xyz123/"

    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path
        requested_paths.append(path)
        if path.endswith("/ig_hashtag_search"):
            return httpx.Response(200, json={"data": [{"id": "hash_9001"}]})
        if "/recent_media" in path:
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "17840099",
                            "caption": "Kochi bridal prep — looking for marine collagen skin booster under 4000?",
                            "permalink": "https://www.instagram.com/p/KochiBridal1/",
                            "timestamp": _fresh_iso(4),
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"data": []})

    cache: dict[str, str] = {"chennaifitness": "hash_cached_chennai"}

    async def _run():
        sem = asyncio.Semaphore(2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cli:
            return await _scrape_instagram_async(
                cli,
                sem,
                keywords=["collagen"],
                limit=10,
                instagram_token="ig_tok_123",
                instagram_user_id="17841400001",
                target_states=["Tamil Nadu"],
                max_age_days=7,
                hashtag_cache=cache,
            )

    items, msg = asyncio.run(_run())
    assert "Meta Graph API v22.0" in msg
    assert "/v22.0/hash_cached_chennai/recent_media" in requested_paths
    # Cached hashtag should skip redundant /ig_hashtag_search call
    assert cache["collagen"] == "hash_9001"
    assert len(items) == 1
    assert items[0]["post_url"] == "https://www.instagram.com/p/KochiBridal1/"


def test_facebook_graph_api_scans_pages_and_buyer_comments():
    assert _resolve_page_ids(["https://www.facebook.com/ChennaiRunners/", "991122"]) == [
        "ChennaiRunners",
        "991122",
    ]
    dm_page = build_dm_url(
        platform="facebook",
        username="fb_comment_cm_1",
        post_url="https://www.facebook.com/ChennaiRunners/posts/p1",
    )
    assert dm_page == "https://www.facebook.com/ChennaiRunners/posts/p1"

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path
        if path.endswith("/pages/search"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "pg_chennai_fit",
                            "name": "Chennai Fitness Hub",
                            "location": {"city": "Chennai", "state": "Tamil Nadu"},
                            "link": "https://www.facebook.com/ChennaiFitnessHub",
                        }
                    ]
                },
            )
        if path.endswith("/pg_chennai_fit/feed"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "post_101",
                            "from": {"id": "pg_chennai_fit", "name": "Chennai Fitness Hub"},
                            "message": "Morning runners group check-in!",
                            "created_time": _fresh_iso(5),
                            "permalink_url": "https://www.facebook.com/ChennaiFitnessHub/posts/101",
                        }
                    ]
                },
            )
        if path.endswith("/post_101/comments"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "cm_501",
                            "from": {"id": "usr_777", "name": "Priya Sundar"},
                            "message": "Anyone suggest herbal aloe for bloating and weight loss in Chennai?",
                            "created_time": _fresh_iso(1),
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"data": []})

    async def _run():
        sem = asyncio.Semaphore(2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as cli:
            return await _scrape_facebook_async(
                cli,
                sem,
                keywords=["aloe", "weight loss"],
                limit=10,
                facebook_token="fb_tok_123",
                page_ids=[],
                target_states=["Tamil Nadu"],
                max_age_days=7,
            )

    items, msg = asyncio.run(_run())
    assert "Meta Graph API v22.0" in msg
    assert len(items) == 1
    assert items[0]["username"] == "usr_777"
    assert items[0]["display_name"] == "Priya Sundar"
    assert "Chennai Fitness Hub" in items[0]["source_hint"]


def test_strict_official_apis_mode_never_uses_web_fallback(client, test_db_path):
    from sqlalchemy.orm import sessionmaker
    from backend.database import Base, make_engine
    from backend.seed import ensure_defaults

    # Settings persistence for strict toggle + facebook fields
    cfg = client.get("/api/settings").json()
    assert cfg["strict_official_apis"] is False
    assert cfg["facebook_page_ids"] == []
    saved = client.put(
        "/api/settings",
        json={**cfg, "strict_official_apis": True, "facebook_page_ids": ["11223344"]},
    ).json()
    assert saved["strict_official_apis"] is True
    assert saved["facebook_page_ids"] == ["11223344"]

    eng = make_engine(test_db_path)
    Base.metadata.create_all(bind=eng)
    LocalSess = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    with LocalSess() as db_session:
        settings = ensure_defaults(db_session)
        settings["strict_official_apis"] = True
        settings["x_bearer_token"] = ""
        settings["threads_access_token"] = ""
        settings["instagram_access_token"] = ""
        settings["facebook_access_token"] = ""

        run, inserted = asyncio.run(
            run_live_scrape_async(
                db=db_session,
                platforms=["x", "threads", "instagram", "facebook"],
                keywords=["afresh"],
                limit_per_platform=5,
                min_intent_score=25,
                settings=settings,
                target_states=["Tamil Nadu"],
            )
        )
        assert inserted == []
        assert "Strict Official API mode" in run.notes
    eng.dispose()
