import React, { useEffect, useState } from "react";
import { Bookmark, Play, Plus, PlusCircle, ShieldCheck, Sparkles, X } from "lucide-react";
import { api } from "../api";
import type { DedupeLedger, ScrapeRun, SettingsConfig } from "../types";
import { PlatformBadge } from "./PlatformBadge";

interface ScoutEngineViewProps {
  settings: SettingsConfig | null;
  onSettingsUpdated: (s: SettingsConfig) => void;
  onScrapeCompleted: (summaryText: string) => void;
}

const ALL_PLATFORMS = [
  { id: "reddit", label: "Reddit (Custom Subreddits + All Reddit)" },
  { id: "x", label: "X / Twitter (Public Search / API v2)" },
  { id: "bluesky", label: "Bluesky (Live Public API)" },
  { id: "mastodon", label: "Mastodon (Live Hashtag Feeds)" },
  { id: "lemmy", label: "Lemmy (Live Public Search)" },
  { id: "instagram", label: "Instagram (Apify / Quick Capture)" },
  { id: "tiktok", label: "TikTok (Apify / Quick Capture)" },
  { id: "facebook", label: "Facebook (Apify / Quick Capture)" },
];

export const ScoutEngineView: React.FC<ScoutEngineViewProps> = ({
  settings,
  onSettingsUpdated,
  onScrapeCompleted,
}) => {
  const [platforms, setPlatforms] = useState<string[]>(["reddit", "x", "bluesky", "mastodon", "lemmy"]);
  const [subreddits, setSubreddits] = useState<string[]>([
    "Fitness_India",
    "indianfitness",
    "TwoXIndia",
    "Fitness",
    "homegym",
    "Supplements",
    "loseit",
  ]);
  const [newSubInput, setNewSubInput] = useState("");
  const [searchAllReddit, setSearchAllReddit] = useState(true);
  const [batchSize, setBatchSize] = useState(10);
  const [keywordsInput, setKeywordsInput] = useState(
    "whey protein, protein, creatine, pre-workout, home gym, dumbbells, resistance bands, weight loss, recovery"
  );
  const [minIntent, setMinIntent] = useState(30);
  const [running, setRunning] = useState(false);
  const [runs, setRuns] = useState<ScrapeRun[]>([]);
  const [ledger, setLedger] = useState<DedupeLedger | null>(null);
  const [ledgerSearch, setLedgerSearch] = useState("");

  // Quick Capture form for gated platforms (Instagram, TikTok, X, FB, LinkedIn)
  const [capPlatform, setCapPlatform] = useState("instagram");
  const [capUsername, setCapUsername] = useState("");
  const [capDisplayName, setCapDisplayName] = useState("");
  const [capPostUrl, setCapPostUrl] = useState("");
  const [capPostText, setCapPostText] = useState("");
  const [capturing, setCapturing] = useState(false);

  const loadHistory = async () => {
    const [r, l] = await Promise.all([api.listScrapeRuns(), api.getDedupeLedger(ledgerSearch)]);
    setRuns(r);
    setLedger(l);
  };

  useEffect(() => {
    if (settings) {
      if (settings.enabled_platforms.length > 0) setPlatforms(settings.enabled_platforms);
      if (settings.target_keywords.length > 0) setKeywordsInput(settings.target_keywords.join(", "));
      if (settings.reddit_subreddits?.length > 0) setSubreddits(settings.reddit_subreddits);
      setSearchAllReddit(settings.reddit_search_all ?? true);
    }
  }, [settings]);

  useEffect(() => {
    loadHistory();
  }, [ledgerSearch]);

  const persistSubredditConfig = async (nextSubs: string[], nextSearchAll: boolean) => {
    if (!settings) return;
    const saved = await api.saveSettings({
      ...settings,
      reddit_subreddits: nextSubs,
      reddit_search_all: nextSearchAll,
    });
    onSettingsUpdated(saved);
  };

  const handleAddSubreddit = async () => {
    const clean = newSubInput.trim().replace(/^\/?r\//i, "").replace(/[^A-Za-z0-9_]/g, "");
    if (!clean) return;
    if (!subreddits.some((s) => s.toLowerCase() === clean.toLowerCase())) {
      const next = [...subreddits, clean];
      setSubreddits(next);
      await persistSubredditConfig(next, searchAllReddit);
    }
    setNewSubInput("");
  };

  const handleRemoveSubreddit = async (target: string) => {
    const next = subreddits.filter((s) => s !== target);
    setSubreddits(next);
    await persistSubredditConfig(next, searchAllReddit);
  };

  const togglePlatform = (id: string) => {
    setPlatforms((prev) => (prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]));
  };

  const handleRunLive = async () => {
    setRunning(true);
    try {
      const kws = keywordsInput
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      const res = await api.runScrape({
        platforms,
        keywords: kws,
        reddit_subreddits: subreddits,
        reddit_search_all: searchAllReddit,
        limit_per_platform: batchSize,
        min_intent_score: minIntent,
      });
      await loadHistory();
      onScrapeCompleted(
        `Scout finished: +${res.run.inserted_new} new leads added (blocked ${res.run.skipped_duplicate_post} dup posts & ${res.run.skipped_duplicate_user} repeat users).`
      );
    } finally {
      setRunning(false);
    }
  };

  const handleLoadSamples = async () => {
    setRunning(true);
    try {
      const res = await api.loadSampleLeads();
      await loadHistory();
      onScrapeCompleted(
        `Sample pack: +${res.run.inserted_new} added, ${res.run.skipped_duplicate_post + res.run.skipped_duplicate_user} duplicates blocked.`
      );
    } finally {
      setRunning(false);
    }
  };

  const handleQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    setCapturing(true);
    try {
      const res = await api.ingestManualBatch([
        {
          platform: capPlatform,
          username: capUsername,
          display_name: capDisplayName || capUsername,
          post_url: capPostUrl,
          post_text: capPostText,
        },
      ]);
      await loadHistory();
      if (res.run.inserted_new > 0) {
        setCapUsername("");
        setCapDisplayName("");
        setCapPostUrl("");
        setCapPostText("");
        onScrapeCompleted(`Captured @${capUsername} on ${capPlatform} and drafted DM.`);
      } else {
        onScrapeCompleted(
          `Skipped: this ${
            res.run.skipped_duplicate_post > 0 ? "post" : "user"
          } was already scraped previously (permanent dedupe protection).`
        );
      }
    } finally {
      setCapturing(false);
    }
  };

  const bookmarkletHref = `javascript:(function(){var p=location.hostname.includes('instagram')?'instagram':location.hostname.includes('tiktok')?'tiktok':location.hostname.includes('x.com')||location.hostname.includes('twitter')?'x':location.hostname.includes('reddit')?'reddit':location.hostname.includes('facebook')?'facebook':location.hostname.includes('linkedin')?'linkedin':'bluesky';var sel=window.getSelection().toString()||document.title;var u=prompt('Customer @username on '+p+':');if(!u)return;var txt=prompt('Post text / fitness need:',sel);if(!txt)return;fetch('${window.location.origin}/api/leads/ingest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items:[{platform:p,username:u,post_url:location.href,post_text:txt}]})}).then(r=>r.json()).then(d=>alert(d.run.inserted_new>0?'Saved to StrideDesk!':'Already in StrideDesk dedupe ledger.')).catch(e=>alert('StrideDesk error: '+e));})();`;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 }}>
          <div>
            <h2>
              Live Social Scout{" "}
              <span
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 12,
                  padding: "3px 9px",
                  borderRadius: 999,
                  background: "var(--accent-soft)",
                  color: "var(--accent)",
                  border: "1px solid var(--accent-border)",
                  verticalAlign: "middle",
                  marginLeft: 6,
                }}
              >
                Audience: {settings?.target_region || "India"} ({settings?.currency_symbol || "₹"})
              </span>
            </h2>
            <p style={{ color: "var(--ink-secondary)", margin: 0, fontSize: 13.5 }}>
              Fetches {batchSize} posts at a time across your chosen platforms &amp; subreddits. Every post and user is locked in SQLite so they can never be scraped twice.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button className="btn" onClick={handleLoadSamples} disabled={running}>
              <Sparkles size={14} />
              Load Sample Leads
            </button>
            <button className="btn btn-primary" onClick={handleRunLive} disabled={running || platforms.length === 0}>
              <Play size={14} />
              {running ? "Scouting..." : `Find ${batchSize} Leads`}
            </button>
          </div>
        </div>

        <div style={{ marginTop: 16 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)", marginBottom: 8 }}>
            Platforms to Scan
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {ALL_PLATFORMS.map((p) => {
              const active = platforms.includes(p.id);
              return (
                <button
                  key={p.id}
                  type="button"
                  className={`pill-btn ${active ? "active" : ""}`}
                  onClick={() => togglePlatform(p.id)}
                >
                  {p.label}
                </button>
              );
            })}
          </div>
        </div>

        <div
          style={{
            marginTop: 16,
            padding: 14,
            borderRadius: 10,
            background: "var(--bg-canvas)",
            border: "1px solid var(--border)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
            <div style={{ fontSize: 12.5, fontWeight: 700 }}>
              Reddit Subreddits (Add any community worldwide or in India)
            </div>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, cursor: "pointer", fontWeight: 600 }}>
              <input
                type="checkbox"
                checked={searchAllReddit}
                onChange={async (e) => {
                  const val = e.target.checked;
                  setSearchAllReddit(val);
                  await persistSubredditConfig(subreddits, val);
                }}
              />
              Also auto-discover across all of Reddit
            </label>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
            {subreddits.map((s) => (
              <span
                key={s}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 5,
                  padding: "4px 9px",
                  borderRadius: 999,
                  background: "var(--bg-surface)",
                  border: "1px solid var(--border-strong)",
                  fontFamily: "var(--font-mono)",
                  fontSize: 12,
                }}
              >
                r/{s}
                <button
                  type="button"
                  style={{ border: "none", background: "transparent", cursor: "pointer", padding: 0, display: "inline-flex" }}
                  onClick={() => handleRemoveSubreddit(s)}
                  title={`Remove r/${s}`}
                >
                  <X size={12} color="var(--ink-muted)" />
                </button>
              </span>
            ))}
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <input
              style={{
                flex: 1,
                maxWidth: 320,
                padding: "7px 11px",
                borderRadius: 6,
                border: "1px solid var(--border-strong)",
                background: "var(--bg-surface)",
              }}
              placeholder="Add any subreddit (e.g. bangalore, running, yoga)..."
              value={newSubInput}
              onChange={(e) => setNewSubInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  handleAddSubreddit();
                }
              }}
            />
            <button type="button" className="btn btn-sm" onClick={handleAddSubreddit}>
              <Plus size={14} /> Add Subreddit
            </button>
          </div>
        </div>

        <div className="form-grid" style={{ marginTop: 14 }}>
          <div className="field" style={{ gridColumn: "span 2" }}>
            <label>Fitness Target Keywords (comma separated)</label>
            <input value={keywordsInput} onChange={(e) => setKeywordsInput(e.target.value)} />
          </div>
          <div className="field">
            <label>Posts Per Click</label>
            <select value={batchSize} onChange={(e) => setBatchSize(Number(e.target.value))}>
              <option value={10}>10 posts at a time (Recommended)</option>
              <option value={20}>20 posts at a time</option>
              <option value={30}>30 posts at a time</option>
            </select>
          </div>
          <div className="field">
            <label>Min Intent Score (0–100)</label>
            <input
              type="number"
              min={0}
              max={100}
              value={minIntent}
              onChange={(e) => setMinIntent(Number(e.target.value))}
            />
          </div>
        </div>
      </div>

      <div className="form-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))" }}>
        <div className="panel">
          <h3>Quick Capture (Instagram, TikTok, X, Facebook, LinkedIn)</h3>
          <p style={{ fontSize: 12.5, color: "var(--ink-secondary)", marginTop: 0 }}>
            Paste any post or profile you spot while browsing. Runs the exact same permanent deduplication and DM drafting pipeline.
          </p>
          <form onSubmit={handleQuickCapture} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div className="form-grid">
              <div className="field">
                <label>Platform</label>
                <select value={capPlatform} onChange={(e) => setCapPlatform(e.target.value)}>
                  <option value="instagram">Instagram</option>
                  <option value="tiktok">TikTok</option>
                  <option value="x">X / Twitter</option>
                  <option value="facebook">Facebook</option>
                  <option value="linkedin">LinkedIn</option>
                  <option value="threads">Threads</option>
                  <option value="reddit">Reddit</option>
                </select>
              </div>
              <div className="field">
                <label>Username / Handle</label>
                <input
                  required
                  value={capUsername}
                  onChange={(e) => setCapUsername(e.target.value)}
                  placeholder="@fit_sarah"
                />
              </div>
            </div>

            <div className="form-grid">
              <div className="field">
                <label>Display Name (optional)</label>
                <input
                  value={capDisplayName}
                  onChange={(e) => setCapDisplayName(e.target.value)}
                  placeholder="Sarah Miller"
                />
              </div>
              <div className="field">
                <label>Post URL (optional)</label>
                <input
                  value={capPostUrl}
                  onChange={(e) => setCapPostUrl(e.target.value)}
                  placeholder="https://instagram.com/p/..."
                />
              </div>
            </div>

            <div className="field">
              <label>What did they post or ask?</label>
              <textarea
                required
                rows={3}
                value={capPostText}
                onChange={(e) => setCapPostText(e.target.value)}
                placeholder="e.g. Looking for a clean pre-workout without tingles..."
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={capturing}>
              <PlusCircle size={14} />
              {capturing ? "Saving..." : "Capture Lead & Generate DM"}
            </button>
          </form>

          <div
            style={{
              marginTop: 14,
              padding: 11,
              borderRadius: 8,
              background: "var(--bg-canvas)",
              border: "1px solid var(--border)",
              fontSize: 12.5,
            }}
          >
            <div style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
              <Bookmark size={13} /> 1-Click Chrome Bookmarklet
            </div>
            <div style={{ color: "var(--ink-secondary)", marginBottom: 8 }}>
              Drag this button to your Chrome bookmarks bar. Click it on any Instagram, TikTok, X, or Facebook tab to send that customer straight into StrideDesk:
            </div>
            <a className="btn btn-soft btn-sm" href={bookmarkletHref}>
              + Send to StrideDesk
            </a>
          </div>
        </div>

        <div className="panel">
          <h3>Recent Scout Runs</h3>
          {runs.length === 0 ? (
            <p style={{ color: "var(--ink-secondary)", fontSize: 13 }}>No scout runs yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>New</th>
                    <th>Dup Posts</th>
                    <th>Dup Users</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.slice(0, 8).map((r) => (
                    <tr key={r.id}>
                      <td style={{ fontFamily: "var(--font-mono)", fontSize: 11.5 }}>
                        {new Date(r.started_at).toLocaleTimeString()}
                        <div style={{ color: "var(--ink-muted)" }}>{r.mode}</div>
                      </td>
                      <td style={{ fontWeight: 700, color: "var(--status-success)" }}>+{r.inserted_new}</td>
                      <td>{r.skipped_duplicate_post}</td>
                      <td>{r.skipped_duplicate_user}</td>
                      <td style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{r.notes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 12 }}>
          <div>
            <h3 style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <ShieldCheck size={18} color="var(--status-success)" />
              Permanent Deduplication Ledger
            </h3>
            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
              {ledger?.total_seen_posts ?? 0} posts and {ledger?.total_seen_users ?? 0} users permanently locked—never scraped twice, even if rejected or removed.
            </div>
          </div>
          <input
            style={{
              padding: "7px 11px",
              borderRadius: 6,
              border: "1px solid var(--border-strong)",
              minWidth: 220,
            }}
            placeholder="Filter locked users or platforms..."
            value={ledgerSearch}
            onChange={(e) => setLedgerSearch(e.target.value)}
          />
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Platform</th>
                <th>Locked Username</th>
                <th>External ID</th>
                <th>First Seen</th>
              </tr>
            </thead>
            <tbody>
              {(ledger?.seen_users || []).slice(0, 25).map((u) => (
                <tr key={u.id}>
                  <td>
                    <PlatformBadge platform={u.platform} />
                  </td>
                  <td style={{ fontFamily: "var(--font-mono)" }}>@{u.username_norm}</td>
                  <td style={{ fontFamily: "var(--font-mono)", fontSize: 11.5, color: "var(--ink-muted)" }}>
                    {u.user_external_id || "—"}
                  </td>
                  <td style={{ fontFamily: "var(--font-mono)", fontSize: 11.5 }}>
                    {new Date(u.first_seen_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
