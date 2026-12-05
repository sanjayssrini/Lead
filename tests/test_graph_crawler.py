"""Unit tests for the 3-Hop Interlinked Graph Crawler, PageRank, RM3 expansion, and geo-inference."""

from __future__ import annotations

from backend.graph_crawler import (
    classify_subreddit_topic,
    extract_rm3_expansion_terms,
    extract_subreddit_interlinks,
    is_relevant_comment_buyer,
    load_graph_state,
    pick_next_prefixes,
    select_hop_subreddits,
    topic_sensitive_pagerank,
    upsert_graph_discovery,
)
from backend.intelligence import detect_south_india_location


def test_focused_crawler_classifier_blocks_noise_and_outside_regions():
    assert classify_subreddit_topic("FitTamil")[0] is True
    assert classify_subreddit_topic("Bangaloregym")[0] is True
    assert classify_subreddit_topic("GLP1India")[0] is True
    assert classify_subreddit_topic("twentieskerala")[0] is True

    # Must prune off-topic hobby, theatre, NSFW, and outside-India subs (Chakrabarti 1999)
    assert classify_subreddit_topic("BellyDanceCircleJerk")[0] is False
    assert classify_subreddit_topic("ClashOfClans")[0] is False
    assert classify_subreddit_topic("Theatres_vizag")[0] is False
    assert classify_subreddit_topic("KochiNSFW")[0] is False
    assert classify_subreddit_topic("ChennaiHoookUps")[0] is False
    assert classify_subreddit_topic("ChennaiHornyPeople")[0] is False
    assert classify_subreddit_topic("ChennaiSpaExperience")[0] is False
    assert classify_subreddit_topic("TamilRolePlaying")[0] is False
    assert classify_subreddit_topic("hyderabad_telugu")[0] is False


def test_dynamic_south_india_subname_geo_inference():
    assert detect_south_india_location("Need protein tips", source_hint="r/FitTamil")["state"] == "Tamil Nadu"
    assert detect_south_india_location("Best gym routine", source_hint="r/Bangaloregym")["state"] == "Karnataka"
    assert detect_south_india_location("Hair fall tips", source_hint="r/twentieskerala")["state"] == "Kerala"
    assert detect_south_india_location("Dermatologist needed", source_hint="r/guntur")["state"] == "Andhra Pradesh"

    outside = detect_south_india_location("Gym advice", source_hint="r/hyderabad_telugu")
    assert outside["is_south_india"] is False
    assert outside["is_excluded_outside"] is True


def test_interlink_extraction_and_topic_sensitive_pagerank_novelty():
    posts = [
        {
            "subreddit": "Chennai",
            "title": "Check r/FitTamil and avoid r/BellyDanceCircleJerk",
            "selftext": "Also crossposted below",
            "crosspost_parent_list": [{"subreddit": "GLP1India", "title": "Weight loss journey"}],
        }
    ]
    edges, disc = extract_subreddit_interlinks(posts)
    assert "FitTamil" in disc
    assert "GLP1India" in disc
    assert "BellyDanceCircleJerk" not in disc

    graph = load_graph_state(None)
    for src, dst, ew in edges:
        upsert_graph_discovery(graph, dst, prior_boost=1.0, source_sub=src, edge_weight=ew)

    first_pick = select_hop_subreddits(graph, ["weight loss", "protein"], ["Tamil Nadu"], limit=6)
    assert len(first_pick) == 6
    for s in first_pick:
        graph["nodes"][s.lower()]["visits"] += 2
    second_pick = select_hop_subreddits(graph, ["weight loss", "protein"], ["Tamil Nadu"], limit=6)
    # Novelty decay rotates into unvisited communities instead of repeating exhausted seeds
    assert len(set(second_pick) - set(first_pick)) >= 3

    ppr = topic_sensitive_pagerank({"A", "B", "C"}, [("A", "B", 2.0), ("B", "C", 1.5)], {"A": 2.0})
    assert abs(sum(ppr.values()) - 1.0) < 1e-6


def test_rm3_expansion_and_comment_buyer_detection():
    texts = [
        "Severe hairfall because of hard water and dandruff in Bengaluru, help!",
        "My hair thinning due to hard water started after shifting to Whitefield",
        "Hairfall and scalp itching from hard water, anyone tried collagen?",
    ]
    rm3 = extract_rm3_expansion_terms(texts, ["hairfall"], top_k=5)
    assert any("hard water" in t or "dandruff" in t or "thinning" in t for t in rm3)
    assert "bengaluru" not in " ".join(rm3)

    assert is_relevant_comment_buyer("My wife has severe hair fall too after moving here, any diet suggestions?") is True
    assert is_relevant_comment_buyer("Cost depends on which brand, usually 5k to 20k with potential side effects.") is False

    prefixes = pick_next_prefixes(load_graph_state(None), ["belly fat", "hairfall"], ["Tamil Nadu"], count=3)
    assert "belly" not in prefixes


def test_quora_rag_fusion_and_custom_keyword_priority():
    from backend.discovery_engine import build_rag_fusion_queries, parse_social_opengraph_html
    from backend.scraper import STATE_QUERY_ANCHORS

    queries = build_rag_fusion_queries(
        platform="quora",
        terms=["rosemary hair serum", "scalp care", "protein"],
        target_states=["Tamil Nadu", "Karnataka"],
        state_anchors=STATE_QUERY_ANCHORS,
        page_offset=1,
    )
    assert len(queries) == 6
    assert all("site:quora.com" in q for q in queries)
    assert "rosemary hair serum" in queries[0]

    meta = parse_social_opengraph_html(
        '<html><head><title>Which hair serum works best in Chennai hard water? - Quora</title>'
        '<meta property="og:description" content="Looking for genuine local feedback on rosemary serum." /></head></html>',
        "https://www.quora.com/Which-hair-serum-works-best-in-Chennai-hard-water",
        "quora",
    )
    assert "Which hair serum works best in Chennai hard water?" in meta["text"]
