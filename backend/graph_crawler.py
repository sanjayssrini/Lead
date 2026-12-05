"""Research-backed Interlinked Focused Graph Crawler & RM3 Query Expansion Engine.

Implements four complementary peer-reviewed retrieval algorithms:
1. Focused Crawling Classifier & Distiller (Chakrabarti et al., WWW 1999):
   Prunes off-topic, NSFW, and outside-region hops before traversing subreddit links.
2. Topic-Sensitive Personalized PageRank (Haveliwala, WWW 2002):
   Biases random-walk teleportation over discovered subreddit interlinks (inline r/...
   mentions, native crossposts, bipartite buyer-author co-membership, and prefix search)
   with novelty decay so consecutive clicks discover fresh communities.
3. Relevance-Based Language Models / RM3 (Lavrenko & Croft, SIGIR 2001):
   Extracts high-IDF pseudo-relevance feedback terms from confirmed South India buyer
   posts to expand downstream social queries dynamically.
4. Thread-Comment & Author Bipartite Geo-Propagation:
   Walks comment trees of South India buyer threads and verified local buyer histories
   to surface hidden 'me too' buyers across interlinked subreddits.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

from backend.intelligence import SOUTH_INDIA_STATES, detect_south_india_location, is_non_buyer_or_seller

SUB_MENTION_RE = re.compile(r"(?<![A-Za-z0-9_/])r/([A-Za-z0-9_]{3,28})\b")

_SUB_BLOCK_STEMS = (
    "nsfw", "porn", "sex", "fap", "gonewild", "gw", "r4r", "date", "dating", "hook", "hoook",
    "horny", "lust", "naughty", "kink", "bdsm", "roleplay", "cuck", "f4m", "m4f", "f4a", "m4a",
    "escort", "massage", "spa", "bhabhi", "aunty", "singles", "onlyfans", "sugar",
    "clash", "coc", "meme", "cricket", "gaming", "bik", "car", "stock", "crypto",
    "jeeneet", "dev", "tech", "politic", "dank", "celeb", "tollywood", "bollywood",
    "kollywood", "mollywood", "sandalwood", "hyderabad", "telangana", "mumbai",
    "delhi", "pune", "kolkata", "odisha", "berhampur", "gujarat", "punjab",
    "haryana", "bihar", "bangladesh", "pakistan", "philippines", "canada",
    "toronto", "uk", "london", "usa", "nyc", "pets", "cats", "dogs", "anime",
    "coloring", "travel", "fragrance", "football", "realestate", "rental",
    "hiring", "buysell", "marketplace", "housepart", "confess", "books", "music",
    "bellydance", "circlejerk", "noises", "theatre", "cinema", "movie", "gossip", "yapping",
)

_SUB_HEALTH_STEMS = (
    "fit", "gym", "workout", "hair", "skin", "beauty", "pcos", "pcod", "diet",
    "nutri", "keto", "fasting", "lose", "weight", "health", "wellness", "glp",
    "semaglutide", "thyroid", "diab", "b12", "protein", "oat", "food", "ayur",
    "med", "doc", "period", "obesity", "sleep", "stress", "yoga", "run",
)

_SUB_SOUTH_STEMS = (
    "chennai", "tamil", "coimbatore", "madurai", "salem", "trichy", "kovai", "madras",
    "bangalore", "bengaluru", "karnataka", "mysore", "mysuru", "mangalore", "udupi",
    "bondhaluru", "kerala", "kochi", "cochin", "trivandrum", "thiruvananthapuram",
    "calicut", "kozhikode", "thrissur", "mallu", "andhra", "vizag", "visakhapatnam",
    "vijayawada", "guntur", "tirupati", "southindia",
)

_SUB_INDIA_HUBS = {
    "askindia", "twoxindia", "indiasocial", "twentiesindia", "india",
    "indianfood", "askdocs", "askfitnessindia",
}

_RM3_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "what", "when", "where",
    "which", "who", "whom", "how", "why", "are", "was", "were", "been", "being", "will",
    "would", "could", "should", "can", "may", "might", "must", "shall", "not", "but",
    "about", "into", "through", "during", "before", "after", "above", "below", "between",
    "out", "off", "over", "under", "again", "then", "once", "here", "there", "all",
    "any", "both", "each", "few", "more", "most", "other", "some", "such", "only", "own",
    "same", "than", "too", "very", "just", "now", "also", "really", "guys", "folks",
    "anyone", "someone", "everyone", "please", "help", "need", "suggest", "recommend",
    "recommendations", "good", "best", "looking", "started", "trying", "want", "know",
    "getting", "taking", "like", "days", "week", "month", "months", "year", "years",
    "today", "chennai", "bangalore", "bengaluru", "kochi", "kerala", "tamil", "karnataka",
    "andhra", "vijayawada", "trivandrum", "coimbatore", "vizag", "india", "indian",
    "https", "http", "www", "com", "reddit", "amp",
}

DEFAULT_GRAPH_SEED_SUBS: list[str] = [
    "Chennai", "bangalore", "Kochi", "Kerala", "TamilNadu", "andhra_pradesh",
    "coimbatore", "Vijayawada", "Trivandrum", "mysore", "Visakhapatnam",
    "FitTamil", "Bangaloregym", "IndiaFitClub", "IndianHaircare", "Fitness_India", "IndianSkincareAddicts",
    "PCOSIndia", "indianfitness", "TwoXIndia", "AskFitnessIndia", "GLP1India",
    "SkinSolutionsindia", "indianhaircareaddicts", "IndianBeautyTalks",
    "chennaicity", "twentieskerala", "TamilTwenties", "guntur", "B12_Deficiency",
]


def classify_subreddit_topic(
    sub_name: str,
    title: str = "",
    target_terms: Optional[list[str]] = None,
) -> tuple[bool, float]:
    """Chakrabarti (WWW 1999) Focused Crawler classifier gating candidate subreddits."""
    clean = (sub_name or "").strip()
    low = clean.lower()
    if len(low) < 3 or low.startswith("u_"):
        return False, 0.0
    if any(bad in low for bad in _SUB_BLOCK_STEMS):
        return False, 0.0

    combined = f"{low} {(title or '').lower()}"
    if any(bad in combined for bad in ("nsfw", "18+", "gonewild", "hookup", "hook up", "sexting", "dating", "roleplay", "role play", "f4m", "m4f", "adult", "erotic", "spa ")):
        return False, 0.0

    score = 0.0
    if any(st in low for st in _SUB_SOUTH_STEMS):
        score += 2.2
    if any(ht in combined for ht in _SUB_HEALTH_STEMS):
        score += 2.0
    if low in _SUB_INDIA_HUBS:
        score += 0.9
    if target_terms:
        for term in target_terms[:8]:
            for tok in re.findall(r"[a-z]{4,}", term.lower()):
                if tok in combined:
                    score += 1.2
                    break

    return (score > 0.0), score


def extract_subreddit_interlinks(posts: list[dict[str, Any]]) -> tuple[list[tuple[str, str, float]], list[str]]:
    """Extract inline `r/<subname>` mentions and native crosspost links from Reddit objects."""
    edges: list[tuple[str, str, float]] = []
    discovered: list[str] = []
    seen_disc: set[str] = set()

    for post in posts:
        src = str(post.get("subreddit") or "").strip()
        if not src:
            continue
        text = f"{post.get('title', '')} {post.get('selftext', '')} {post.get('body', '')}"
        for target in SUB_MENTION_RE.findall(text):
            if target.lower() != src.lower():
                allowed, prior = classify_subreddit_topic(target)
                if allowed:
                    edges.append((src, target, max(1.0, prior)))
                    if target.lower() not in seen_disc:
                        seen_disc.add(target.lower())
                        discovered.append(target)

        for cp in (post.get("crosspost_parent_list") or []):
            if not isinstance(cp, dict):
                continue
            target = str(cp.get("subreddit") or "").strip()
            if target and target.lower() != src.lower():
                allowed, prior = classify_subreddit_topic(target, str(cp.get("title") or ""))
                if allowed:
                    edges.append((src, target, max(1.5, prior + 0.5)))
                    if target.lower() not in seen_disc:
                        seen_disc.add(target.lower())
                        discovered.append(target)

    return edges, discovered


def topic_sensitive_pagerank(
    nodes: set[str],
    weighted_edges: list[tuple[str, str, float]],
    seed_weights: dict[str, float],
    alpha: float = 0.85,
    iters: int = 12,
) -> dict[str, float]:
    """Haveliwala (WWW 2002) Topic-Sensitive Personalized PageRank over subreddit graph."""
    if not nodes:
        return {}
    adj: dict[str, list[tuple[str, float]]] = defaultdict(list)
    out_sum: dict[str, float] = defaultdict(float)

    for u, v, w in weighted_edges:
        if u in nodes and v in nodes and u != v and w > 0:
            adj[u].append((v, w))
            out_sum[u] += w
            # Add gentle reverse reinforcement so co-cited communities share authority
            adj[v].append((u, w * 0.65))
            out_sum[v] += w * 0.65

    total_seed = sum(max(0.0, seed_weights.get(n, 0.0)) for n in nodes)
    if total_seed <= 0:
        teleport = {n: 1.0 / len(nodes) for n in nodes}
    else:
        teleport = {n: max(0.0, seed_weights.get(n, 0.0)) / total_seed for n in nodes}

    ranks = {n: 1.0 / len(nodes) for n in nodes}
    for _ in range(iters):
        next_ranks = {n: (1.0 - alpha) * teleport[n] for n in nodes}
        dangling = 0.0
        for u in nodes:
            denom = out_sum.get(u, 0.0)
            if denom <= 0:
                dangling += ranks[u]
            else:
                share_base = alpha * ranks[u] / denom
                for v, w in adj[u]:
                    next_ranks[v] += share_base * w
        if dangling > 0:
            for n in nodes:
                next_ranks[n] += alpha * dangling * teleport[n]
        ranks = next_ranks
    return ranks


def extract_rm3_expansion_terms(
    buyer_texts: list[str],
    orig_terms: list[str],
    top_k: int = 6,
) -> list[str]:
    """Lavrenko & Croft (SIGIR 2001) RM3 Pseudo-Relevance Feedback term expansion."""
    if not buyer_texts:
        return []

    orig_set = {tok.strip().lower() for t in orig_terms for tok in t.split() if len(tok.strip()) >= 3}
    domain_anchors = {
        "hairfall", "hair", "thinning", "dandruff", "scalp", "hard water", "water",
        "collagen", "skin", "glow", "acne", "pigmentation", "weight", "fat", "belly",
        "glp-1", "protein", "whey", "oats", "bloating", "acidity", "gut", "constipation",
        "pcos", "pcod", "thyroid", "diabetes", "insulin", "tired", "fatigue", "energy",
        "sleep", "vitamin", "b12", "iron", "knee", "joint", "cholesterol", "breakfast",
        "diet", "nutrition", "postpartum", "minoxidil",
    }

    doc_count = len(buyer_texts)
    df: Counter[str] = Counter()
    tf_total: Counter[str] = Counter()

    for text in buyer_texts:
        low = (text or "").lower()
        unigrams = re.findall(r"[a-z0-9][a-z0-9\-]{2,20}", low)
        bigrams = [f"{unigrams[i]} {unigrams[i + 1]}" for i in range(len(unigrams) - 1)]
        seen_in_doc: set[str] = set()
        for tok in unigrams + bigrams:
            parts = tok.split()
            if any(p in _RM3_STOPWORDS or p.isdigit() for p in parts):
                continue
            if len(parts) == 2 and not (parts[0] in domain_anchors or parts[1] in domain_anchors):
                continue
            if len(parts) == 1 and tok not in domain_anchors:
                continue
            tf_total[tok] += 1.0 + (0.6 if len(parts) == 2 else 0.0)
            if tok not in seen_in_doc:
                seen_in_doc.add(tok)
                df[tok] += 1

    scored: list[tuple[float, str]] = []
    for term, tf in tf_total.items():
        if term in orig_set:
            continue
        idf = math.log(1.0 + (doc_count + 0.5) / (df[term] + 0.5))
        rm3_score = (tf / max(1.0, float(doc_count))) * idf
        scored.append((rm3_score, term))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [term for _, term in scored[:top_k]]


def is_relevant_comment_buyer(
    comment_text: str,
    extra_terms: Optional[list[str]] = None,
) -> bool:
    """Detect co-commenters inside South India buyer threads sharing personal needs/questions."""
    if not comment_text or len(comment_text.strip()) < 22:
        return False
    if re.search(r"[\u0400-\u04ff\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", comment_text):
        return False
    if is_non_buyer_or_seller(comment_text):
        return False

    low = f" {comment_text.lower()} "
    if any(ad in low for ad in ("you should just", "buy my", "dm me", "visit our", "link in bio", "use code")):
        return False

    health_cues = [
        "hair fall", "hairfall", "hair loss", "hair thinning", "dandruff", "scalp",
        "weight loss", "fat loss", "belly fat", "lose weight", "protein", "whey",
        "diet", "nutrition", "glp-1", "semaglutide", "mounjaro", "ozempic",
        "bloating", "acidity", "gut", "constipation", "pcos", "pcod", "thyroid",
        "collagen", "skin glow", "pigmentation", "vitamin d", "b12", "fatigue",
        "low energy", "knee pain", "joint pain", "cholesterol", "diabetes",
    ]
    for et in extra_terms or []:
        tok = et.strip().lower()
        if len(tok) >= 4 and tok not in health_cues:
            health_cues.append(tok)

    if not any(re.search(rf"(?<![a-z0-9]){re.escape(hc)}(?![a-z0-9])", low) for hc in health_cues):
        return False

    personal_need_cues = (
        "?", "same", "even i", "me too", "facing", "suffering", "struggling",
        "my wife", "my husband", "my mom", "my mother", "my dad", "my father",
        "i have been", "i'm also", "im also", "i am also", "any suggestion",
        "suggest", "recommend", "anyone tried", "how much", "which brand", "does it work",
        "looking for", "need help", "worried about", "what is the cost",
    )
    return any(pc in low for pc in personal_need_cues)


def load_graph_state(raw_graph: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Normalize persisted Knowledge Graph state from AppSetting JSON."""
    base = dict(raw_graph or {})
    nodes = dict(base.get("nodes") or {})
    edges = list(base.get("edges") or [])
    discovered_prefixes = dict(base.get("discovered_prefixes") or {})

    for sub in DEFAULT_GRAPH_SEED_SUBS:
        key = sub.lower()
        if key not in nodes:
            _, prior = classify_subreddit_topic(sub)
            nodes[key] = {
                "name": sub,
                "visits": 0,
                "yields": 0,
                "prior": prior or 1.2,
                "state": "",
            }
    return {
        "nodes": nodes,
        "edges": edges[-300:],
        "discovered_prefixes": discovered_prefixes,
    }


def upsert_graph_discovery(
    graph: dict[str, Any],
    sub_name: str,
    prior_boost: float = 0.0,
    source_sub: str = "",
    edge_weight: float = 1.0,
    state_tag: str = "",
) -> None:
    """Register a topically vetted subreddit node and optional directed interlink edge."""
    clean = (sub_name or "").strip()
    allowed, base_prior = classify_subreddit_topic(clean)
    if not allowed:
        return
    key = clean.lower()
    nodes = graph["nodes"]
    node = nodes.get(key)
    if node is None:
        nodes[key] = {
            "name": clean,
            "visits": 0,
            "yields": 0,
            "prior": round(base_prior + prior_boost, 2),
            "state": state_tag,
        }
    else:
        if prior_boost > 0:
            node["prior"] = round(min(12.0, float(node.get("prior", 1.0)) + prior_boost), 2)
        if state_tag and not node.get("state"):
            node["state"] = state_tag

    if source_sub and source_sub.lower() != key:
        s_key = source_sub.lower()
        if s_key in nodes:
            edges = graph["edges"]
            # Deduplicate repeated identical edges cleanly
            if not any(e[0].lower() == s_key and e[1].lower() == key for e in edges[-80:]):
                edges.append([nodes[s_key]["name"], clean, round(max(0.5, edge_weight), 2)])


def select_hop_subreddits(
    graph: dict[str, Any],
    target_terms: list[str],
    target_states: list[str],
    exclude_lower: Optional[set[str]] = None,
    limit: int = 8,
    allow_seed_first: bool = True,
) -> list[str]:
    """Select optimal next subreddits via Topic-Sensitive PageRank + Novelty Decay."""
    nodes_dict = graph.get("nodes") or {}
    excluded = set(exclude_lower or set())
    allowed_states = set(target_states or SOUTH_INDIA_STATES)

    name_by_key = {k: str(v.get("name") or k) for k, v in nodes_dict.items()}
    node_names = set(name_by_key.values())
    seed_weights: dict[str, float] = {}

    for k, meta in nodes_dict.items():
        name = name_by_key[k]
        ok, topic_prior = classify_subreddit_topic(name, target_terms=target_terms)
        if not ok:
            continue
        geo = detect_south_india_location("", source_hint=f"r/{name}", target_states=list(allowed_states))
        if geo["is_excluded_outside"]:
            continue
        state_bonus = 2.0 if geo["is_south_india"] else 0.0
        yields = float(meta.get("yields", 0) or 0)
        visits = float(meta.get("visits", 0) or 0)
        empirical = (yields + 1.0) / (visits + 2.0)
        stored_prior = float(meta.get("prior", 1.0) or 1.0)
        seed_weights[name] = (topic_prior + state_bonus + stored_prior * 0.4) * (0.6 + empirical)

    weighted_edges: list[tuple[str, str, float]] = []
    for raw_e in graph.get("edges") or []:
        if len(raw_e) >= 2:
            u = name_by_key.get(str(raw_e[0]).lower(), str(raw_e[0]))
            v = name_by_key.get(str(raw_e[1]).lower(), str(raw_e[1]))
            w = float(raw_e[2]) if len(raw_e) >= 3 else 1.0
            if u in node_names and v in node_names:
                weighted_edges.append((u, v, w))

    ppr = topic_sensitive_pagerank(node_names, weighted_edges, seed_weights)

    scored: list[tuple[float, str]] = []
    for k, meta in nodes_dict.items():
        name = name_by_key[k]
        if k in excluded or name not in seed_weights:
            continue
        visits = int(meta.get("visits", 0) or 0)
        yields = int(meta.get("yields", 0) or 0)
        # Novelty decay ensures Search 2, 3, 4 explore newly interlinked communities
        novelty = 1.0 / (1.0 + 0.65 * visits)
        if not allow_seed_first and visits > 0 and yields == 0:
            novelty *= 0.35
        yield_bonus = 1.0 + min(2.0, yields * 0.35)
        final_score = (ppr.get(name, 0.0) * 100.0 + seed_weights[name] * 0.35) * novelty * yield_bonus
        scored.append((final_score, name))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [name for _, name in scored[:limit]]


def pick_next_prefixes(
    graph: dict[str, Any],
    target_terms: list[str],
    target_states: list[str],
    count: int = 2,
) -> list[str]:
    """Select unseen dynamic subreddit_prefix candidates aligned with user goals & states."""
    candidates: list[str] = []
    for term in target_terms:
        for tok in re.findall(r"[a-z]{3,12}", term.lower()):
            if tok not in candidates and tok not in ("loss", "weight", "powder", "drink", "skin", "belly", "fat", "inch", "meal"):
                candidates.append(tok)
    state_prefix_map = {
        "Tamil Nadu": ["chennai", "tamil", "coimbatore", "madurai"],
        "Karnataka": ["bangalore", "bengaluru", "karnataka", "mysore"],
        "Kerala": ["kerala", "kochi", "trivandrum"],
        "Andhra Pradesh": ["telugu", "andhra", "vijayawada", "guntur", "vizag"],
    }
    for st in target_states or SOUTH_INDIA_STATES:
        for sp in state_prefix_map.get(st, []):
            if sp not in candidates:
                candidates.append(sp)
    for fallback in ("pcos", "hair", "fit", "indian", "diet", "nutri", "health", "glp1"):
        if fallback not in candidates:
            candidates.append(fallback)

    now_ts = int(datetime.now(timezone.utc).timestamp())
    cached = graph.get("discovered_prefixes") or {}
    fresh = [p for p in candidates if now_ts - int(cached.get(p, 0) or 0) > 86400]
    chosen = fresh[:count]
    for p in chosen:
        cached[p] = now_ts
    return chosen
