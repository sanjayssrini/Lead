import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  HelpCircle,
  LayoutGrid,
  Play,
  PlusCircle,
  RotateCcw,
  Search,
  Sparkles,
  Square,
} from "lucide-react";
import { api } from "./api";
import {
  buildMergedDashboard,
  clearInboxFromStore,
  customerIdentityKey,
  filterCustomersForView,
  loadKnownExternalKeys,
  mergeCustomersIntoStore,
  mergeEventsIntoStore,
  removeCustomerFromStore,
} from "./storage";
import { AssistantPanel } from "./components/AssistantPanel";
import { CalendarView } from "./components/CalendarView";
import { FocusCard } from "./components/FocusCard";
import { LeadCard } from "./components/LeadCard";
import { LeadDrawer } from "./components/LeadDrawer";
import { QuickAddModal } from "./components/QuickAddModal";
import { ResetInboxModal } from "./components/ResetInboxModal";
import { ScheduleModal } from "./components/ScheduleModal";
import { SearchProgressCard } from "./components/SearchProgressCard";
import { SettingsHub } from "./components/SettingsHub";
import { TopNav, type NavView } from "./components/TopNav";
import { TutorialModal } from "./components/TutorialModal";
import type {
  AssistantAction,
  CalendarEvent,
  Customer,
  CustomerStatus,
  DashboardSummary,
  DmTone,
  SettingsConfig,
} from "./types";

const APPS_LIST = [
  { id: "reddit", label: "Reddit" },
  { id: "instagram", label: "Instagram" },
  { id: "x", label: "X (Twitter)" },
  { id: "threads", label: "Threads" },
  { id: "facebook", label: "Facebook" },
];

const TOPIC_PRESETS = [
  { label: "Protein & Supplements", keywords: ["whey protein", "protein", "creatine"], subs: ["Fitness_India", "indianfitness", "Supplements"] },
  { label: "Home Workouts", keywords: ["home gym", "dumbbells", "resistance bands"], subs: ["homegym", "Fitness", "Fitness_India"] },
  { label: "Weight Loss", keywords: ["weight loss", "fat loss", "cutting"], subs: ["loseit", "Fitness_India", "TwoXIndia"] },
  { label: "Running & Recovery", keywords: ["running", "recovery", "soreness"], subs: ["running", "Fitness_India", "Fitness"] },
  { label: "Yoga & Mobility", keywords: ["yoga", "pilates", "postpartum"], subs: ["yoga", "TwoXIndia", "Fitness"] },
  { label: "Indian Fitness", keywords: ["whey protein", "creatine", "home gym", "fitness"], subs: ["Fitness_India", "indianfitness", "TwoXIndia"] },
];

export function App() {
  const [activeView, setActiveView] = useState<NavView>("inbox");
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([]);
  const [settings, setSettings] = useState<SettingsConfig | null>(null);

  const [inboxMode, setInboxMode] = useState<"focus" | "grid">("focus");
  const [focusIndex, setFocusIndex] = useState(0);
  const [selectedTopics, setSelectedTopics] = useState<string[]>(["Indian Fitness", "Protein & Supplements"]);
  const [customTopic, setCustomTopic] = useState("");

  const [pipelineStatusFilter, setPipelineStatusFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");

  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [drawerCustomer, setDrawerCustomer] = useState<Customer | null>(null);
  const [scheduleCustomer, setScheduleCustomer] = useState<Customer | null>(null);
  const [quickAddOpen, setQuickAddOpen] = useState(false);
  const [resetModalOpen, setResetModalOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [tutorialOpen, setTutorialOpen] = useState(() => !localStorage.getItem("stridedesk_tutorial_v1"));

  const [scouting, setScouting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const ephemeralRef = useRef(false);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((curr) => (curr === msg ? null : curr)), 4200);
  }, []);

  const closeTutorial = () => {
    localStorage.setItem("stridedesk_tutorial_v1", "1");
    setTutorialOpen(false);
  };

  const syncCustomerLocally = useCallback((updated: Customer) => {
    const key = customerIdentityKey(updated);
    if (ephemeralRef.current) {
      mergeCustomersIntoStore([updated], { preferIncoming: true });
    }
    setCustomers((prev) => prev.map((x) => (customerIdentityKey(x) === key ? updated : x)));
    setDrawerCustomer((curr) => (curr && customerIdentityKey(curr) === key ? updated : curr));
    setSelectedCustomer((curr) => (curr && customerIdentityKey(curr) === key ? updated : curr));
  }, []);

  const runWithRestore = useCallback(
    async <T,>(c: Customer, fn: (target: Customer) => Promise<T>): Promise<T> => {
      try {
        return await fn(c);
      } catch (err) {
        const msg = String(err || "");
        if (!msg.includes("404") && !msg.includes("Customer not found")) {
          throw err;
        }
        const restored = await api.restoreCustomer(c);
        syncCustomerLocally(restored);
        return await fn(restored);
      }
    },
    [syncCustomerLocally]
  );

  const refreshAll = useCallback(
    async (justInserted?: Customer[]) => {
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
          search: activeView === "pipeline" ? searchQuery : "",
        }),
        api.listCalendarEvents(),
        api.getSettings(),
      ]);

      const isEphemeral = dash.storage_mode === "ephemeral";
      ephemeralRef.current = isEphemeral;

      if (isEphemeral) {
        const allServerList =
          statusParam === "all" && (!searchQuery || activeView !== "pipeline")
            ? list
            : await api.listCustomers({ status: "all" }).catch(() => list);
        if (justInserted && justInserted.length > 0) {
          mergeCustomersIntoStore(justInserted, { preferIncoming: true });
        }
        const mergedAll = mergeCustomersIntoStore(allServerList.length > 0 ? allServerList : list, {
          preferIncoming: false,
        });
        const mergedEvents = mergeEventsIntoStore(events);
        const visible = filterCustomersForView(
          mergedAll,
          statusParam,
          activeView === "pipeline" ? searchQuery : ""
        );
        setCustomers(visible);
        setCalendarEvents(mergedEvents);
        setDashboard(buildMergedDashboard(dash, mergedAll, mergedEvents));
        setSettings(cfg);
        if (visible.length > 0 && focusIndex >= visible.length) {
          setFocusIndex(visible.length - 1);
        }
      } else {
        setDashboard(dash);
        setCustomers(list);
        setCalendarEvents(events);
        setSettings(cfg);
        if (list.length > 0 && focusIndex >= list.length) {
          setFocusIndex(list.length - 1);
        }
      }
    },
    [activeView, pipelineStatusFilter, searchQuery, focusIndex]
  );

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleOpenDm = async (c: Customer, draftText: string) => {
    try {
      let target = c;
      if (draftText !== c.drafted_dm) {
        target = await runWithRestore(c, (t) => api.updateCustomer(t.id, { drafted_dm: draftText }));
        syncCustomerLocally(target);
      }
      if (navigator.clipboard && draftText) {
        await navigator.clipboard.writeText(draftText).catch(() => {});
      }
      const res = await runWithRestore(target, (t) => api.recordDmOpened(t.id, true));
      syncCustomerLocally(res.customer);
      if (res.dm_url) {
        window.open(res.dm_url, "_blank", "noopener,noreferrer");
      }
      showToast(`Message copied & opened @${c.username}! Moved to Saved People → Waiting Reply.`);
      await refreshAll();
    } catch (err) {
      showToast(`Could not open chat: ${String(err)}`);
    }
  };

  const handleUpdateStatus = async (c: Customer, status: CustomerStatus) => {
    const updated = await runWithRestore(c, (t) => api.updateCustomer(t.id, { status }));
    syncCustomerLocally(updated);
    const label =
      status === "success"
        ? "Yay! Marked as Bought!"
        : status === "pending"
        ? "Moved to Waiting Reply."
        : "Skipped—we won't show them again.";
    showToast(label);
    await refreshAll();
  };

  const handleDeleteCard = async (c: Customer) => {
    try {
      await api.deleteCustomer(c.id);
    } catch (err) {
      const msg = String(err || "");
      if (!ephemeralRef.current || (!msg.includes("404") && !msg.includes("Customer not found"))) {
        throw err;
      }
    }
    if (ephemeralRef.current) {
      removeCustomerFromStore(c);
    }
    const key = customerIdentityKey(c);
    if (drawerCustomer && customerIdentityKey(drawerCustomer) === key) setDrawerCustomer(null);
    if (selectedCustomer && customerIdentityKey(selectedCustomer) === key) setSelectedCustomer(null);
    showToast(`Removed @${c.username}.`);
    await refreshAll();
  };

  const handleRegenerateDm = async (c: Customer, tone: DmTone) => {
    const updated = await runWithRestore(c, (t) => api.regenerateDm(t.id, tone));
    syncCustomerLocally(updated);
  };

  const toggleApp = async (appId: string) => {
    if (!settings) return;
    const currApps = settings.enabled_platforms || [];
    const next = currApps.includes(appId)
      ? currApps.filter((a) => a !== appId)
      : [...currApps, appId];
    if (next.length === 0) {
      showToast("Keep at least 1 app selected!");
      return;
    }
    const saved = await api.saveSettings({ ...settings, enabled_platforms: next });
    setSettings(saved);
  };

  const handleRunLiveScrape = async (overrideSubs?: string[]) => {
    setScouting(true);
    setActiveView("inbox");
    try {
      const activePresets = TOPIC_PRESETS.filter((p) => selectedTopics.includes(p.label));
      const mergedKeywords = Array.from(
        new Set([
          ...(settings?.target_keywords || []),
          ...activePresets.flatMap((p) => p.keywords),
          ...(customTopic.trim() ? [customTopic.trim()] : []),
        ])
      );
      const mergedSubs = overrideSubs
        ? overrideSubs
        : Array.from(
            new Set([
              ...(settings?.reddit_subreddits || []),
              ...activePresets.flatMap((p) => p.subs),
              ...(customTopic.trim() && /^[A-Za-z0-9_]+$/.test(customTopic.trim())
                ? [customTopic.trim()]
                : []),
            ])
          );

      const enabled = settings?.enabled_platforms?.length
        ? settings.enabled_platforms
        : ["reddit", "instagram", "x", "threads", "facebook"];
      const res = await api.runScrape({
        platforms: enabled,
        keywords: mergedKeywords,
        reddit_subreddits: mergedSubs,
        reddit_search_all: settings?.reddit_search_all ?? true,
        limit_per_platform: 10,
        min_intent_score: 25,
        known_external_keys: ephemeralRef.current ? loadKnownExternalKeys() : undefined,
      });
      const newlyInserted = res.inserted_customers || [];
      if (newlyInserted.length > 0) {
        const seen = new Set(newlyInserted.map(customerIdentityKey));
        setCustomers((prev) => [
          ...newlyInserted,
          ...prev.filter((x) => !seen.has(customerIdentityKey(x))),
        ]);
      }
      setFocusIndex(0);
      await refreshAll(newlyInserted);
      if (res.run.inserted_new > 0) {
        showToast(`Found ${res.run.inserted_new} new people ready for you!`);
      } else {
        showToast("Checked all selected apps—try turning on more apps or typing a new topic!");
      }
    } catch (err) {
      showToast(
        `Search hit a temporary hiccup (${err instanceof Error ? err.message : "network issue"}). Please try again!`
      );
    } finally {
      setScouting(false);
    }
  };

  const handleLoadSamples = async () => {
    setScouting(true);
    setActiveView("inbox");
    try {
      const res = await api.loadSampleLeads();
      const newlyInserted = res.inserted_customers || [];
      if (newlyInserted.length > 0) {
        const seen = new Set(newlyInserted.map(customerIdentityKey));
        setCustomers((prev) => [
          ...newlyInserted,
          ...prev.filter((x) => !seen.has(customerIdentityKey(x))),
        ]);
      }
      setFocusIndex(0);
      await refreshAll(newlyInserted);
      showToast(`Added ${res.run.inserted_new} example cards so you can try it out!`);
    } finally {
      setScouting(false);
    }
  };

  const handleResetInbox = async (mode: "clear_inbox" | "full_reset") => {
    const prevCount = counts.new || 0;
    const res = await api.resetInbox(mode);
    if (ephemeralRef.current) {
      clearInboxFromStore(mode === "full_reset");
    }
    const clearedTotal = Math.max(res.deleted_inbox_count, ephemeralRef.current ? prevCount : 0);
    setSelectedCustomer(null);
    setFocusIndex(0);
    await refreshAll();
    showToast(
      mode === "full_reset"
        ? `Started fresh! Cleared ${clearedTotal} cards.`
        : `Cleared ${clearedTotal} cards from today's list.`
    );
  };

  const handleAssistantAction = async (act: AssistantAction) => {
    if (act.type === "run_scrape") {
      setAssistantOpen(false);
      await handleRunLiveScrape();
    } else if (act.type === "add_subreddit" && act.payload.subreddit && settings) {
      const sub = String(act.payload.subreddit).replace(/^\/?r\//i, "");
      const nextSubs = Array.from(new Set([...(settings.reddit_subreddits || []), sub]));
      const saved = await api.saveSettings({ ...settings, reddit_subreddits: nextSubs });
      setSettings(saved);
      setAssistantOpen(false);
      await handleRunLiveScrape(nextSubs);
    } else if (act.type === "navigate" && act.payload.view) {
      const view = String(act.payload.view);
      setActiveView(view === "scout" ? "settings" : (view as NavView));
      setAssistantOpen(false);
    } else if (act.type === "apply_dm" && act.payload.customer_id) {
      const id = Number(act.payload.customer_id);
      const patch = {
        drafted_dm: String(act.payload.drafted_dm || ""),
        dm_tone: (act.payload.tone as DmTone) || "friendly",
      };
      const existingTarget = customers.find((x) => x.id === id);
      const updated = existingTarget
        ? await runWithRestore(existingTarget, (t) => api.updateCustomer(t.id, patch))
        : await api.updateCustomer(id, patch);
      syncCustomerLocally(updated);
      await refreshAll();
      showToast("Updated message!");
    } else if (act.type === "select_customer" && act.payload.customer_id) {
      const id = Number(act.payload.customer_id);
      const idx = customers.findIndex((x) => x.id === id);
      if (idx >= 0) {
        setFocusIndex(idx);
        setSelectedCustomer(customers[idx]);
        setAssistantOpen(false);
      } else {
        setActiveView("pipeline");
        setPipelineStatusFilter("all");
        setAssistantOpen(false);
      }
    }
  };

  const toggleTopic = (label: string) => {
    setSelectedTopics((prev) =>
      prev.includes(label) ? prev.filter((x) => x !== label) : [...prev, label]
    );
  };

  const visiblePipelineCustomers =
    activeView === "pipeline" && pipelineStatusFilter === "all"
      ? customers.filter((c) => c.status !== "new")
      : customers;

  const counts = dashboard?.counts_by_status || {};
  const curr = settings?.currency_symbol || "₹";
  const enabledApps = settings?.enabled_platforms || ["reddit", "instagram", "x", "threads", "facebook"];
  const activeFocusCustomer =
    activeView === "inbox" && customers.length > 0
      ? customers[Math.max(0, Math.min(focusIndex, customers.length - 1))]
      : selectedCustomer;

  return (
    <div className="concierge-shell">
      <TopNav
        activeView={activeView}
        onSelectView={setActiveView}
        dashboard={dashboard}
        brandName={settings?.brand_name || "Fitness Marketing"}
        onOpenAssistant={() => setAssistantOpen(true)}
        onOpenTutorial={() => setTutorialOpen(true)}
      />

      <main className="page-container">
        {activeView === "inbox" && (
          <>
            <div className="desk-header">
              <div>
                <h1>Today&apos;s Customers</h1>
                <p>
                  Tap the apps to search below, press <strong>Find 10 New People</strong>, and send a message!
                </p>
              </div>
              <div className="desk-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => handleRunLiveScrape()}
                  disabled={scouting}
                >
                  <Play size={14} />
                  {scouting ? "Searching Apps..." : "Find 10 New People"}
                </button>
                <button type="button" className="btn" onClick={() => setQuickAddOpen(true)}>
                  <PlusCircle size={14} />
                  + Add Someone
                </button>
                {customers.length > 0 && (
                  <button type="button" className="btn" onClick={() => setResetModalOpen(true)}>
                    <RotateCcw size={14} />
                    Clear List
                  </button>
                )}
              </div>
            </div>

            <div className="summary-strip">
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <span style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-secondary)" }}>
                  Apps to search:
                </span>
                {APPS_LIST.map((appItem) => {
                  const active = enabledApps.includes(appItem.id);
                  return (
                    <button
                      key={appItem.id}
                      type="button"
                      className={`pill-btn ${active ? "active" : ""}`}
                      style={{
                        padding: "5px 11px",
                        fontSize: 12.5,
                        display: "inline-flex",
                        alignItems: "center",
                        gap: 5,
                      }}
                      onClick={() => toggleApp(appItem.id)}
                    >
                      {active && <Check size={12} />}
                      {appItem.label}
                    </button>
                  );
                })}
              </div>

              {customers.length > 0 && (
                <div style={{ display: "flex", gap: 6 }}>
                  <button
                    type="button"
                    className={`btn btn-sm ${inboxMode === "focus" ? "btn-soft" : ""}`}
                    onClick={() => setInboxMode("focus")}
                  >
                    <Square size={13} /> One by One
                  </button>
                  <button
                    type="button"
                    className={`btn btn-sm ${inboxMode === "grid" ? "btn-soft" : ""}`}
                    onClick={() => setInboxMode("grid")}
                  >
                    <LayoutGrid size={13} /> See All ({customers.length})
                  </button>
                </div>
              )}
            </div>

            {scouting ? (
              <SearchProgressCard platforms={enabledApps} />
            ) : customers.length === 0 ? (
              <div className="welcome-card">
                <h2>Who should we find today?</h2>
                <p>
                  Pick the fitness topics you want below, then click <strong>Find 10 People Looking to Buy</strong>. We&apos;ll search Reddit, Instagram, X, Threads &amp; Facebook and write a friendly message for each one!
                </p>

                <div className="topic-grid">
                  {TOPIC_PRESETS.map((tp) => {
                    const active = selectedTopics.includes(tp.label);
                    return (
                      <button
                        key={tp.label}
                        type="button"
                        className={`pill-btn ${active ? "active" : ""}`}
                        onClick={() => toggleTopic(tp.label)}
                      >
                        {tp.label}
                      </button>
                    );
                  })}
                </div>

                <input
                  style={{
                    width: "100%",
                    maxWidth: 420,
                    padding: "10px 15px",
                    borderRadius: 999,
                    border: "1px solid var(--border-strong)",
                    textAlign: "center",
                    fontSize: 13.5,
                  }}
                  placeholder="Or type any topic or city (e.g. postpartum, bangalore, kettlebell)"
                  value={customTopic}
                  onChange={(e) => setCustomTopic(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !scouting) {
                      e.preventDefault();
                      handleRunLiveScrape();
                    }
                  }}
                />

                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", justifyContent: "center", marginTop: 6 }}>
                  <button
                    type="button"
                    className="btn btn-primary btn-lg"
                    onClick={() => handleRunLiveScrape()}
                    disabled={scouting}
                  >
                    <Play size={16} />
                    {scouting ? "Searching Social Apps..." : "Find 10 People Looking to Buy"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-lg"
                    onClick={() => setTutorialOpen(true)}
                  >
                    <HelpCircle size={16} />
                    30-Second Tutorial
                  </button>
                </div>

                <div style={{ display: "flex", gap: 14, marginTop: 6, fontSize: 13 }}>
                  <button
                    type="button"
                    style={{
                      border: "none",
                      background: "transparent",
                      color: "var(--ink-secondary)",
                      cursor: "pointer",
                      textDecoration: "underline",
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 5,
                    }}
                    onClick={handleLoadSamples}
                    disabled={scouting}
                  >
                    <Sparkles size={13} /> Try 5 example cards first
                  </button>
                  <button
                    type="button"
                    style={{
                      border: "none",
                      background: "transparent",
                      color: "var(--ink-secondary)",
                      cursor: "pointer",
                      textDecoration: "underline",
                    }}
                    onClick={() => setQuickAddOpen(true)}
                  >
                    + Add someone manually
                  </button>
                </div>
              </div>
            ) : inboxMode === "focus" ? (
              <FocusCard
                customers={customers}
                index={focusIndex}
                currencySymbol={curr}
                onChangeIndex={setFocusIndex}
                onOpenDm={handleOpenDm}
                onUpdateStatus={handleUpdateStatus}
                onOpenSchedule={setScheduleCustomer}
                onOpenDetail={setDrawerCustomer}
                onSaveDraft={async (cust, text) => {
                  const updated = await runWithRestore(cust, (t) =>
                    api.updateCustomer(t.id, { drafted_dm: text })
                  );
                  syncCustomerLocally(updated);
                  showToast("Message saved.");
                }}
                onSaveNote={async (cust, noteText) => {
                  const updated = await runWithRestore(cust, (t) =>
                    api.updateCustomer(t.id, { notes: noteText })
                  );
                  syncCustomerLocally(updated);
                }}
                onRegenerateDm={handleRegenerateDm}
              />
            ) : (
              <div className="cards-grid">
                {customers.map((c) => (
                  <LeadCard
                    key={customerIdentityKey(c)}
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
                      const updated = await runWithRestore(cust, (t) =>
                        api.updateCustomer(t.id, { drafted_dm: text })
                      );
                      syncCustomerLocally(updated);
                      showToast("Message saved.");
                    }}
                    onSaveNote={async (cust, noteText) => {
                      const updated = await runWithRestore(cust, (t) =>
                        api.updateCustomer(t.id, { notes: noteText })
                      );
                      syncCustomerLocally(updated);
                    }}
                    onRegenerateDm={handleRegenerateDm}
                  />
                ))}
              </div>
            )}
          </>
        )}

        {activeView === "pipeline" && (
          <>
            <div className="desk-header">
              <div>
                <h1>Saved People</h1>
                <p>
                  {counts.success || 0} sales won ({curr}
                  {(dashboard?.closed_revenue || 0).toFixed(0)}) · {counts.call_scheduled || 0} calls booked · {counts.pending || 0} waiting reply
                </p>
              </div>
              <div className="desk-actions">
                <button type="button" className="btn" onClick={() => setQuickAddOpen(true)}>
                  <PlusCircle size={14} /> + Add Someone
                </button>
              </div>
            </div>

            <div className="filter-bar">
              <div className="filter-pills">
                {[
                  { id: "all", label: "Everyone" },
                  { id: "pending", label: `Waiting Reply (${counts.pending || 0})` },
                  { id: "call_scheduled", label: `Calls Booked (${counts.call_scheduled || 0})` },
                  { id: "success", label: `Bought! (${counts.success || 0})` },
                  { id: "rejected", label: `Skipped (${counts.rejected || 0})` },
                ].map((f) => (
                  <button
                    key={f.id}
                    className={`pill-btn ${pipelineStatusFilter === f.id ? "active" : ""}`}
                    onClick={() => setPipelineStatusFilter(f.id)}
                  >
                    {f.label}
                  </button>
                ))}
              </div>

              <div className="search-input-wrap">
                <Search size={14} color="var(--ink-muted)" />
                <input
                  placeholder="Search by name or post..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>

            {visiblePipelineCustomers.length === 0 ? (
              <div className="welcome-card">
                <h2>No saved customers in this tab yet</h2>
                <p>
                  Go to <strong>Today&apos;s Customers</strong>, send a message or book a call, and people will automatically organize themselves right here.
                </p>
                <button className="btn btn-primary" onClick={() => setActiveView("inbox")}>
                  Go to Today&apos;s Customers
                </button>
              </div>
            ) : (
              <div className="cards-grid">
                {visiblePipelineCustomers.map((c) => (
                  <LeadCard
                    key={customerIdentityKey(c)}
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
                      const updated = await runWithRestore(cust, (t) =>
                        api.updateCustomer(t.id, { drafted_dm: text })
                      );
                      syncCustomerLocally(updated);
                      showToast("Message saved.");
                    }}
                    onSaveNote={async (cust, noteText) => {
                      const updated = await runWithRestore(cust, (t) =>
                        api.updateCustomer(t.id, { notes: noteText })
                      );
                      syncCustomerLocally(updated);
                    }}
                    onRegenerateDm={handleRegenerateDm}
                  />
                ))}
              </div>
            )}
          </>
        )}

        {activeView === "calendar" && (
          <>
            <div className="desk-header">
              <div>
                <h1>My Calendar</h1>
                <p>Your upcoming customer calls—1 tap to add them to Google Calendar or your phone.</p>
              </div>
            </div>
            <CalendarView
              events={calendarEvents}
              onMarkSynced={async (id) => {
                try {
                  const ev = await api.markCalendarSynced(id);
                  if (ephemeralRef.current) mergeEventsIntoStore([ev]);
                } catch {
                  // Ignore cold container calendar sync miss cleanly
                }
                await refreshAll();
                showToast("Saved to your calendar!");
              }}
              onSelectCustomerById={(cid) => {
                const match = customers.find((x) => x.id === cid);
                if (match) setDrawerCustomer(match);
              }}
            />
          </>
        )}

        {activeView === "settings" && (
          <>
            <div className="desk-header">
              <div>
                <h1>My Shop &amp; Setup</h1>
                <p>Manage your fitness products, search topics, and spreadsheet backups.</p>
              </div>
            </div>
            <SettingsHub
              settings={settings}
              dashboard={dashboard}
              onSettingsUpdated={(s) => setSettings(s)}
              onNotify={showToast}
            />
          </>
        )}
      </main>

      {assistantOpen && (
        <AssistantPanel
          selectedCustomer={activeFocusCustomer}
          defaultTone={settings?.default_dm_tone || "friendly"}
          onClose={() => setAssistantOpen(false)}
          onExecuteAction={handleAssistantAction}
        />
      )}

      <LeadDrawer
        customer={drawerCustomer}
        onClose={() => setDrawerCustomer(null)}
        onSave={async (cust, patch) => {
          const updated = await runWithRestore(cust, (t) => api.updateCustomer(t.id, patch));
          syncCustomerLocally(updated);
          showToast(`Saved ${updated.display_name || updated.username}!`);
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
            const ev = await runWithRestore(scheduleCustomer, (t) =>
              api.scheduleCall(t.id, payload)
            );
            if (ephemeralRef.current) {
              mergeEventsIntoStore([ev]);
              syncCustomerLocally({
                ...scheduleCustomer,
                status: "call_scheduled",
                call_scheduled_at: ev.start_at,
                call_title: ev.title,
                call_meeting_link: ev.meeting_link,
                calendar_added: ev.calendar_synced,
              });
            }
            await refreshAll();
            showToast(`Call booked with ${scheduleCustomer.display_name || scheduleCustomer.username}!`);
            return ev;
          }}
          onMarkSynced={async (eventId) => {
            try {
              const ev = await api.markCalendarSynced(eventId);
              if (ephemeralRef.current) mergeEventsIntoStore([ev]);
            } catch {
              // Ignore cold-container calendar miss cleanly
            }
            await refreshAll();
          }}
        />
      )}

      {quickAddOpen && (
        <QuickAddModal
          onClose={() => setQuickAddOpen(false)}
          onAdded={async (msg, inserted) => {
            showToast(msg);
            if (inserted && inserted.length > 0) {
              const seen = new Set(inserted.map(customerIdentityKey));
              setCustomers((prev) => [
                ...inserted,
                ...prev.filter((x) => !seen.has(customerIdentityKey(x))),
              ]);
            }
            await refreshAll(inserted);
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

      {tutorialOpen && (
        <TutorialModal
          onClose={closeTutorial}
          onStartRealSearch={() => {
            setActiveView("inbox");
            handleRunLiveScrape();
          }}
        />
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

export default App;
