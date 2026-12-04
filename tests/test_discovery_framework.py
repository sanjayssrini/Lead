"""Tests for ddgs + Scrapling + RAG-Fusion + Reciprocal Rank Fusion discovery framework."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx

from backend.discovery_engine import (
    build_rag_fusion_queries,
    parse_social_opengraph_html,
    parse_yahoo_results_html,
    reciprocal_rank_fusion,
)
from backend.intelligence import _extract_budget_hint, analyze_lead, detect_south_india_location
from backend.scraper import (
    STATE_QUERY_ANCHORS,
    _is_relevant_social_buyer_text,
    _scrape_x_async,
    canonicalize_url,
    run_live_scrape_async,
)


def test_rag_fusion_queries_wrap_site_operators_cleanly():
    for plat in ("instagram", "threads", "facebook", "x"):
        qs = build_rag_fusion_queries(
            platform=plat,
            terms=["weight loss", "afresh", "herbalife"],
            target_states=["Tamil Nadu", "Kerala"],
            state_anchors=STATE_QUERY_ANCHORS,
            page_offset=1,
        )
        assert len(qs) >= 2
        for q in qs:
            assert q.startswith("site:")
            # Ensure no top-level ungrouped OR breaks `site:` domain scope
            outside_parens = ""
            depth = 0
            for ch in q:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth = max(0, depth - 1)
                elif depth == 0:
                    outside_parens += ch
            assert " OR " not in outside_parens
    ig_qs = build_rag_fusion_queries(
        "instagram", ["weight loss"], ["Tamil Nadu"], STATE_QUERY_ANCHORS
    )
    assert any("reel" in q for q in ig_qs)


def test_reciprocal_rank_fusion_combines_engines_and_preserves_richer_snippet():
    yahoo_hits = [
        {
            "href": "https://www.instagram.com/reel/C9ReelOne/?utm_source=ig",
            "title": "Chennai weight loss question",
            "body": "Nov 28, 2026 · Short snippet...",
            "engine": "yahoo",
        },
        {
            "href": "https://www.instagram.com/reel/C9Other/",
            "title": "Other reel",
            "body": "Other snippet?",
            "engine": "yahoo",
        },
    ]
    bing_hits = [
        {
            "href": "https://www.instagram.com/p/C9PostOnly/",
            "title": "Post only",
            "body": "Some text?",
            "engine": "bing",
        },
        {
            "href": "https://www.instagram.com/reel/C9ReelOne/",
            "title": "Chennai weight loss question",
            "body": "Nov 28, 2026 · Looking for healthy Formula 1 shake and afresh in Chennai, anyone suggest?",
            "engine": "bing",
        },
    ]

    fused = reciprocal_rank_fusion([yahoo_hits, bing_hits], canonicalize_fn=canonicalize_url)
    assert len(fused) == 3
    # Appeared in BOTH Yahoo (#1) and Bing (#2) -> wins RRF top spot and keeps richer body
    assert fused[0]["canonical_url"] == "https://www.instagram.com/reel/C9ReelOne"
    assert set(fused[0]["engines"]) == {"yahoo", "bing"}
    assert "Formula 1 shake" in fused[0]["body"]


def test_scrapling_opengraph_extracts_instagram_and_threads_metadata_and_skips_login_walls():
    ig_html = """
    <html><head>
      <meta property="og:title" content="Karthika S on Instagram: &quot;Starting 21-day wellness&quot;" />
      <meta property="og:description" content="48 likes, 5 comments - karthika_chennai on November 29, 2026: &quot;Anna Nagar Chennai — looking for honest Herbalife Formula 1 + Afresh suggestions for bloated stomach relief?&quot;" />
    </head><body></body></html>
    """
    ig_meta = parse_social_opengraph_html(
        ig_html, "https://www.instagram.com/reel/Df2kfbLzbAw/", "instagram"
    )
    assert ig_meta["handle"] == "karthika_chennai"
    assert ig_meta["display_name"] == "Karthika S"
    assert ig_meta["date_str"] == "November 29, 2026"
    assert "Anna Nagar Chennai" in ig_meta["text"]
    assert "Afresh suggestions" in ig_meta["text"]

    th_html = """
    <html><head>
      <meta property="og:title" content="Meera Nair (@meera_kochi) • Threads, Say more" />
      <meta property="og:description" content="Bridal prep in Kochi next month — anyone suggest good marine collagen skin booster under 4000?" />
    </head><body></body></html>
    """
    th_meta = parse_social_opengraph_html(
        th_html, "https://www.threads.com/@meera_kochi/post/XYZ99", "threads"
    )
    assert th_meta["handle"] == "meera_kochi"
    assert th_meta["display_name"] == "Meera Nair"
    assert "marine collagen" in th_meta["text"]

    # Must NEVER bypass login or unsupported browser redirects
    assert parse_social_opengraph_html(ig_html, "https://www.instagram.com/accounts/login/", "instagram") == {}
    assert parse_social_opengraph_html(ig_html, "https://www.facebook.com/unsupportedbrowser", "instagram") == {}


def test_framework_pipeline_and_x_402_fallback(test_db_path):
    from sqlalchemy.orm import sessionmaker
    from backend.database import Base, make_engine
    from backend.seed import ensure_defaults

    # 1. X HTTP 402 Credits Depleted must cleanly fall back when strict_official=False
    def x_402_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(402, json={"detail": "credits depleted", "status": 402, "title": "Payment Required"})

    recent_day = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%b %d, %Y")

    async def fake_discover(platform: str, **_kwargs):
        if platform == "instagram":
            return [
                {
                    "href": "https://www.instagram.com/reel/SiReel99/",
                    "title": "Divya on Instagram",
                    "body": f"{recent_day} · Anna Nagar Chennai — looking for Herbalife weight loss shake and afresh help?",
                    "enriched_handle": "divya_anna_fit",
                    "enriched_display_name": "Divya Anna",
                    "enriched_date": recent_day,
                    "engines": ["yahoo", "bing"],
                }
            ], ["yahoo", "bing"]
        if platform == "threads":
            return [
                {
                    "href": "https://www.threads.com/@rohit_blr/post/Th991",
                    "title": "Rohit Bengaluru on Threads",
                    "body": f"{recent_day} · Whitefield Bangalore office tiredness at 3pm, suggest good clean energy drink?",
                    "enriched_handle": "rohit_blr",
                    "enriched_display_name": "Rohit B",
                    "engines": ["yahoo"],
                }
            ], ["yahoo"]
        if platform == "facebook":
            return [
                {
                    "href": "https://www.facebook.com/groups/KochiRunners/posts/88123",
                    "title": "Kochi Runners Group",
                    "body": f"{recent_day} · Kochi runner needing summer hydration electrolytes advice after 10k cramps?",
                    "engines": ["bing"],
                }
            ], ["bing"]
        return [
            {
                "href": "https://x.com/sravani_vizag/status/2128420779213906423",
                "title": "Sravani on X",
                "body": f"{recent_day} · Visakhapatnam amma knee joint pain climbing stairs, anyone tried joint support?",
                "engines": ["yahoo"],
            }
        ], ["yahoo"]

    async def _check_x_fallback():
        import asyncio as _a

        sem = _a.Semaphore(2)
        async with httpx.AsyncClient(transport=httpx.MockTransport(x_402_handler)) as cli:
            with patch("backend.scraper.discover_social_candidates_async", side_effect=fake_discover):
                return await _scrape_x_async(
                    cli,
                    sem,
                    keywords=["joint support", "knee pain"],
                    limit=5,
                    bearer_token="depleted_tok",
                    target_states=["Andhra Pradesh"],
                    max_age_days=7,
                    strict_official=False,
                )

    x_rows, x_msg = asyncio.run(_check_x_fallback())
    assert "402" in x_msg and "RRF" in x_msg
    assert len(x_rows) == 1
    assert x_rows[0]["username"] == "sravani_vizag"

    eng = make_engine(test_db_path)
    Base.metadata.create_all(bind=eng)
    LocalSess = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    with LocalSess() as db_session:
        settings = ensure_defaults(db_session)
        settings["x_bearer_token"] = ""
        settings["threads_access_token"] = ""
        settings["instagram_access_token"] = ""
        settings["facebook_access_token"] = ""
        settings["strict_official_apis"] = False

        with patch("backend.scraper.discover_social_candidates_async", side_effect=fake_discover):
            run, inserted = asyncio.run(
                run_live_scrape_async(
                    db=db_session,
                    platforms=["instagram", "threads", "facebook", "x"],
                    keywords=["weight loss", "afresh", "hydration", "joint pain"],
                    limit_per_platform=10,
                    min_intent_score=25,
                    settings=settings,
                    target_states=["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"],
                    south_india_only=True,
                    max_age_days=14,
                )
            )
        assert len(inserted) >= 4
        plats = {c.platform for c in inserted}
        assert {"instagram", "threads", "facebook", "x"}.issubset(plats)
        ig_cust = next(c for c in inserted if c.platform == "instagram")
        assert ig_cust.username == "divya_anna_fit"
        assert "Scrapling" in run.notes and "RRF" in run.notes
    eng.dispose()


def test_smart_intelligence_rejects_buddy_spam_false_budget_and_handles_tamil_script():
    buddy_post = (
        "Looking for a female gym buddy in Koramangala (Cult Gym, 80 Feet Road) "
        "to work out together for motivation and spotting."
    )
    assert _extract_budget_hint(buddy_post) == ""
    assert not _is_relevant_social_buyer_text(buddy_post, ["workout", "weight loss"])

    drain_post = "How Much Weight Can Bangalore's Roadside Drain Cover Slabs Withstand?"
    assert not _is_relevant_social_buyer_text(drain_post, ["weight loss"])

    coach_spam = 'Nov 21, 2026 · Comment "NUTRITION" if you want a diet plan and follow @coach_tn'
    assert not _is_relevant_social_buyer_text(coach_spam, ["weight loss", "nutrition"])

    real_kochi_buyer = "Considering GLP-1 medication or Herbalife shakes for safe weight loss in Kochi, any advice?"
    assert _is_relevant_social_buyer_text(real_kochi_buyer, ["weight loss"])
    a = analyze_lead("rue_kochi", "Rue", real_kochi_buyer, ["weight loss"], [])
    assert a["region_state"] == "Kerala"
    assert a["region_city"] == "Kochi"
    assert a["intent_score"] >= 70

    # Native Tamil script geo-matching
    tn_geo = detect_south_india_location("10 நாள்ல தொப்பை குறைய formula 1 nutrition help?")
    assert tn_geo["is_south_india"] is True
    assert tn_geo["state"] == "Tamil Nadu"

    # Yahoo modern ol.searchCenterMiddle DOM parsing
    yahoo_html = """
    <html><body>
      <ol class="reg searchCenterMiddle">
        <li>
          <div class="compTitle"><a href="https://r.search.yahoo.com/_ylt=1/RU=https%3a%2f%2fwww.instagram.com%2freel%2fAbCd123%2f/RK=2">Chennai Reel</a></div>
          <p>Nov 29, 2026 · Looking for healthy weight loss in Chennai, any suggestions?</p>
        </li>
      </ol>
    </body></html>
    """
    parsed = parse_yahoo_results_html(yahoo_html, platform="instagram", query="test")
    assert len(parsed) == 1
    assert parsed[0]["href"] == "https://www.instagram.com/reel/AbCd123/"
