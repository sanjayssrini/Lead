"""Tests guaranteeing that scraped posts and users are never scraped twice."""

from __future__ import annotations


def test_post_and_user_deduplication_persists_across_rescrapes_and_deletions(client):
    # 1. First ingestion creates 1 customer card
    first = client.post(
        "/api/leads/ingest",
        json={
            "items": [
                {
                    "platform": "instagram",
                    "username": "@FitMaya_Test",
                    "display_name": "Maya Test",
                    "post_text": "Looking for clean protein powder recommendations without bloating!",
                    "post_url": "https://www.instagram.com/p/ABC123/?utm_source=ig_web",
                    "external_post_id": "ig_post_001",
                }
            ]
        },
    )
    assert first.status_code == 200
    d1 = first.json()
    assert d1["run"]["inserted_new"] == 1
    assert len(d1["inserted_customers"]) == 1
    cust_id = d1["inserted_customers"][0]["id"]
    assert d1["inserted_customers"][0]["dm_url"] == "https://ig.me/m/FitMaya_Test"

    # 2. Re-ingesting the exact same post (even with different tracking params or username case) is blocked
    dup_post = client.post(
        "/api/leads/ingest",
        json={
            "items": [
                {
                    "platform": "instagram",
                    "username": "someone_else_copy",
                    "post_text": "Duplicate post URL test",
                    "post_url": "https://instagram.com/p/ABC123",
                    "external_post_id": "ig_post_001",
                }
            ]
        },
    )
    assert dup_post.status_code == 200
    assert dup_post.json()["run"]["inserted_new"] == 0
    assert dup_post.json()["run"]["skipped_duplicate_post"] == 1

    # 3. A DIFFERENT post by the SAME user (normalized handle) is ALSO blocked
    dup_user = client.post(
        "/api/leads/ingest",
        json={
            "items": [
                {
                    "platform": "instagram",
                    "username": "fitmaya_test",
                    "post_text": "Second post asking about creatine recommendations!",
                    "post_url": "https://www.instagram.com/p/XYZ999/",
                    "external_post_id": "ig_post_999",
                }
            ]
        },
    )
    assert dup_user.status_code == 200
    assert dup_user.json()["run"]["inserted_new"] == 0
    assert dup_user.json()["run"]["skipped_duplicate_user"] == 1

    # 4. Rejecting or deleting the customer card MUST STILL block that post & user forever
    del_res = client.delete(f"/api/customers/{cust_id}")
    assert del_res.status_code == 200
    assert del_res.json()["dedupe_preserved"] is True

    after_delete = client.post(
        "/api/leads/ingest",
        json={
            "items": [
                {
                    "platform": "instagram",
                    "username": "FitMaya_Test",
                    "post_text": "Third post after card deleted",
                    "post_url": "https://www.instagram.com/p/NEW777/",
                    "external_post_id": "ig_post_777",
                }
            ]
        },
    )
    assert after_delete.status_code == 200
    assert after_delete.json()["run"]["inserted_new"] == 0
    assert after_delete.json()["run"]["skipped_duplicate_user"] == 1

    ledger = client.get("/api/dedupe/ledger").json()
    assert ledger["total_seen_posts"] >= 1
    assert ledger["total_seen_users"] >= 1


def test_sample_loader_is_idempotent(client):
    r1 = client.post("/api/scrape/sample")
    assert r1.status_code == 200
    assert r1.json()["run"]["inserted_new"] == 5

    r2 = client.post("/api/scrape/sample")
    assert r2.status_code == 200
    assert r2.json()["run"]["inserted_new"] == 0
    assert r2.json()["run"]["skipped_duplicate_post"] == 5


def test_inbox_clear_and_full_reset_preserve_crm_customers(client):
    client.post("/api/scrape/sample")
    custs = client.get("/api/customers").json()
    assert len(custs) == 5

    # Promote first lead to pending (CRM customer), leave other 4 in inbox ('new')
    promoted_id = custs[0]["id"]
    client.patch(f"/api/customers/{promoted_id}", json={"status": "pending"})

    # 1. Clear inbox only: deletes 4 'new' cards, keeps promoted customer AND keeps all 5 locked in dedupe
    clr = client.post("/api/customers/inbox/reset", json={"mode": "clear_inbox"})
    assert clr.status_code == 200
    assert clr.json()["deleted_inbox_count"] == 4
    assert clr.json()["cleared_dedupe_ledger"] is False
    assert len(client.get("/api/customers").json()) == 1

    # Re-loading samples still skips all 5 because clear_inbox preserves dedupe locks
    re_load = client.post("/api/scrape/sample").json()
    assert re_load["run"]["inserted_new"] == 0

    # 2. Full reset: resets unused dedupe history while protecting the promoted CRM customer
    rst = client.post("/api/customers/inbox/reset", json={"mode": "full_reset"})
    assert rst.status_code == 200
    assert rst.json()["cleared_dedupe_ledger"] is True

    re_load_after_reset = client.post("/api/scrape/sample").json()
    assert re_load_after_reset["run"]["inserted_new"] == 4
    assert re_load_after_reset["run"]["skipped_duplicate_post"] == 1

