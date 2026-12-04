import React, { useEffect, useState } from "react";
import { Bookmark, Download, Plus, Save, ShieldCheck, Trash2, X } from "lucide-react";
import { api } from "../api";
import type { DashboardSummary, DedupeLedger, DmTone, Product, SettingsConfig } from "../types";

interface SettingsHubProps {
  settings: SettingsConfig | null;
  dashboard?: DashboardSummary | null;
  onSettingsUpdated: (s: SettingsConfig) => void;
  onNotify: (msg: string) => void;
}

type SettingsTab = "products" | "topics" | "backup";

const FRIENDLY_PLATFORMS = [
  { id: "reddit", label: "Reddit" },
  { id: "instagram", label: "Instagram" },
  { id: "x", label: "X (Twitter)" },
  { id: "threads", label: "Threads" },
  { id: "facebook", label: "Facebook" },
];

export const SettingsHub: React.FC<SettingsHubProps> = ({
  settings,
  dashboard,
  onSettingsUpdated,
  onNotify,
}) => {
  const [tab, setTab] = useState<SettingsTab>("products");
  const [products, setProducts] = useState<Product[]>([]);
  const [form, setForm] = useState<SettingsConfig | null>(settings);
  const [keywordsText, setKeywordsText] = useState("");
  const [newCommunity, setNewCommunity] = useState("");
  const [newFbPage, setNewFbPage] = useState("");
  const [apifyIdsText, setApifyIdsText] = useState("");
  const [ledger, setLedger] = useState<DedupeLedger | null>(null);

  const [prodName, setProdName] = useState("");
  const [prodPrice, setProdPrice] = useState(1499);
  const [prodPitch, setProdPitch] = useState("");
  const [prodKeywords, setProdKeywords] = useState("");

  useEffect(() => {
    api.listProducts().then(setProducts);
    api.getDedupeLedger("").then(setLedger);
  }, []);

  useEffect(() => {
    if (settings) {
      setForm(settings);
      setKeywordsText(settings.target_keywords.join(", "));
      setApifyIdsText(settings.apify_dataset_ids.join(", "));
    }
  }, [settings]);

  const currency = form?.currency_symbol || "₹";

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    const created = await api.createProduct({
      name: prodName,
      category: "Fitness",
      price: Number(prodPrice) || 0,
      pitch: prodPitch,
      keywords: prodKeywords
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean),
      product_url: "",
      active: true,
    });
    setProducts((prev) => [...prev, created]);
    setProdName("");
    setProdPitch("");
    setProdKeywords("");
    onNotify(`Added "${created.name}" to your shop!`);
  };

  const handleDeleteProduct = async (id: number) => {
    await api.deleteProduct(id);
    setProducts((prev) => prev.filter((p) => p.id !== id));
    onNotify("Product removed.");
  };

  const handleSaveSettings = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!form) return;
    const payload: SettingsConfig = {
      ...form,
      target_keywords: keywordsText
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean),
      apify_dataset_ids: apifyIdsText
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean),
    };
    const saved = await api.saveSettings(payload);
    onSettingsUpdated(saved);
    onNotify("Saved your preferences!");
  };

  const togglePlatform = async (id: string) => {
    if (!form) return;
    const next = form.enabled_platforms.includes(id)
      ? form.enabled_platforms.filter((p) => p !== id)
      : [...form.enabled_platforms, id];
    if (next.length === 0) return;
    const updated = { ...form, enabled_platforms: next };
    setForm(updated);
    const saved = await api.saveSettings(updated);
    onSettingsUpdated(saved);
  };

  const addCommunity = async () => {
    if (!form) return;
    const clean = newCommunity.trim().replace(/^\/?r\//i, "").replace(/[^A-Za-z0-9_]/g, "");
    if (!clean) return;
    const curr = form.reddit_subreddits || [];
    if (!curr.some((s) => s.toLowerCase() === clean.toLowerCase())) {
      const updated = { ...form, reddit_subreddits: [...curr, clean] };
      setForm(updated);
      const saved = await api.saveSettings(updated);
      onSettingsUpdated(saved);
    }
    setNewCommunity("");
  };

  const removeCommunity = async (sub: string) => {
    if (!form) return;
    const updated = {
      ...form,
      reddit_subreddits: (form.reddit_subreddits || []).filter((s) => s !== sub),
    };
    setForm(updated);
    const saved = await api.saveSettings(updated);
    onSettingsUpdated(saved);
  };

  const addFbPage = async () => {
    if (!form) return;
    let clean = newFbPage.trim();
    if (!clean) return;
    if (clean.toLowerCase().includes("facebook.com/")) {
      const m = clean.match(/facebook\.com\/([^/?#]+)/i);
      clean = m?.[1] || clean;
    }
    clean = clean.replace(/^@/, "").trim();
    if (!clean) return;
    const curr = form.facebook_page_ids || [];
    if (!curr.some((p) => p.toLowerCase() === clean.toLowerCase())) {
      const updated = { ...form, facebook_page_ids: [...curr, clean] };
      setForm(updated);
      const saved = await api.saveSettings(updated);
      onSettingsUpdated(saved);
    }
    setNewFbPage("");
  };

  const removeFbPage = async (pageId: string) => {
    if (!form) return;
    const updated = {
      ...form,
      facebook_page_ids: (form.facebook_page_ids || []).filter((p) => p !== pageId),
    };
    setForm(updated);
    const saved = await api.saveSettings(updated);
    onSettingsUpdated(saved);
  };

  const bookmarkletHref = `javascript:(function(){var p=location.hostname.includes('instagram')?'instagram':location.hostname.includes('threads')?'threads':location.hostname.includes('x.com')||location.hostname.includes('twitter')?'x':location.hostname.includes('reddit')?'reddit':'facebook';var sel=window.getSelection().toString()||document.title;var u=prompt('Customer @username on '+p+':');if(!u)return;var txt=prompt('What did they write?',sel);if(!txt)return;fetch('${window.location.origin}/api/leads/ingest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items:[{platform:p,username:u,post_url:location.href,post_text:txt}]})}).then(r=>r.json()).then(d=>alert(d.run.inserted_new>0?'Saved to StrideDesk!':'Already saved earlier.')).catch(e=>alert('StrideDesk error: '+e));})();`;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="filter-pills">
        <button
          className={`pill-btn ${tab === "products" ? "active" : ""}`}
          onClick={() => setTab("products")}
        >
          My Fitness Products
        </button>
        <button
          className={`pill-btn ${tab === "topics" ? "active" : ""}`}
          onClick={() => setTab("topics")}
        >
          What to Search &amp; Instagram Helper
        </button>
        <button
          className={`pill-btn ${tab === "backup" ? "active" : ""}`}
          onClick={() => setTab("backup")}
        >
          Save Spreadsheet &amp; Profile
        </button>
      </div>

      {tab === "products" && (
        <div className="panel">
          <h2>Products You Sell</h2>
          <p style={{ margin: "0 0 14px", fontSize: 13.5, color: "var(--ink-secondary)" }}>
            Your assistant reads these products and automatically picks the best match for each person.
          </p>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Product Name</th>
                  <th>Price</th>
                  <th>Short Description</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {products.map((p) => (
                  <tr key={p.id}>
                    <td style={{ fontWeight: 700 }}>{p.name}</td>
                    <td>
                      {currency}
                      {p.price.toFixed(0)}
                    </td>
                    <td style={{ fontSize: 13, color: "var(--ink-secondary)" }}>{p.pitch}</td>
                    <td>
                      <button
                        className="btn btn-sm"
                        onClick={() => handleDeleteProduct(p.id)}
                        title="Remove product"
                      >
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <form
            onSubmit={handleAddProduct}
            style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid var(--border)" }}
          >
            <div style={{ fontWeight: 700, marginBottom: 10 }}>Add Another Product</div>
            <div className="form-grid">
              <div className="field">
                <label>Product Name</label>
                <input
                  required
                  value={prodName}
                  onChange={(e) => setProdName(e.target.value)}
                  placeholder="e.g. Plant Protein (Chocolate)"
                />
              </div>
              <div className="field">
                <label>Price ({currency})</label>
                <input
                  type="number"
                  value={prodPrice}
                  onChange={(e) => setProdPrice(Number(e.target.value))}
                />
              </div>
              <div className="field">
                <label>Words people search for</label>
                <input
                  value={prodKeywords}
                  onChange={(e) => setProdKeywords(e.target.value)}
                  placeholder="vegan, plant protein, dairy free"
                />
              </div>
            </div>
            <div className="field" style={{ marginTop: 10 }}>
              <label>Why is it great? (1 simple sentence)</label>
              <input
                required
                value={prodPitch}
                onChange={(e) => setProdPitch(e.target.value)}
                placeholder="smooth vegan protein that never feels heavy"
              />
            </div>
            <div style={{ marginTop: 12 }}>
              <button type="submit" className="btn btn-primary btn-sm">
                <Plus size={14} /> Add to My Shop
              </button>
            </div>
          </form>
        </div>
      )}

      {tab === "topics" && form && (
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div className="panel">
            <h2>Where Should We Look for Customers?</h2>
            <p style={{ margin: "0 0 14px", fontSize: 13.5, color: "var(--ink-secondary)" }}>
              Pick your audience, topics, and communities. We remember{" "}
              <strong>{ledger?.total_seen_users ?? 0} people</strong> we&apos;ve already checked so nobody ever shows up twice.
            </p>

            <div className="form-grid" style={{ marginBottom: 14 }}>
              <div className="field">
                <label>Freshness Filter (No Old Posts!)</label>
                <select
                  value={form.max_post_age_days ?? 14}
                  onChange={(e) => setForm({ ...form, max_post_age_days: Number(e.target.value) })}
                >
                  <option value={1}>Last 24 Hours (Super Hot)</option>
                  <option value={3}>Last 3 Days</option>
                  <option value={7}>Last 7 Days</option>
                  <option value={14}>Last 14 Days (Recommended)</option>
                  <option value={30}>Last 30 Days</option>
                </select>
              </div>
              <div className="field">
                <label>Topics to look for</label>
                <input value={keywordsText} onChange={(e) => setKeywordsText(e.target.value)} />
              </div>
            </div>

            <div style={{ marginBottom: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 8 }}>
                <span style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink-secondary)" }}>
                  South India Target States (TN / KA / KL / AP):
                </span>
                <label style={{ fontSize: 12, display: "inline-flex", gap: 6, cursor: "pointer", fontWeight: 600 }}>
                  <input
                    type="checkbox"
                    checked={form.south_india_only ?? true}
                    onChange={(e) => setForm({ ...form, south_india_only: e.target.checked })}
                  />
                  Strict South India Only (exclude outside regions)
                </label>
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                {["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"].map((st) => {
                  const list = form.target_states || ["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"];
                  const active = list.includes(st);
                  return (
                    <button
                      key={st}
                      type="button"
                      className={`pill-btn ${active ? "active" : ""}`}
                      onClick={() => {
                        const next = active ? list.filter((x) => x !== st) : [...list, st];
                        if (next.length > 0) setForm({ ...form, target_states: next });
                      }}
                    >
                      {st}
                    </button>
                  );
                })}
              </div>
            </div>

            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink-secondary)", marginBottom: 8 }}>
                Apps searched automatically:
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                {FRIENDLY_PLATFORMS.map((p) => {
                  const active = form.enabled_platforms.includes(p.id);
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

            <div style={{ paddingTop: 12, borderTop: "1px solid var(--border)" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: 8,
                  marginBottom: 8,
                }}
              >
                <strong style={{ fontSize: 13 }}>Fitness Groups / Communities on Reddit</strong>
                <label style={{ fontSize: 12.5, display: "inline-flex", gap: 6, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={form.reddit_search_all}
                    onChange={(e) => setForm({ ...form, reddit_search_all: e.target.checked })}
                  />
                  Also search everywhere else on Reddit automatically
                </label>
              </div>

              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
                {(form.reddit_subreddits || []).map((s) => (
                  <span
                    key={s}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 5,
                      padding: "4px 10px",
                      borderRadius: 999,
                      background: "var(--bg-canvas)",
                      border: "1px solid var(--border-strong)",
                      fontSize: 12.5,
                    }}
                  >
                    {s}
                    <button
                      type="button"
                      style={{ border: "none", background: "transparent", cursor: "pointer", padding: 0 }}
                      onClick={() => removeCommunity(s)}
                    >
                      <X size={12} color="var(--ink-muted)" />
                    </button>
                  </span>
                ))}
              </div>

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <input
                  style={{
                    flex: 1,
                    maxWidth: 280,
                    padding: "8px 12px",
                    borderRadius: 999,
                    border: "1px solid var(--border-strong)",
                  }}
                  placeholder="Add group (e.g. yoga, running, bangalore)"
                  value={newCommunity}
                  onChange={(e) => setNewCommunity(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addCommunity();
                    }
                  }}
                />
                <button type="button" className="btn btn-sm" onClick={addCommunity}>
                  <Plus size={14} /> Add Group
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  style={{ marginLeft: "auto" }}
                  onClick={() => handleSaveSettings()}
                >
                  <Save size={14} /> Save Preferences
                </button>
              </div>
            </div>
          </div>

          <div className="panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 6 }}>
              <div>
                <h3 style={{ margin: 0 }}>Smart Web Discovery Framework (No API Keys Needed)</h3>
                <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--ink-secondary)", lineHeight: 1.5 }}>
                  Powered by <strong>ddgs Multi-Engine Search</strong> (Yahoo + Bing Chrome-TLS), <strong>Scrapling OpenGraph Extraction</strong>, and <strong>RAG-Fusion + Reciprocal Rank Fusion (RRF)</strong> across Instagram Reels &amp; Posts, Threads, Facebook Groups, X, and Reddit.
                </p>
              </div>
              <span
                style={{
                  fontSize: 12,
                  fontWeight: 700,
                  padding: "5px 10px",
                  borderRadius: 999,
                  background: "var(--bg-canvas)",
                  border: "1px solid var(--border-strong)",
                  color: "var(--status-success)",
                }}
              >
                Zero-Key Active
              </span>
            </div>

            <details style={{ marginTop: 12 }}>
              <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, color: "var(--ink-secondary)" }}>
                Optional: Official Meta / X API Override Tokens &amp; Strict Toggle
              </summary>
              <div style={{ marginTop: 12 }}>
                <label style={{ fontSize: 12.5, display: "inline-flex", gap: 6, cursor: "pointer", fontWeight: 600, marginBottom: 12 }}>
                  <input
                    type="checkbox"
                    checked={Boolean(form.strict_official_apis)}
                    onChange={(e) => setForm({ ...form, strict_official_apis: e.target.checked })}
                  />
                  Strict Official APIs Only (disable zero-key web discovery fallback)
                </label>

                <div className="form-grid">
                  <div className="field">
                    <label>X API v2 Bearer Token</label>
                    <input
                      type="password"
                      value={form.x_bearer_token}
                      placeholder="AAAA... (optional paid tier)"
                      onChange={(e) => setForm({ ...form, x_bearer_token: e.target.value })}
                    />
                  </div>
                  <div className="field">
                    <label>Meta Threads Access Token</label>
                    <input
                      type="password"
                      value={form.threads_access_token}
                      placeholder="THQ... (optional)"
                      onChange={(e) => setForm({ ...form, threads_access_token: e.target.value })}
                    />
                  </div>
                  <div className="field">
                    <label>Instagram Graph Access Token</label>
                    <input
                      type="password"
                      value={form.instagram_access_token}
                      placeholder="EAAG... (optional)"
                      onChange={(e) => setForm({ ...form, instagram_access_token: e.target.value })}
                    />
                  </div>
                  <div className="field">
                    <label>Instagram Business User ID</label>
                    <input
                      value={form.instagram_user_id}
                      placeholder="178414..."
                      onChange={(e) => setForm({ ...form, instagram_user_id: e.target.value })}
                    />
                  </div>
                  <div className="field">
                    <label>Facebook / Meta Graph Access Token</label>
                    <input
                      type="password"
                      value={form.facebook_access_token || ""}
                      placeholder="EAAG... (optional)"
                      onChange={(e) => setForm({ ...form, facebook_access_token: e.target.value })}
                    />
                  </div>
                </div>

                <div style={{ marginTop: 14, paddingTop: 12, borderTop: "1px solid var(--border)" }}>
                  <strong style={{ fontSize: 13 }}>Monitored South India Facebook Page IDs / Handles (Optional Graph API)</strong>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6, margin: "8px 0 10px" }}>
                    {(form.facebook_page_ids || []).map((pid) => (
                      <span
                        key={pid}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 5,
                          padding: "4px 10px",
                          borderRadius: 999,
                          background: "var(--bg-canvas)",
                          border: "1px solid var(--border-strong)",
                          fontSize: 12.5,
                        }}
                      >
                        {pid}
                        <button
                          type="button"
                          style={{ border: "none", background: "transparent", cursor: "pointer", padding: 0 }}
                          onClick={() => removeFbPage(pid)}
                        >
                          <X size={12} color="var(--ink-muted)" />
                        </button>
                      </span>
                    ))}
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <input
                      style={{
                        flex: 1,
                        maxWidth: 300,
                        padding: "8px 12px",
                        borderRadius: 999,
                        border: "1px solid var(--border-strong)",
                      }}
                      placeholder="Page ID, handle, or facebook.com/PageName"
                      value={newFbPage}
                      onChange={(e) => setNewFbPage(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          addFbPage();
                        }
                      }}
                    />
                    <button type="button" className="btn btn-sm" onClick={addFbPage}>
                      <Plus size={14} /> Add Page
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      style={{ marginLeft: "auto" }}
                      onClick={() => handleSaveSettings()}
                    >
                      <Save size={14} /> Save API Settings
                    </button>
                  </div>
                </div>
              </div>
            </details>
          </div>

          <div className="panel">
            <h3 style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Bookmark size={16} color="var(--accent)" /> Easy Chrome Button for Instagram &amp; Facebook
            </h3>
            <p style={{ fontSize: 13.5, color: "var(--ink-secondary)", marginTop: 4 }}>
              In addition to automatic public discovery, drag the button below onto your Chrome bookmarks bar. Whenever you spot someone inside an Instagram reel or private Facebook group, click it once to save them straight here!
            </p>
            <a className="btn btn-primary btn-sm" href={bookmarkletHref}>
              + Save Customer to StrideDesk
            </a>
          </div>
        </div>
      )}

      {tab === "backup" && form && (
        <form className="panel" onSubmit={handleSaveSettings}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 12,
              marginBottom: 16,
              paddingBottom: 16,
              borderBottom: "1px solid var(--border)",
            }}
          >
            <div>
              <h2>Your Shop Details &amp; Excel Export</h2>
              <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-secondary)" }}>
                Download all your saved customers into an Excel-ready spreadsheet anytime.
              </p>
              {dashboard?.database_backend && (
                <div
                  style={{
                    marginTop: 6,
                    fontSize: 12,
                    fontWeight: 600,
                    color: "var(--status-success)",
                  }}
                >
                  {dashboard.database_backend === "firestore"
                    ? "Cloud Synced: Firebase Auth + Cloud Firestore"
                    : "Connected Storage: Local SQLite Database"}
                </div>
              )}
            </div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={async () => {
                try {
                  await api.downloadCsv();
                  onNotify("Downloaded Excel CSV!");
                } catch (err) {
                  onNotify(`Export error: ${String(err)}`);
                }
              }}
            >
              <Download size={15} /> Download Excel Spreadsheet
            </button>
          </div>

          <div className="form-grid">
            <div className="field">
              <label>Your Business Name</label>
              <input
                value={form.brand_name}
                onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Your Name</label>
              <input
                value={form.client_name}
                onChange={(e) => setForm({ ...form, client_name: e.target.value })}
              />
            </div>
            <div className="field">
              <label>Default Message Mood</label>
              <select
                value={form.default_dm_tone}
                onChange={(e) => setForm({ ...form, default_dm_tone: e.target.value as DmTone })}
              >
                <option value="friendly">Warm &amp; Friendly</option>
                <option value="punchy">Short &amp; Sweet</option>
                <option value="coach">Helpful Coach</option>
                <option value="regional">South India Local Warmth (Tanglish/Regional)</option>
              </select>
            </div>
            <div className="field">
              <label>Your Video Call Link (Zoom / Google Meet)</label>
              <input
                value={form.default_meeting_link}
                onChange={(e) => setForm({ ...form, default_meeting_link: e.target.value })}
              />
            </div>
          </div>

          <div
            style={{
              marginTop: 18,
              padding: 12,
              borderRadius: 10,
              background: "var(--bg-canvas)",
              border: "1px solid var(--border)",
              display: "flex",
              alignItems: "center",
              gap: 10,
              fontSize: 13,
            }}
          >
            <ShieldCheck size={17} color="var(--status-success)" />
            <span>
              <strong>No-Repeat Protection Active:</strong> {ledger?.total_seen_users ?? 0} people and{" "}
              {ledger?.total_seen_posts ?? 0} posts safely remembered so you never message the same person twice.
            </span>
          </div>

          <details style={{ marginTop: 18 }}>
            <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, color: "var(--ink-secondary)" }}>
              Advanced Options (Optional AI Keys, Social API Keys &amp; JSON Backup)
            </summary>
            <div style={{ marginTop: 14, display: "flex", flexDirection: "column", gap: 14 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Optional AI Assistant Upgrade</label>
                  <select
                    value={form.llm_provider}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        llm_provider: e.target.value as SettingsConfig["llm_provider"],
                      })
                    }
                  >
                    <option value="local">Built-in Assistant (No Key Needed)</option>
                    <option value="xai">xAI Grok API</option>
                    <option value="gemini">Google Gemini API</option>
                    <option value="openai">OpenAI API</option>
                  </select>
                </div>
                <div className="field">
                  <label>AI API Key</label>
                  <input
                    type="password"
                    value={form.llm_api_key}
                    onChange={(e) => setForm({ ...form, llm_api_key: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label>Reddit Client ID</label>
                  <input
                    value={form.reddit_client_id}
                    onChange={(e) => setForm({ ...form, reddit_client_id: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label>Reddit Client Secret</label>
                  <input
                    type="password"
                    value={form.reddit_client_secret}
                    onChange={(e) => setForm({ ...form, reddit_client_secret: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label>Apify Token (Optional IG / FB)</label>
                  <input
                    type="password"
                    value={form.apify_token}
                    onChange={(e) => setForm({ ...form, apify_token: e.target.value })}
                  />
                </div>
              </div>
              <div className="field">
                <label>Apify Dataset IDs</label>
                <input value={apifyIdsText} onChange={(e) => setApifyIdsText(e.target.value)} />
              </div>
              <div>
                <a className="btn btn-sm" href="/api/export/json" download>
                  <Download size={13} /> Download Raw JSON Backup
                </a>
              </div>
            </div>
          </details>

          <div style={{ marginTop: 18, display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary">
              <Save size={14} /> Save Details
            </button>
          </div>
        </form>
      )}
    </div>
  );
};
