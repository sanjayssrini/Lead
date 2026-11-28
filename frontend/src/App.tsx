import React, { useCallback, useEffect, useState } from "react";
import {
  CalendarPlus,
  MessageSquare,
  Play,
  Plus,
  RotateCcw,
  Search,
  Sparkles,
  Terminal,
  X,
} from "lucide-react";
import { api } from "./api";
import { AssistantPanel } from "./components/AssistantPanel";
import { CalendarView } from "./components/CalendarView";
import { LeadCard } from "./components/LeadCard";
import { LeadDrawer } from "./components/LeadDrawer";
import { PlatformBadge } from "./components/PlatformBadge";
import { ProductsSettingsView } from "./components/ProductsSettingsView";
import { ResetInboxModal } from "./components/ResetInboxModal";
import { ScheduleModal } from "./components/ScheduleModal";
import { ScoutEngineView } from "./components/ScoutEngineView";
import { Sidebar, type NavView } from "./components/Sidebar";
import type {
  AssistantAction,
  CalendarEvent,
  Customer,
  CustomerStatus,
  DashboardSummary,
  DmTone,
  SettingsConfig,
} from "./types";

const VIEW_TITLES: Record<NavView, { title: string; sub: string }> = {
  inbox: {
    title: "Scout Inbox",
    sub: "Step 1: Find 10 fresh buyers → Step 2: Copy & Send DM → Step 3: Update status below.",
  },
  pipeline: {
    title: "Customer Pipeline",
    sub: "Track every prospect from DM Sent → Call Booked → Customer Won.",
  },
  calendar: {
    title: "Calls & Calendar",
    sub: "Booked discovery calls with 1-click Google Calendar, Outlook, and .ICS sync.",
  },
  scout: {
    title: "Scout Engine & Dedupe Ledger",
    sub: "Manage platforms, custom subreddits, Quick Capture, and permanent repeat protection.",
  },
  settings: {
    title: "Fitness Products & Setup",
    sub: "Your product catalog, target keywords, subreddit defaults, LLM assistant, and backups.",
  },
};

const PIPELINE_STATUS_LABELS: Record<string, string> = {
  new: "Fresh Lead",
  pending: "DM Sent",
  call_scheduled: "Call Booked",
  success: "Won",
  rejected: "Passed",
};

export function App() {
  const [activeView, setActiveView] = useState<NavView>("inbox");
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([]);
  const [settings, setSettings] = useState<SettingsConfig | null>(null);

  const [pipelineStatusFilter, setPipelineStatusFilter] = useState<string>("all");
  const [platformFilter, setPlatformFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [pipelineDisplayMode, setPipelineDisplayMode] = useState<"cards" | "table">("cards");

  const [quickSubInput, setQuickSubInput] = useState("");
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [drawerCustomer, setDrawerCustomer] = useState<Customer | null>(null);
  const [scheduleCustomer, setScheduleCustomer] = useState<Customer | null>(null);
  const [resetModalOpen, setResetModalOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(true);

  const [scouting, setScouting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((curr) => (curr === msg ? null : curr)), 4200);
  }, []);

  const refreshAll = useCallback(async () => {
    const statusParam =
      activeView === "inbox"
        ? "new"
        : activeView === "pipeline"
        ? pipelineStatusFilter
        : "all";

    const [dash, list, events, cfg] = await Promise.all([
      api.getDashboard(),
      api.listCustomers({
        status: statusParam,
        platform: platformFilter,
        search: searchQuery,
      }),
      api.listCalendarEvents(),
      api.getSettings(),
    ]);
    setDashboard(dash);
    setCustomers(list);
    setCalendarEvents(events);
    setSettings(cfg);
  }, [activeView, pipelineStatusFilter, platformFilter, searchQuery]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleOpenDm = async (c: Customer, draftText: string) => {
    try {
      if (draftText !== c.drafted_dm) {
        await api.updateCustomer(c.id, { drafted_dm: draftText });
      }
      if (navigator.clipboard && draftText) {
        await navigator.clipboard.writeText(draftText).catch(() => {});
      }
      const res = await api.recordDmOpened(c.id, true);
      if (res.dm_url) {
        window.open(res.dm_url, "_blank", "noopener,noreferrer");
      }
      showToast(`Message copied & opened ${c.platform} DM for @${c.username}. Moved to DM Sent.`);
      await refreshAll();
    } catch (err) {
      showToast(`Could not open DM: ${String(err)}`);
    }
  };

  const handleUpdateStatus = async (c: Customer, status: CustomerStatus) => {
    const updated = await api.updateCustomer(c.id, { status });
    if (drawerCustomer?.id === c.id) setDrawerCustomer(updated);
    if (selectedCustomer?.id === c.id) setSelectedCustomer(updated);
    showToast(`@${c.username} marked ${PIPELINE_STATUS_LABELS[status] || status}.`);
    await refreshAll();
  };

  const handleDeleteCard = async (c: Customer) => {
    await api.deleteCustomer(c.id);
    if (drawerCustomer?.id === c.id) setDrawerCustomer(null);
    if (selectedCustomer?.id === c.id) setSelectedCustomer(null);
    showToast(`Deleted @${c.username} card (still blocked in Dedupe Ledger).`);
    await refreshAll();
  };

  const handleRegenerateDm = async (c: Customer, tone: DmTone) => {
    const updated = await api.regenerateDm(c.id, tone);
    setCustomers((prev) => prev.map((x) => (x.id === c.id ? updated : x)));
    if (selectedCustomer?.id === c.id) setSelectedCustomer(updated);
    if (drawerCustomer?.id === c.id) setDrawerCustomer(updated);
    showToast(`Rewrote DM in ${tone} tone.`);
  };

  const handleRunLiveScrape = async (overrideSubs?: string[]) => {
    setScouting(true);
    try {
      const enabled = settings?.enabled_platforms?.length
        ? settings.enabled_platforms
        : ["reddit", "x", "bluesky", "mastodon", "lemmy"];
      const res = await api.runScrape({
        platforms: enabled,
        keywords: settings?.target_keywords,
        reddit_subreddits: overrideSubs ?? settings?.reddit_subreddits,
        reddit_search_all: settings?.reddit_search_all ?? true,
        limit_per_platform: 10,
        min_intent_score: 30,
      });
      await refreshAll();
      showToast(
        `Fetched +${res.run.inserted_new} fresh leads (blocked ${res.run.skipped_duplicate_post} dup posts, ${res.run.skipped_duplicate_user} repeat users).`
      );
    } finally {
      setScouting(false);
    }
  };

  const handleAddQuickSubreddit = async (subRaw?: string) => {
    if (!settings) return;
    const clean = (subRaw ?? quickSubInput)
      .trim()
      .replace(/^\/?r\//i, "")
      .replace(/[^A-Za-z0-9_]/g, "");
    if (!clean) return;
    const current = settings.reddit_subreddits || [];
    if (!current.some((s) => s.toLowerCase() === clean.toLowerCase())) {
      const next = [...current, clean];
      const saved = await api.saveSettings({ ...settings, reddit_subreddits: next });
      setSettings(saved);
      showToast(`Added r/${clean} to Reddit Scout.`);
      setQuickSubInput("");
      return next;
    }
    setQuickSubInput("");
    return current;
  };

  const handleRemoveQuickSubreddit = async (sub: string) => {
    if (!settings) return;
    const next = (settings.reddit_subreddits || []).filter((s) => s !== sub);
    const saved = await api.saveSettings({ ...settings, reddit_subreddits: next });
    setSettings(saved);
  };

  const handleToggleSearchAllReddit = async () => {
    if (!settings) return;
    const saved = await api.saveSettings({
      ...settings,
      reddit_search_all: !settings.reddit_search_all,
    });
    setSettings(saved);
    showToast(
      saved.reddit_search_all
        ? "Reddit-wide auto-discovery enabled."
        : "Limited to your listed subreddits only."
    );
  };

  const handleLoadSamples = async () => {
    setScouting(true);
    try {
      const res = await api.loadSampleLeads();
      await refreshAll();
      showToast(
        `Sample leads: +${res.run.inserted_new} added (${
          res.run.skipped_duplicate_post + res.run.skipped_duplicate_user
        } duplicates skipped).`
      );
    } finally {
      setScouting(false);
    }
  };

  const handleResetInbox = async (mode: "clear_inbox" | "full_reset") => {
    const res = await api.resetInbox(mode);
    setSelectedCustomer(null);
    await refreshAll();
    showToast(
      mode === "full_reset"
        ? `Reset done: cleared ${res.deleted_inbox_count} inbox leads & reset dedupe history.`
        : `Cleared ${res.deleted_inbox_count} inbox leads (dedupe locks kept).`
    );
  };

  const handleAssistantAction = async (act: AssistantAction) => {
    if (act.type === "run_scrape") {
      await handleRunLiveScrape();
    } else if (act.type === "add_subreddit" && act.payload.subreddit) {
      const nextSubs = await handleAddQuickSubreddit(String(act.payload.subreddit));
      await handleRunLiveScrape(nextSubs);
    } else if (act.type === "navigate" && act.payload.view) {
      setActiveView(act.payload.view as NavView);
    } else if (act.type === "apply_dm" && act.payload.customer_id) {
      const id = Number(act.payload.customer_id);
      const updated = await api.updateCustomer(id, {
        drafted_dm: String(act.payload.drafted_dm || ""),
        dm_tone: (act.payload.tone as DmTone) || "friendly",
      });
      setSelectedCustomer(updated);
      await refreshAll();
      showToast(`Updated DM on @${updated.username}.`);
    } else if (act.type === "select_customer" && act.payload.customer_id) {
      const id = Number(act.payload.customer_id);
      const match = customers.find((x) => x.id === id);
      if (match) {
        setSelectedCustomer(match);
        setDrawerCustomer(match);
      } else {
        setActiveView("pipeline");
        setPipelineStatusFilter("all");
      }
    }
  };

  const visiblePipelineCustomers =
    activeView === "pipeline" && pipelineStatusFilter === "all"
      ? customers.filter((c) => c.status !== "new")
      : customers;

  const listToRender = activeView === "inbox" ? customers : visiblePipelineCustomers;
  const counts = dashboard?.counts_by_status || {};
  const meta = VIEW_TITLES[activeView];
  const curr = settings?.currency_symbol || "₹";

  return (
    <div className="app-shell">
      <Sidebar
        activeView={activeView}
        onSelectView={setActiveView}
        dashboard={dashboard}
        brandName={settings?.brand_name || "Fitness Marketing CRM"}
      />

      <main className="main-pane">
        <header className="topbar">
          <div className="page-title-block">
            <h1>{meta.title}</h1>
            <p>{meta.sub}</p>
          </div>

          <div className="topbar-actions">
            <button
              className="btn btn-primary"
              onClick={() => handleRunLiveScrape()}
              disabled={scouting}
            >
              <Play size={14} />
              {scouting ? "Finding 10 Leads..." : "Find 10 Leads"}
            </button>

            {activeView === "inbox" && (
              <button
                className="btn"
                onClick={() => setResetModalOpen(true)}
                title="Clear or reset Scout Inbox"
              >
                <RotateCcw size={14} />
                Clear / Reset Inbox
              </button>
            )}

            {!assistantOpen && (
              <button className="btn" onClick={() => setAssistantOpen(true)}>
                <Terminal size={14} />
                Ask Scout
              </button>
            )}
          </div>
        </header>

        <div className="workspace-scroll">
          {(activeView === "inbox" || activeView === "pipeline") && (
            <>
              <div className="kpi-strip">
                <div className="kpi-card">
                  <div className="kpi-label">Fresh Inbox</div>
                  <div className="kpi-value">{counts.new || 0}</div>
                  <div className="kpi-note">Ready to message</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">DM Sent</div>
                  <div className="kpi-value">{counts.pending || 0}</div>
                  <div className="kpi-note">Waiting reply</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">Calls Booked</div>
                  <div className="kpi-value">{counts.call_scheduled || 0}</div>
                  <div className="kpi-note">In your calendar</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">Customers Won</div>
                  <div className="kpi-value">{counts.success || 0}</div>
                  <div className="kpi-note">
                    {curr}
                    {(dashboard?.closed_revenue || 0).toFixed(0)} closed value
                  </div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-label">Dedupe Shield</div>
                  <div className="kpi-value">{dashboard?.seen_users_count || 0}</div>
                  <div className="kpi-note">Users never re-scraped</div>
                </div>
              </div>

              {activeView === "inbox" && settings && (
                <div
                  className="panel"
                  style={{
                    padding: "13px 16px",
                    marginBottom: 16,
                    display: "flex",
                    flexDirection: "column",
                    gap: 10,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      flexWrap: "wrap",
                      gap: 8,
                    }}
                  >
                    <div style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-secondary)" }}>
                      Reddit Sources &amp; Quick Add Subreddit{" "}
                      <span style={{ fontWeight: 400, color: "var(--ink-muted)" }}>
                        (fetches 10 fresh posts per click · {settings.target_region} target)
                      </span>
                    </div>
                    <button
                      type="button"
                      className={`pill-btn ${settings.reddit_search_all ? "active" : ""}`}
                      style={{ padding: "4px 10px", fontSize: 11.5 }}
                      onClick={handleToggleSearchAllReddit}
                    >
                      Search All Reddit: {settings.reddit_search_all ? "ON" : "OFF"}
                    </button>
                  </div>

                  <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                    {(settings.reddit_subreddits || []).map((s) => (
                      <span
                        key={s}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 5,
                          padding: "3px 9px",
                          borderRadius: 999,
                          background: "var(--bg-canvas)",
                          border: "1px solid var(--border)",
                          fontFamily: "var(--font-mono)",
                          fontSize: 11.5,
                        }}
                      >
                        r/{s}
                        <button
                          type="button"
                          style={{
                            border: "none",
                            background: "transparent",
                            cursor: "pointer",
                            padding: 0,
                            display: "inline-flex",
                          }}
                          onClick={() => handleRemoveQuickSubreddit(s)}
                          title={`Remove r/${s}`}
                        >
                          <X size={11} color="var(--ink-muted)" />
                        </button>
                      </span>
                    ))}

                    <form
                      style={{ display: "inline-flex", gap: 5, alignItems: "center" }}
                      onSubmit={(e) => {
                        e.preventDefault();
                        handleAddQuickSubreddit();
                      }}
                    >
                      <input
                        style={{
                          padding: "4px 9px",
                          borderRadius: 999,
                          border: "1px solid var(--border-strong)",
                          fontSize: 12,
                          width: 175,
                          background: "var(--bg-surface)",
                        }}
                        placeholder="+ Add subreddit (e.g. yoga)"
                        value={quickSubInput}
                        onChange={(e) => setQuickSubInput(e.target.value)}
                      />
                      <button type="submit" className="btn btn-sm" style={{ borderRadius: 999 }}>
                        <Plus size={12} /> Add
                      </button>
                    </form>
                  </div>
                </div>
              )}

              <div className="filter-bar">
                <div className="filter-pills">
                  {activeView === "pipeline" &&
                    [
                      { id: "all", label: "All Active & Closed" },
                      { id: "pending", label: "DM Sent" },
                      { id: "call_scheduled", label: "Call Booked" },
                      { id: "success", label: "Customer Won" },
                      { id: "rejected", label: "Passed" },
                    ].map((f) => (
                      <button
                        key={f.id}
                        className={`pill-btn ${pipelineStatusFilter === f.id ? "active" : ""}`}
                        onClick={() => setPipelineStatusFilter(f.id)}
                      >
                        {f.label}
                      </button>
                    ))}

                  {activeView === "inbox" && (
                    <span style={{ fontSize: 13, color: "var(--ink-secondary)", fontWeight: 600 }}>
                      {listToRender.length} fresh leads ranked hottest-first
                    </span>
                  )}
                </div>

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                  <select
                    style={{
                      padding: "6px 10px",
                      borderRadius: 6,
                      border: "1px solid var(--border)",
                      background: "var(--bg-surface)",
                    }}
                    value={platformFilter}
                    onChange={(e) => setPlatformFilter(e.target.value)}
                  >
                    <option value="all">All Platforms</option>
                    <option value="reddit">Reddit</option>
                    <option value="x">X / Twitter</option>
                    <option value="instagram">Instagram</option>
                    <option value="tiktok">TikTok</option>
                    <option value="facebook">Facebook</option>
                    <option value="bluesky">Bluesky</option>
                    <option value="mastodon">Mastodon</option>
                    <option value="lemmy">Lemmy</option>
                  </select>

                  <div className="search-input-wrap">
                    <Search size={14} color="var(--ink-muted)" />
                    <input
                      placeholder="Search handle, post, product..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                    />
                  </div>

                  {activeView === "pipeline" && (
                    <div style={{ display: "flex", gap: 4 }}>
                      <button
                        className={`btn btn-sm ${pipelineDisplayMode === "cards" ? "btn-soft" : ""}`}
                        onClick={() => setPipelineDisplayMode("cards")}
                      >
                        Cards
                      </button>
                      <button
                        className={`btn btn-sm ${pipelineDisplayMode === "table" ? "btn-soft" : ""}`}
                        onClick={() => setPipelineDisplayMode("table")}
                      >
                        Table
                      </button>
                    </div>
                  )}
                </div>
              </div>

              {listToRender.length === 0 ? (
                <div className="empty-state">
                  <h3>
                    {activeView === "inbox"
                      ? "Your Scout Inbox is empty"
                      : "No customers in this pipeline stage yet"}
                  </h3>
                  <p>
                    Click <strong>Find 10 Leads</strong> to pull 10 fresh buyers from your subreddits, all of Reddit, X, Bluesky, and Mastodon—or load the sample training pack to test cards immediately.
                  </p>
                  <div style={{ display: "flex", gap: 10, justifyContent: "center", flexWrap: "wrap" }}>
                    <button
                      className="btn btn-primary"
                      onClick={() => handleRunLiveScrape()}
                      disabled={scouting}
                    >
                      <Play size={14} /> Find 10 Leads
                    </button>
                    <button className="btn" onClick={handleLoadSamples} disabled={scouting}>
                      <Sparkles size={14} /> Load Sample Leads Pack
                    </button>
                    <button className="btn" onClick={() => setActiveView("scout")}>
                      Capture IG / TikTok / X Manually
                    </button>
                  </div>
                </div>
              ) : activeView === "pipeline" && pipelineDisplayMode === "table" ? (
                <div className="panel">
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Customer</th>
                          <th>Platform</th>
                          <th>Posted Time</th>
                          <th>Intent</th>
                          <th>Recommended Product</th>
                          <th>Status</th>
                          <th>Call / Value</th>
                          <th>Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {listToRender.map((c) => (
                          <tr key={c.id} onClick={() => setSelectedCustomer(c)}>
                            <td>
                              <strong>{c.display_name || c.username}</strong>
                              <div
                                style={{
                                  fontFamily: "var(--font-mono)",
                                  fontSize: 11.5,
                                  color: "var(--ink-muted)",
                                }}
                              >
                                @{c.username}
                              </div>
                            </td>
                            <td>
                              <PlatformBadge platform={c.platform} />
                            </td>
                            <td style={{ fontFamily: "var(--font-mono)", fontSize: 11.5 }}>
                              {c.post_created_at
                                ? new Date(c.post_created_at).toLocaleString()
                                : new Date(c.created_at).toLocaleString()}
                            </td>
                            <td style={{ fontFamily: "var(--font-mono)" }}>{c.intent_score}%</td>
                            <td>{c.recommended_product}</td>
                            <td>
                              <span className={`status-tag ${c.status}`}>
                                {PIPELINE_STATUS_LABELS[c.status] || c.status}
                              </span>
                            </td>
                            <td style={{ fontSize: 12 }}>
                              {c.call_scheduled_at
                                ? new Date(c.call_scheduled_at).toLocaleString()
                                : `${curr}${c.deal_value.toFixed(0)}`}
                            </td>
                            <td>
                              <div style={{ display: "flex", gap: 6 }}>
                                <button
                                  className="btn btn-sm btn-primary"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleOpenDm(c, c.drafted_dm);
                                  }}
                                >
                                  <MessageSquare size={12} /> DM
                                </button>
                                <button
                                  className="btn btn-sm"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setScheduleCustomer(c);
                                  }}
                                >
                                  <CalendarPlus size={12} />
                                </button>
                                <button
                                  className="btn btn-sm"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setDrawerCustomer(c);
                                  }}
                                >
                                  Edit
                                </button>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : (
                <div className="cards-grid">
                  {listToRender.map((c) => (
                    <LeadCard
                      key={c.id}
                      customer={c}
                      currencySymbol={curr}
                      isSelected={selectedCustomer?.id === c.id}
                      onSelect={setSelectedCustomer}
                      onOpenDetail={setDrawerCustomer}
                      onOpenDm={handleOpenDm}
                      onUpdateStatus={handleUpdateStatus}
                      onOpenSchedule={setScheduleCustomer}
                      onDelete={handleDeleteCard}
                      onSaveDraft={async (cust, text) => {
                        await api.updateCustomer(cust.id, { drafted_dm: text });
                        showToast(`Saved custom DM draft for @${cust.username}.`);
                      }}
                      onRegenerateDm={handleRegenerateDm}
                    />
                  ))}
                </div>
              )}
            </>
          )}

          {activeView === "calendar" && (
            <CalendarView
              events={calendarEvents}
              onMarkSynced={async (id) => {
                await api.markCalendarSynced(id);
                await refreshAll();
                showToast("Marked call as synced to calendar.");
              }}
              onSelectCustomerById={(cid) => {
                const match = customers.find((x) => x.id === cid);
                if (match) setDrawerCustomer(match);
              }}
            />
          )}

          {activeView === "scout" && (
            <ScoutEngineView
              settings={settings}
              onSettingsUpdated={(s) => setSettings(s)}
              onScrapeCompleted={async (msg) => {
                showToast(msg);
                await refreshAll();
              }}
            />
          )}

          {activeView === "settings" && (
            <ProductsSettingsView
              settings={settings}
              onSettingsUpdated={(s) => setSettings(s)}
              onNotify={showToast}
            />
          )}
        </div>
      </main>

      {assistantOpen && (
        <AssistantPanel
          selectedCustomer={selectedCustomer}
          defaultTone={settings?.default_dm_tone || "friendly"}
          onClose={() => setAssistantOpen(false)}
          onExecuteAction={handleAssistantAction}
        />
      )}

      <LeadDrawer
        customer={drawerCustomer}
        onClose={() => setDrawerCustomer(null)}
        onSave={async (cust, patch) => {
          const updated = await api.updateCustomer(cust.id, patch);
          setDrawerCustomer(updated);
          setSelectedCustomer(updated);
          showToast(`Saved CRM record for @${updated.username}.`);
          await refreshAll();
        }}
        onOpenDm={handleOpenDm}
        onOpenSchedule={(cust) => setScheduleCustomer(cust)}
        onDelete={handleDeleteCard}
      />

      {scheduleCustomer && (
        <ScheduleModal
          customer={scheduleCustomer}
          defaultMeetingLink={settings?.default_meeting_link || ""}
          onClose={() => setScheduleCustomer(null)}
          onSubmit={async (payload) => {
            const ev = await api.scheduleCall(scheduleCustomer.id, payload);
            await refreshAll();
            showToast(`Call booked with @${scheduleCustomer.username}.`);
            return ev;
          }}
          onMarkSynced={async (eventId) => {
            await api.markCalendarSynced(eventId);
            await refreshAll();
          }}
        />
      )}

      {resetModalOpen && (
        <ResetInboxModal
          inboxCount={counts.new || 0}
          onClose={() => setResetModalOpen(false)}
          onConfirm={handleResetInbox}
        />
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

export default App;
