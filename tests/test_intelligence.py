"""Tests for Scout Grok-style virtual assistant, intent scoring, and product CRUD."""

from __future__ import annotations


def test_intent_scoring_and_scout_assistant(client):
    # Load sample leads so DB has realistic multi-platform data
    client.post("/api/scrape/sample")

    # Ask Scout who to DM first
    r1 = client.post("/api/assistant/query", json={"message": "Who should I DM first today?"})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["engine"] == "local-scout"
    assert len(d1["reply"]) > 20
    assert len(d1["actions"]) >= 1

    # Ask Scout to rewrite DM in punchy tone for first customer
    custs = client.get("/api/customers").json()
    first_id = custs[0]["id"]
    r2 = client.post(
        "/api/assistant/query",
        json={"message": "Rewrite DM in a punchy tone", "customer_id": first_id},
    )
    assert r2.status_code == 200
    assert r2.json()["suggested_dm"] is not None
    assert any(a["type"] == "apply_dm" for a in r2.json()["actions"])

    # Ask Scout about pipeline stats
    r3 = client.post("/api/assistant/query", json={"message": "Show pipeline stats"})
    assert r3.status_code == 200
    assert "Total Prospects Stored" in r3.json()["reply"]

    # Product catalog CRUD
    prod = client.post(
        "/api/products",
        json={
            "name": "Electrolyte Recovery Sticks",
            "category": "Recovery",
            "price": 29.0,
            "pitch": "sugar-free sodium + potassium hydration",
            "keywords": ["hydration", "cramp", "electrolyte"],
            "product_url": "",
            "active": True,
        },
    )
    assert prod.status_code == 200
    pid = prod.json()["id"]
    all_prods = client.get("/api/products").json()
    assert any(p["id"] == pid for p in all_prods)


def test_indian_audience_defaults_and_reddit_x_enabled(client):
    cfg = client.get("/api/settings").json()
    assert cfg["target_region"] == "India"
    assert cfg["currency_symbol"] == "₹"
    assert "reddit" in cfg["enabled_platforms"]
    assert "x" in cfg["enabled_platforms"]
    assert cfg["reddit_search_all"] is True
    assert "Fitness_India" in cfg["reddit_subreddits"]

    prods = client.get("/api/products").json()
    assert any(p["price"] >= 799.0 for p in prods)


def test_smart_competitor_budget_timestamp_and_subreddit_assistant(client):
    # Ingest X post with Snowflake ID so exact post_created_at is decoded automatically
    res = client.post(
        "/api/leads/ingest",
        json={
            "items": [
                {
                    "platform": "x",
                    "username": "ramya_ranjini",
                    "display_name": "Ramya",
                    "post_text": "Tired of MuscleBlaze bloating, looking for clean whey protein under ₹2500 in India?",
                    "post_url": "https://x.com/ramya_ranjini/status/2065657123619697146",
                    "external_post_id": "2065657123619697146",
                }
            ]
        },
    ).json()
    cust = res["inserted_customers"][0]
    assert cust["post_created_at"] is not None
    assert "2026-06-13" in cust["post_created_at"]
    assert cust["intent_score"] >= 80
    assert "MuscleBlaze" in cust["assistant_summary"]

    # Ask Scout for score breakdown
    why = client.post(
        "/api/assistant/query",
        json={"message": "Why did they score this?", "customer_id": cust["id"]},
    ).json()
    assert "MuscleBlaze" in why["reply"]
    assert "₹2500" in why["reply"]

    # Ask Scout to add a subreddit
    sub = client.post(
        "/api/assistant/query",
        json={"message": "Add subreddit r/bangalore"},
    ).json()
    assert any(a["type"] == "add_subreddit" and a["payload"]["subreddit"] == "bangalore" for a in sub["actions"])


