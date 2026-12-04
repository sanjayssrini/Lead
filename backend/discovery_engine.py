"""Research-backed public social discovery engine powered by ddgs (primp TLS),
Scrapling OpenGraph extraction, RAG-Fusion multi-lens queries, and Reciprocal Rank Fusion (RRF).

References:
- Cormack, Clarke & Büttcher (SIGIR 2009): Reciprocal Rank Fusion (DOI: 10.1145/1571941.1572114)
- Rackauckas (2024): RAG-Fusion multi-query reformulation + RRF (arXiv:2402.03367)
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import httpx

try:
    import primp
except ImportError:  # pragma: no cover - optional runtime fallback
    primp = None  # type: ignore[assignment]

try:
    from ddgs import DDGS
except ImportError:  # pragma: no cover - optional runtime fallback
    DDGS = None  # type: ignore[assignment,misc]

try:
    from scrapling import Selector
except ImportError:  # pragma: no cover - optional runtime fallback
    Selector = None  # type: ignore[assignment,misc]

logger = logging.getLogger(__name__)

_AD_URL_MARKERS = (
    "bing.com/aclick",
    "doubleclick.net",
    "googleadservices.com",
    "search.yahoo.com/cbclk",
)

_LOGIN_WALL_MARKERS = (
    "/accounts/login",
    "/login",
    "/checkpoint",
    "/unsupportedbrowser",
    "consent.yahoo.com",
)


def build_rag_fusion_queries(
    platform: str,
    terms: list[str],
    target_states: list[str],
    state_anchors: dict[str, list[str]],
    page_offset: int = 1,
) -> list[str]:
    """Generate properly parenthesized multi-lens queries (RAG-Fusion) per social platform.

    Note: Every search query avoids unparenthesized top-level `OR` operators after `site:`
    so search engines strictly scope hits to the intended domain.
    """
    clean_terms = [t.strip() for t in terms if t and t.strip()] or ["weight loss", "herbalife"]
    q_toks = [f'"{t}"' if " " in t else t for t in clean_terms[:4]]
    kw_primary = f"({' OR '.join(q_toks[:2])})" if len(q_toks) > 1 else q_toks[0]
    kw_secondary = f"({' OR '.join(q_toks[1:3])})" if len(q_toks) > 2 else q_toks[0]

    chosen = [s for s in target_states if s in state_anchors] or list(state_anchors.keys())
    primary_cities: list[str] = []
    secondary_cities: list[str] = []
    for st in chosen:
        cities = state_anchors[st]
        if cities:
            primary_cities.append(f'"{cities[0]}"' if " " in cities[0] else cities[0])
        if len(cities) > 1:
            secondary_cities.append(f'"{cities[1]}"' if " " in cities[1] else cities[1])

    rotate = page_offset > 1
    batch_a = secondary_cities if (rotate and secondary_cities) else primary_cities
    batch_b = primary_cities if (rotate and secondary_cities) else (secondary_cities or primary_cities)
    loc_a = f"({' OR '.join(batch_a[:4])})" if batch_a else "(Chennai OR Bengaluru OR Kochi OR Vizag)"
    loc_b = f"({' OR '.join(batch_b[:4])})" if batch_b else loc_a

    intent_strict = '(suggest OR recommend OR "looking for" OR help OR review)'
    intent_casual = "(anyone OR which OR best OR advice OR budget OR tried)"

    if platform == "instagram":
        return [
            f"site:instagram.com (reel OR reels OR p) {kw_primary} {intent_strict} {loc_a}",
            f"site:instagram.com (reel OR p) {kw_primary} {loc_b}",
            f"site:instagram.com {kw_secondary} {intent_casual} {loc_a}",
        ]
    if platform == "threads":
        return [
            f"site:threads.com {kw_primary} {intent_strict} {loc_a}",
            f"site:threads.net {kw_primary} {loc_b}",
            f"site:threads.com {kw_secondary} {intent_casual} {loc_b}",
        ]
    if platform == "facebook":
        return [
            f"site:facebook.com/groups {kw_primary} {intent_strict} {loc_a}",
            f"site:facebook.com/groups {kw_secondary} {intent_casual} {loc_b}",
            f"site:facebook.com (posts OR groups) {kw_primary} {loc_a}",
        ]
    # Default: X / Twitter
    return [
        f"site:x.com {kw_primary} {intent_strict} {loc_a}",
        f"site:x.com {kw_secondary} {intent_casual} {loc_b}",
    ]


def _run_ddgs_query_sync(
    query: str,
    backend: str,
    timelimit: Optional[str],
    max_results: int,
) -> list[dict[str, Any]]:
    """Execute one synchronous DDGS query (uses Chrome TLS via primp internally)."""
    if DDGS is None:
        return []
    try:
        client = DDGS(timeout=8)
        rows = client.text(query, timelimit=timelimit, max_results=max_results, backend=backend)
        if not rows:
            return []
        cleaned: list[dict[str, Any]] = []
        for idx, row in enumerate(rows, start=1):
            href = str(row.get("href") or "").strip()
            if not href or any(ad in href.lower() for ad in _AD_URL_MARKERS):
                continue
            cleaned.append(
                {
                    "href": href,
                    "title": str(row.get("title") or "").strip(),
                    "body": str(row.get("body") or "").strip(),
                    "rank": idx,
                    "engine": backend,
                    "query": query,
                }
            )
        return cleaned
    except Exception as exc:
        logger.debug("DDGS %s query noticed %r: %s", backend, query[:60], exc)
        return []


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    canonicalize_fn: Callable[[str], str],
    k: int = 60,
) -> list[dict[str, Any]]:
    """Fuse multi-engine / multi-query ranked lists via Cormack & Clarke RRF (SIGIR 2009)."""
    fused: dict[str, dict[str, Any]] = {}
    for res_list in ranked_lists:
        for rank_idx, item in enumerate(res_list, start=1):
            href = str(item.get("href") or "").strip()
            if not href:
                continue
            canon = canonicalize_fn(href) or href
            rrf_delta = 1.0 / (k + rank_idx)

            existing = fused.get(canon)
            if existing is None:
                bonus = 0.0
                low_url = canon.lower()
                if any(seg in low_url for seg in ("/reel/", "/p/", "/post/", "/status/", "/groups/")):
                    bonus += 0.008
                txt_low = f"{item.get('title', '')} {item.get('body', '')}".lower()
                if any(cue in txt_low for cue in ("?", "suggest", "recommend", "looking for", "anyone", "help")):
                    bonus += 0.006
                fused[canon] = {
                    **item,
                    "href": href,
                    "canonical_url": canon,
                    "rrf_score": rrf_delta + bonus,
                    "engines": [item.get("engine", "web")],
                }
            else:
                existing["rrf_score"] += rrf_delta
                eng = item.get("engine", "web")
                if eng not in existing["engines"]:
                    existing["engines"].append(eng)
                # Prefer longer non-truncated snippet/title when merging hits
                if len(item.get("body", "")) > len(existing.get("body", "")):
                    existing["body"] = item["body"]
                if len(item.get("title", "")) > len(existing.get("title", "")):
                    existing["title"] = item["title"]

    return sorted(fused.values(), key=lambda x: x["rrf_score"], reverse=True)


def parse_social_opengraph_html(html_text: str, final_url: str, platform: str) -> dict[str, str]:
    """Extract public OpenGraph caption, author handle, display name & date via Scrapling Selector."""
    if not html_text:
        return {}
    low_final = (final_url or "").lower()
    if any(marker in low_final for marker in _LOGIN_WALL_MARKERS):
        return {}

    if Selector is not None:
        sel = Selector(html_text)
        og_desc = (
            sel.css('meta[property="og:description"]::attr(content)').get()
            or sel.css('meta[name="description"]::attr(content)').get()
            or ""
        ).strip()
        og_title = (
            sel.css('meta[property="og:title"]::attr(content)').get()
            or sel.css("title::text").get()
            or ""
        ).strip()
        pub_time = (
            sel.css('meta[property="article:published_time"]::attr(content)').get()
            or sel.css("time::attr(datetime)").get()
            or ""
        ).strip()
    else:  # pragma: no cover - fallback when scrapling isn't installed
        soup = BeautifulSoup(html_text, "html.parser")
        m_desc = soup.find("meta", attrs={"property": "og:description"}) or soup.find("meta", attrs={"name": "description"})
        m_title = soup.find("meta", attrs={"property": "og:title"})
        m_time = soup.find("meta", attrs={"property": "article:published_time"})
        og_desc = str(m_desc.get("content") or "").strip() if m_desc else ""
        og_title = str(m_title.get("content") or (soup.title.string if soup.title else "") or "").strip()
        pub_time = str(m_time.get("content") or "").strip() if m_time else ""

    if not og_desc and not og_title:
        return {}
    # Reject browser gate or generic login shell descriptions
    gate_cues = ("log in or sign up to view", "create an account or log in to instagram", "update your browser")
    combined_low = f"{og_title} {og_desc}".lower()
    if any(g in combined_low for g in gate_cues):
        return {}

    handle = ""
    display_name = ""
    clean_text = og_desc or og_title
    extracted_date = pub_time

    if platform == "instagram":
        # Format: '32 likes, 0 comments - mariasmagic_ on November 17, 2026: "Starting..."'
        m_ig = re.match(
            r"^\s*[\d,.KM]+\s+likes?(?:,\s*[\d,.KM]+\s+comments?)?\s*-\s*([A-Za-z0-9._]{2,30})\s+on\s+"
            r"([A-Za-z]+\s+\d{1,2},\s+20\d{2})\s*:\s*(.+)$",
            og_desc,
            re.DOTALL,
        )
        if m_ig:
            handle = m_ig.group(1).strip()
            extracted_date = m_ig.group(2).strip()
            clean_text = m_ig.group(3).strip().strip('"“”')
        if og_title:
            m_name = re.match(r"^(.+?)\s+on Instagram\s*:", og_title)
            if m_name:
                display_name = m_name.group(1).strip()

    elif platform == "threads":
        m_th = re.search(r"@([A-Za-z0-9._]{2,30})", og_title or "")
        if m_th:
            handle = m_th.group(1).strip()
            name_part = re.split(r"\s*\(@", og_title, maxsplit=1)[0].strip()
            if name_part:
                display_name = name_part

    return {
        "text": clean_text,
        "handle": handle,
        "display_name": display_name,
        "date_str": extracted_date,
        "title": og_title,
    }


def _enrich_single_url_sync(url: str, platform: str) -> dict[str, str]:
    """Fetch public HTML with primp Chrome TLS & extract OpenGraph via Scrapling (no gate bypass)."""
    try:
        if primp is not None:
            client = primp.Client(impersonate="chrome", timeout=5.5, follow_redirects=True)
            resp = client.get(url)
            status, body, final_url = resp.status_code, resp.text, str(resp.url)
        else:  # pragma: no cover - fallback when primp isn't installed
            resp_h = httpx.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                follow_redirects=True,
                timeout=5.5,
            )
            status, body, final_url = resp_h.status_code, resp_h.text, str(resp_h.url)
        if status != 200 or not body:
            return {}
        return parse_social_opengraph_html(body, final_url, platform)
    except Exception:
        return {}


async def discover_social_candidates_async(
    platform: str,
    queries: list[str],
    timelimit: str,
    canonicalize_fn: Callable[[str], str],
    fallback_search_fn: Optional[Callable[[str], Any]] = None,
    max_per_query: int = 7,
    enrich_opengraph: bool = True,
    max_enrich: int = 6,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Run multi-engine DDGS search + RRF ranking + optional Scrapling OpenGraph enrichment."""
    ranked_lists: list[list[dict[str, Any]]] = []
    engines_used: list[str] = []

    async def _run_engine_query(q: str, backend: str) -> list[dict[str, Any]]:
        return await asyncio.to_thread(_run_ddgs_query_sync, q, backend, timelimit, max_per_query)

    tasks: list[tuple[str, Any]] = []
    for q in queries[:3]:
        for backend in ("yahoo", "bing"):
            tasks.append((backend, _run_engine_query(q, backend)))

    batch_results = await asyncio.gather(*(t[1] for t in tasks), return_exceptions=True)
    for (backend, _), res in zip(tasks, batch_results):
        if isinstance(res, list) and res:
            ranked_lists.append(res)
            if backend not in engines_used:
                engines_used.append(backend)

    # Graceful fallback if mocked/sandboxed HTTP search helper returns rows when ddgs had none
    if not ranked_lists and fallback_search_fn is not None:
        for q in queries[:2]:
            rows = await fallback_search_fn(q)
            if rows:
                ranked_lists.append(
                    [
                        {
                            "href": r[0],
                            "title": r[1],
                            "body": r[2],
                            "rank": idx,
                            "engine": "web_fallback",
                            "query": q,
                        }
                        for idx, r in enumerate(rows, start=1)
                    ]
                )
                if "web_fallback" not in engines_used:
                    engines_used.append("web_fallback")

    fused = reciprocal_rank_fusion(ranked_lists, canonicalize_fn=canonicalize_fn)
    if not fused:
        return [], engines_used

    if enrich_opengraph and platform in ("instagram", "threads"):
        targets = [
            item
            for item in fused[:max_enrich]
            if any(seg in item["href"].lower() for seg in ("/reel/", "/p/", "/post/", "/@"))
        ]
        if targets:
            enrich_results = await asyncio.gather(
                *(asyncio.to_thread(_enrich_single_url_sync, item["href"], platform) for item in targets),
                return_exceptions=True,
            )
            for item, meta in zip(targets, enrich_results):
                if isinstance(meta, dict) and meta:
                    orig_body = str(item.get("body") or "")
                    if not meta.get("date_str") and orig_body:
                        item["fallback_date_hint"] = orig_body
                    if meta.get("text") and len(meta["text"]) >= len(orig_body) * 0.7:
                        date_prefix = f"{meta['date_str']} · " if meta.get("date_str") else ""
                        item["body"] = f"{date_prefix}{meta['text']}".strip()
                    if meta.get("handle"):
                        item["enriched_handle"] = meta["handle"]
                    if meta.get("display_name"):
                        item["enriched_display_name"] = meta["display_name"]
                    if meta.get("date_str"):
                        item["enriched_date"] = meta["date_str"]

    return fused, engines_used
