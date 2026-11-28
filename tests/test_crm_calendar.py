"""Tests for CRM status updates, DM tracking, call scheduling, and calendar exports."""

from __future__ import annotations


def test_full_crm_dm_status_and_calendar_workflow(client):
    # Create a lead on Reddit
    ingest = client.post(
        "/api/leads/ingest",
        json={
            "items": [
                {
                    "platform": "reddit",
                    "username": "alex_lifts",
                    "display_name": "Alex",
                    "post_text": "Best creatine recommendations for strength plateaus?",
                    "post_url": "https://www.reddit.com/r/Fitness/comments/test123/",
                    "external_post_id": "rd_123",
                }
            ]
        },
    )
    assert ingest.status_code == 200
    cust = ingest.json()["inserted_customers"][0]
    cid = cust["id"]
    assert cust["status"] == "new"

    # Opening DM increments count, resolves Reddit compose URL, and moves status -> pending
    dm_res = client.post(f"/api/customers/{cid}/dm-opened?move_to_pending=true")
    assert dm_res.status_code == 200
    dm_payload = dm_res.json()
    assert "reddit.com/message/compose" in dm_payload["dm_url"]
    assert dm_payload["customer"]["status"] == "pending"
    assert dm_payload["customer"]["dm_sent_count"] == 1

    # Update customer contact details & notes
    patch_res = client.patch(
        f"/api/customers/{cid}",
        json={
            "email": "alex@example.com",
            "phone": "+1-555-0101",
            "deal_value": 85.0,
            "notes": "Interested in creatine + protein bundle.",
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["email"] == "alex@example.com"
    assert patch_res.json()["deal_value"] == 85.0

    # Schedule a call -> updates status to call_scheduled + creates calendar event + links
    sched = client.post(
        f"/api/customers/{cid}/schedule-call",
        json={
            "start_at": "2026-12-05T15:30:00Z",
            "duration_mins": 30,
            "title": "Supplement Discovery Call — @alex_lifts",
            "meeting_link": "https://meet.google.com/abc-defg-hij",
            "notes": "Review creatine bundle pricing.",
        },
    )
    assert sched.status_code == 200
    ev = sched.json()
    assert ev["customer_id"] == cid
    assert "calendar.google.com/calendar/render" in ev["google_calendar_url"]
    assert "outlook.live.com/calendar" in ev["outlook_calendar_url"]

    # Verify customer updated to call_scheduled
    cust_after = client.get(f"/api/customers/{cid}").json()
    assert cust_after["status"] == "call_scheduled"

    # Download ICS file
    ics = client.get(ev["ics_download_url"])
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text
    assert "Supplement Discovery Call" in ics.text
    assert "text/calendar" in ics.headers["content-type"]

    # Mark synced & move customer to Success
    win = client.patch(f"/api/customers/{cid}", json={"status": "success"})
    assert win.status_code == 200
    assert win.json()["status"] == "success"

    # Check dashboard revenue & CSV export
    dash = client.get("/api/dashboard").json()
    assert dash["closed_revenue"] == 85.0
    assert dash["counts_by_status"]["success"] == 1

    csv_resp = client.get("/api/export/csv")
    assert csv_resp.status_code == 200
    assert "alex_lifts" in csv_resp.text
