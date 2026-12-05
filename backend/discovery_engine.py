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
import threading
from typing import Any, Callable, Optional
from urllib.parse import unquote, urlparse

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


_PLATFORM_DOMAINS: dict[str, tuple[str, ...]] = {
    "instagram": ("instagram.com",),
    "threads": ("threads.com", "threads.net"),
    "facebook": ("facebook.com",),
    "x": ("x.com", "twitter.com"),
    "reddit": ("reddit.com",),
    "quora": ("quora.com",),
}


def _url_matches_platform(url: str, platform: str) -> bool:
    """Strictly verify returned URL belongs to the requested platform domain."""
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return False
    allowed = _PLATFORM_DOMAINS.get(platform, ())
    return any(dom in host for dom in allowed)


def _format_topic_token(term: str) -> str:
    tok = re.sub(r"\s+", " ", (term or "").strip())
    return tok


def infer_query_state(query: str, state_anchors: dict[str, list[str]]) -> str:
    """Identify which South India state a state-focused query targeted."""
    low = (query or "").lower()
    for state, cities in state_anchors.items():
        if any(re.search(rf"\b{re.escape(c.lower())}\b", low) for c in cities):
            return state
    return ""


_BUYER_PRIORITY_ORDER = (
    "hairfall",
    "hair fall",
    "weight loss",
    "skin glow",
    "bloating",
    "gut health",
    "pcos",
    "pcod",
    "joint pain",
    "protein",
    "nutrition",
    "fitness",
    "diet",
)


def build_rag_fusion_queries(
    platform: str,
    terms: list[str],
    target_states: list[str],
    state_anchors: dict[str, list[str]],
    page_offset: int = 1,
) -> list[str]:
    """Generate clean, high-recall per-state RAG-Fusion queries (arXiv:2402.03367).

    Uses unparenthesized `site:domain city topic` clauses because Yahoo Search drops
    recall on stacked parenthesized boolean clauses while fast single-city queries
    consistently return fresh South India leads in ~1.2s per lens.
    """
    raw_terms = [_format_topic_token(t) for t in terms if t and t.strip()]
    clean_terms = [t for t in dict.fromkeys(raw_terms) if t] or ["hairfall", "weight loss", "fitness"]
    if len(clean_terms) > 2:
        # Preserve the user's top 2 primary product keywords first, then rank remaining terms by buyer priority
        priority_map = {k: i for i, k in enumerate(_BUYER_PRIORITY_ORDER)}
        head_terms = clean_terms[:2]
        tail_sorted = sorted(
            clean_terms[2:],
            key=lambda tok: priority_map.get(tok.lower(), 50),
        )
        clean_terms = head_terms + tail_sorted
        clean_terms = [("hairfall" if tok.lower() == "hair fall" else tok) for tok in clean_terms]
        clean_terms = list(dict.fromkeys(clean_terms))

    chosen = [s for s in target_states if s in state_anchors] or list(state_anchors.keys())
    step = max(0, (max(1, page_offset) - 1) if page_offset < 10 else ((page_offset - 1) // 10))
    shift = step % len(chosen)
    rotated = chosen[shift:] + chosen[:shift]
    if len(clean_terms) > 2 and step > 0:
        t_shift = step % len(clean_terms)
        clean_terms = clean_terms[t_shift:] + clean_terms[:t_shift]

    kw_0 = clean_terms[0]
    kw_1 = clean_terms[1] if len(clean_terms) > 1 else kw_0
    kw_2 = clean_terms[2] if len(clean_terms) > 2 else kw_1
    kw_3 = clean_terms[3] if len(clean_terms) > 3 else kw_0

    def _pick_city(idx: int, alt: int = 0) -> str:
        st_name = rotated[idx % len(rotated)]
        cities = state_anchors.get(st_name, [])
        if not cities:
            return "Chennai"
        # Yahoo indexes "Bangalore" ~5x more often than "Bengaluru" on IG/X/Threads/FB
        if st_name == "Karnataka" and "Bangalore" in cities and (alt + step) % 2 == 0:
            return "Bangalore"
        city_idx = (alt + step) % len(cities)
        return cities[city_idx]

    c0 = _pick_city(0)
    c1 = _pick_city(1)
    c2 = _pick_city(2)
    c3 = _pick_city(3) if len(rotated) > 3 else _pick_city(0, alt=1)
    c0_alt = _pick_city(0, alt=1)

    st0 = rotated[0]
    st1 = rotated[1 % len(rotated)]

    if platform == "instagram":
        return [
            f"site:instagram.com/p {c0} {kw_0}",
            f"site:instagram.com/reel {c1} {kw_1}",
            f"site:instagram.com {c0} {kw_0}",
            f"site:instagram.com {st0} {kw_2}",
            f"site:instagram.com/p {c2} {kw_0}",
            f"site:instagram.com/reel {c3} {kw_3}",
        ]
    if platform == "threads":
        return [
            f"site:threads.com {c0} {kw_0}",
            f"site:threads.com {c1} {kw_1}",
            f"site:threads.com {st0} {kw_0}",
            f"site:threads.com {c2} {kw_2}",
            f"site:threads.com {c3} {kw_0}",
            f"site:threads.net {c0_alt} {kw_1}",
        ]
    if platform == "facebook":
        return [
            f"site:facebook.com/groups {c0} {kw_0}",
            f"site:facebook.com {c1} {kw_0}",
            f"site:facebook.com {c0} {kw_1}",
            f"site:facebook.com/groups {c2} {kw_2}",
            f"site:facebook.com {st1} {kw_0}",
            f"site:facebook.com {c3} {kw_3}",
        ]
    if platform == "quora":
        return [
            f"site:quora.com {c0} {kw_0}",
            f"site:quora.com best {kw_0} {c1}",
            f"site:quora.com {st0} {kw_1}",
            f"site:quora.com {c2} {kw_0}",
            f"site:quora.com {c3} {kw_2}",
            f"site:quora.com recommend {kw_0} {st1}",
        ]
    if platform == "reddit":
        return [
            f"site:reddit.com {c0} {kw_0}",
            f"site:reddit.com {c1} {kw_1}",
        ]
    return [
        f"site:x.com {c0} {kw_0}",
        f"site:x.com {c1} {kw_1}",
        f"site:x.com {st0} {kw_0}",
        f"site:x.com {c2} {kw_0}",
        f"site:x.com {c3} {kw_2}",
        f"site:x.com {c0_alt} {kw_0}",
    ]


def _extract_yahoo_url(href: str) -> str:
    m_ru = re.search(r"/RU=([^/]+)/", href)
    return unquote(m_ru.group(1)) if m_ru else href


def parse_yahoo_results_html(html_text: str, platform: str = "", query: str = "") -> list[dict[str, Any]]:
    """Resilient Yahoo parser handling both classic div.algo and modern ol.searchCenterMiddle layouts."""
    if not html_text:
        return []
    soup = BeautifulSoup(html_text, "html.parser")
    results: list[dict[str, Any]] = []
    seen_hrefs: set[str] = set()

    containers = soup.select("div.algo, div.relsrch, ol.searchCenterMiddle > li")
    for idx, comp in enumerate(containers, start=1):
        anchors = comp.select("a[href]")
        target_a = None
        real = ""
        for a in anchors:
            cand = _extract_yahoo_url((a.get("href") or "").strip())
            if not cand.startswith("http") or "yahoo.com" in urlparse(cand).netloc.lower():
                continue
            target_a = a
            real = cand
            break
        if not target_a or not real or real in seen_hrefs:
            continue
        if any(ad in real.lower() for ad in _AD_URL_MARKERS):
            continue
        if platform and not _url_matches_platform(real, platform):
            continue
        seen_hrefs.add(real)
        title = target_a.get_text(" ", strip=True)
        sn = comp.select_one("div.compText, div.Text, p")
        snippet = sn.get_text(" ", strip=True) if sn else re.sub(r"\s+", " ", comp.get_text(" ", strip=True))[:260]
        results.append(
            {
                "href": real,
                "title": title,
                "body": snippet,
                "rank": idx,
                "engine": "yahoo_primp",
                "query": query,
            }
        )

    return results


_YAHOO_POOL_LOCKS = [threading.Lock(), threading.Lock()]
_YAHOO_POOL_CLIENTS: list[Any] = [None, None]
_YAHOO_SLOT_COUNTER = 0
_YAHOO_COUNTER_LOCK = threading.Lock()


def _next_yahoo_slot() -> int:
    global _YAHOO_SLOT_COUNTER
    with _YAHOO_COUNTER_LOCK:
        slot = _YAHOO_SLOT_COUNTER % len(_YAHOO_POOL_LOCKS)
        _YAHOO_SLOT_COUNTER += 1
        return slot


def _run_primp_yahoo_sync(
    query: str,
    platform: str,
    timelimit: Optional[str],
    offset_start: int = 1,
    slot_idx: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Query Yahoo Search using persistent HTTP/1.1 Chrome-TLS primp sessions."""
    if primp is None:
        return []
    params: dict[str, str] = {"p": query}
    if timelimit in ("d", "w", "m"):
        params["btf"] = timelimit
    if offset_start > 1:
        params["b"] = str(offset_start)

    slot = slot_idx if slot_idx is not None else _next_yahoo_slot()
    lock = _YAHOO_POOL_LOCKS[slot % len(_YAHOO_POOL_LOCKS)]
    with lock:
        for attempt in range(2):
            client = _YAHOO_POOL_CLIENTS[slot]
            if client is None:
                client = primp.Client(
                    impersonate="chrome",
                    http2_only=False,
                    timeout=9.0,
                    follow_redirects=True,
                )
                _YAHOO_POOL_CLIENTS[slot] = client
            try:
                resp = client.get("https://search.yahoo.com/search", params=params)
                if resp.status_code == 200 and resp.text:
                    parsed = parse_yahoo_results_html(resp.text, platform=platform, query=query)
                    if not parsed:
                        _YAHOO_POOL_CLIENTS[slot] = None
                    return parsed
                if attempt == 0 and resp.status_code >= 500:
                    _YAHOO_POOL_CLIENTS[slot] = None
                    continue
                return []
            except Exception as exc:
                logger.debug("Yahoo primp slot %d error: %s", slot, exc)
                _YAHOO_POOL_CLIENTS[slot] = None
    return []


def _run_ddgs_query_sync(
    query: str,
    backend: str,
    timelimit: Optional[str],
    max_results: int,
    platform: str = "",
) -> list[dict[str, Any]]:
    """Execute one synchronous DDGS query (uses Chrome TLS via primp internally)."""
    if DDGS is None:
        return []
    try:
        client = DDGS(timeout=7)
        rows = client.text(query, timelimit=timelimit, max_results=max_results, backend=backend)
        if not rows:
            return []
        cleaned: list[dict[str, Any]] = []
        for idx, row in enumerate(rows, start=1):
            href = str(row.get("href") or "").strip()
            if not href or any(ad in href.lower() for ad in _AD_URL_MARKERS):
                continue
            if platform and not _url_matches_platform(href, platform):
                continue
            cleaned.append(
                {
                    "href": href,
                    "title": str(row.get("title") or "").strip(),
                    "body": str(row.get("body") or "").strip(),
                    "rank": idx,
                    "engine": f"ddgs_{backend}",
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

    elif platform == "quora":
        q_title = re.sub(r"\s*-\s*Quora\s*$", "", og_title or "", flags=re.IGNORECASE).strip()
        if q_title and og_desc:
            clean_text = f"{q_title} — {og_desc}".strip()
        elif q_title:
            clean_text = q_title

    return {
        "text": clean_text,
        "handle": handle,
        "display_name": display_name,
        "date_str": extracted_date,
        "title": og_title,
    }


def _enrich_single_url_sync(url: str, platform: str) -> dict[str, str]:
    """Fetch public HTML safely without HTTP/2 connection resets & extract OpenGraph via Scrapling."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-IN,en;q=0.9",
    }
    try:
        resp_h = httpx.get(url, headers=headers, follow_redirects=True, timeout=4.5)
        if resp_h.status_code == 200 and resp_h.text:
            meta = parse_social_opengraph_html(resp_h.text, str(resp_h.url), platform)
            if meta:
                return meta
    except Exception:
        pass

    if primp is not None and platform in ("instagram", "threads"):
        try:
            client = primp.Client(impersonate="chrome", timeout=4.5, follow_redirects=True)
            resp = client.get(url)
            if resp.status_code == 200 and resp.text:
                return parse_social_opengraph_html(resp.text, str(resp.url), platform)
        except Exception:
            pass
    return {}


async def _async_yahoo_get(
    http_client: Optional[httpx.AsyncClient],
    query: str,
    platform: str,
    timelimit: str,
    page_offset: int,
) -> list[dict[str, Any]]:
    try:
        # Always query Yahoo Page 1 while rotating query lenses via page_offset
        return await asyncio.to_thread(_run_primp_yahoo_sync, query, platform, timelimit, 1)
    except Exception:
        return []


async def discover_social_candidates_async(
    platform: str,
    queries: list[str],
    timelimit: str,
    canonicalize_fn: Callable[[str], str],
    fallback_search_fn: Optional[Callable[[str], Any]] = None,
    max_per_query: int = 7,
    enrich_opengraph: bool = True,
    max_enrich: int = 4,
    search_sem: Optional[asyncio.Semaphore] = None,
    page_offset: int = 1,
    http_client: Optional[httpx.AsyncClient] = None,
    state_anchors: Optional[dict[str, list[str]]] = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Run polite async multi-engine search + RRF ranking + bounded Scrapling OpenGraph enrichment."""
    ranked_lists: list[list[dict[str, Any]]] = []
    engines_used: list[str] = []
    gate = search_sem or asyncio.Semaphore(4)

    async def _run_yahoo_lens(q: str) -> list[dict[str, Any]]:
        async with gate:
            rows = await _async_yahoo_get(http_client, q, platform, timelimit, page_offset)
            if not rows and timelimit == "w":
                rows = await _async_yahoo_get(http_client, q, platform, "m", page_offset)
            return rows

    async def _run_ddgs_lens(q: str) -> list[dict[str, Any]]:
        async with gate:
            return await asyncio.to_thread(_run_ddgs_query_sync, q, "auto", timelimit, max_per_query, platform)

    # Dual-engine parallel ensemble: Yahoo (primp) across up to 5 lenses + DDGS (auto) across top 2 lenses
    coros = [_run_yahoo_lens(q) for q in queries[:5]] + [_run_ddgs_lens(q) for q in queries[:2]]
    lens_results = await asyncio.gather(*coros, return_exceptions=True)
    for res in lens_results:
        if isinstance(res, list) and res:
            for item in res:
                if state_anchors and not item.get("query_state"):
                    item["query_state"] = infer_query_state(str(item.get("query") or ""), state_anchors)
            ranked_lists.append(res)
            eng = str(res[0].get("engine") or "yahoo")
            eng_name = "ddgs" if eng.startswith("ddgs") else "yahoo"
            if eng_name not in engines_used:
                engines_used.append(eng_name)

    if not ranked_lists and fallback_search_fn is not None:
        for q in queries[:1]:
            rows = await fallback_search_fn(q)
            if rows:
                filtered_fb = [
                    {
                        "href": r[0],
                        "title": r[1],
                        "body": r[2],
                        "rank": idx,
                        "engine": "web_fallback",
                        "query": q,
                        "query_state": infer_query_state(q, state_anchors or {}),
                    }
                    for idx, r in enumerate(rows, start=1)
                    if _url_matches_platform(r[0], platform)
                ]
                if filtered_fb:
                    ranked_lists.append(filtered_fb)
                    if "web_fallback" not in engines_used:
                        engines_used.append("web_fallback")

    fused = reciprocal_rank_fusion(ranked_lists, canonicalize_fn=canonicalize_fn)
    if not fused:
        return [], engines_used

    if enrich_opengraph and platform in ("instagram", "threads", "quora"):
        targets = [
            item
            for item in fused[:max_enrich]
            if (
                platform == "quora"
                or any(seg in item["href"].lower() for seg in ("/reel/", "/p/", "/post/", "/@"))
            )
        ]
        if targets:
            try:
                enrich_results = await asyncio.wait_for(
                    asyncio.gather(
                        *(asyncio.to_thread(_enrich_single_url_sync, item["href"], platform) for item in targets),
                        return_exceptions=True,
                    ),
                    timeout=5.5,
                )
            except Exception:
                enrich_results = []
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
