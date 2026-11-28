# StrideDesk — Fitness Lead Scout, DM Desk & Client Pipeline

StrideDesk is a local-first web workspace built for a fitness product marketer to discover potential buyers on social media, open personalized DMs with one click, prevent ever scraping the same post or user twice, and manage every prospect through `Pending`, `Call Scheduled` (with Google/Outlook/`.ics` calendar sync), `Success`, and `Rejected`.

## Key Features

- **Multi-Platform Scout + Universal Capture**:
  - **Live public discovery** out of the box across **Bluesky**, **Mastodon**, and **Lemmy**, plus optional API connectors for **Reddit OAuth**, **X (Twitter) API v2**, and **Apify** (Instagram / TikTok / Facebook).
  - **Quick Capture & 1-Click Chrome Bookmarklet** for grabbing leads directly while browsing **Instagram, TikTok, X, Facebook, LinkedIn, Threads, or Reddit**.
- **Permanent Post & User Deduplication (`seen_posts` + `seen_users`)**:
  - Backed by SQLite `UNIQUE` constraints. Even if a customer card is rejected or deleted, that post and user remain permanently locked in the Dedupe Ledger and will never be scraped again.
- **1-Click DM Launcher + Editable Openers**:
  - Generates natural, non-spammy DMs tailored to the person's fitness post and your product catalog (`Friendly`, `Punchy`, `Coach` tones), copies to clipboard, and opens the platform's direct messaging URL (`ig.me/m/...`, `m.me/...`, `reddit.com/message/compose`, etc.).
- **CRM Pipeline & Calendar Sync**:
  - Full persistent customer records in SQLite (`data/stridedesk.db` in WAL mode), activity timeline, deal value tracking, CSV/JSON full export, built-in monthly/agenda Calendar view, and 1-click **Google Calendar**, **Outlook**, and **`.ics`** export when scheduling calls.
- **Scout Copilot (Grok-style Smart Virtual Assistant)**:
  - Conversational, sharp, database-aware assistant that ranks hot leads, drafts/rewrites DMs, handles pricing objections, and optionally connects to **xAI Grok**, **Gemini**, or **OpenAI** API keys in Setup.

## Running Locally

1. Install Python dependencies (if not already installed):
   ```bash
   pip install -r requirements.txt
   ```
2. Build the frontend (already built if `frontend/dist` exists):
   ```bash
   cd frontend && npm install && npm run build
   ```
3. Start the app:
   - **Windows**: double-click `start.bat`
   - **MacBook (macOS)**: double-click `start-mac.command` (if macOS asks for permission the first time, run `chmod +x start-mac.command` once in Terminal, or run `bash start-mac.command`)
   - **Manual command**:
     ```bash
     python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
     ```
4. Open `http://127.0.0.1:8000` in your browser.

## Running Automated Tests

```bash
python -m pytest tests/
```
