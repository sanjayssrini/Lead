import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  Clock,
  HelpCircle,
  LayoutGrid,
  MapPin,
  PackagePlus,
  Play,
  PlusCircle,
  RotateCcw,
  Search,
  Sparkles,
  Square,
} from "lucide-react";
import { api } from "./api";
import { AssistantPanel } from "./components/AssistantPanel";
import { AuthGate } from "./components/AuthGate";
import { CalendarView } from "./components/CalendarView";
import { FocusCard } from "./components/FocusCard";
import { LeadCard } from "./components/LeadCard";
import { LeadDrawer } from "./components/LeadDrawer";
import { OnboardingWizard } from "./components/OnboardingWizard";
import { ProductsView } from "./components/ProductsView";
import { QuickAddModal } from "./components/QuickAddModal";
import { QuickProductModal } from "./components/QuickProductModal";
import { ResetInboxModal } from "./components/ResetInboxModal";
import { ScheduleModal } from "./components/ScheduleModal";
import { SearchProgressCard } from "./components/SearchProgressCard";
import { SettingsHub } from "./components/SettingsHub";
import { SmartBrainView } from "./components/SmartBrainView";
import { SpotlightTour } from "./components/SpotlightTour";
import { TopNav, type NavView } from "./components/TopNav";
import { TutorialModal } from "./components/TutorialModal";
import { signOutUser, subscribeToAuth, type FirebaseClientUser } from "./firebase";
import type {
  AssistantAction,
  CalendarEvent,
  Customer,
  CustomerStatus,
  DashboardSummary,
  DmTone,
  Product,
  SettingsConfig,
  SmartBrainData,
} from "./types";

const APPS_LIST = [
  { id: "reddit", label: "Reddit" },
  { id: "instagram", label: "Instagram" },
  { id: "x", label: "X (Twitter)" },
  { id: "threads", label: "Threads" },
  { id: "facebook", label: "Facebook" },
  { id: "quora", label: "Quora" },
];

const SOUTH_STATES = [
  { id: "Tamil Nadu", short: "Tamil Nadu" },
  { id: "Karnataka", short: "Karnataka" },
  { id: "Kerala", short: "Kerala" },
  { id: "Andhra Pradesh", short: "Andhra Pradesh" },
];

const DISCOVERY_TOPIC_PRESETS = [
  {
    label: "Weight & Fat Loss",
    keywords: ["weight loss", "belly fat", "meal replacement", "inch loss"],
    subs: ["Chennai", "bangalore", "Kochi", "Fitness_India"],
  },
  {
    label: "Energy & Focus",
    keywords: ["fatigue", "3pm crash", "quit chai", "quit coffee", "energy"],
    subs: ["Chennai", "bengaluru", "Kochi", "andhra_pradesh"],
  },
  {
    label: "Gut & Digestion",
    keywords: ["bloating", "acidity", "aloe", "constipation", "gut health"],
    subs: ["Fitness_India", "TwoXIndia", "Chennai", "bangalore"],
  },
  {
    label: "Skin & Hair Care",
    keywords: ["collagen", "skin glow", "bridal", "hair fall", "hairloss"],
    subs: ["IndianSkincareAddicts", "TwoXIndia", "Kochi", "Chennai"],
  },
  {
    label: "Joints & Mobility",
    keywords: ["joint pain", "knee pain", "calcium", "vitamin d", "cholesterol"],
    subs: ["Chennai", "bangalore", "Kochi", "andhra_pradesh"],
  },
  {
    label: "PCOS & Fitness",
    keywords: ["pcod", "pcos", "postpartum", "protein powder", "protein"],
    subs: ["TwoXIndia", "Fitness_India", "bangalore", "Kochi"],
  },
  {
    label: "Sports & Hydration",
    keywords: ["electrolytes", "hydrat", "running", "marathon", "muscle recovery"],
    subs: ["Fitness_India", "indianfitness", "bengaluru", "Chennai"],
  },
];

function identityKey(c: Customer): string {
  return `${c.platform}:${c.username_norm || c.username.toLowerCase()}`;
}

export function App() {
  const [firebaseUser, setFirebaseUser] = useState<FirebaseClientUser | null>(null);
  const [authReady, setAuthReady] = useState(false);

  const [activeView, setActiveView] = useState<NavView>("inbox");
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [smartBrain, setSmartBrain] = useState<SmartBrainData | null>(null);
  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([]);
  const [settings, setSettings] = useState<SettingsConfig | null>(null);

  const [inboxMode, setInboxMode] = useState<"focus" | "grid">("focus");
  const [focusIndex, setFocusIndex] = useState(0);
  const [selectedTopics, setSelectedTopics] = useState<string[]>([
    "Weight & Fat Loss",
    "Energy & Focus",
    "Gut & Digestion",
    "Skin & Hair Care",
    "PCOS & Fitness",
  ]);
  const [customTopic, setCustomTopic] = useState("");
  const [initialLoaded, setInitialLoaded] = useState(false);
  const [onboardingDismissed, setOnboardingDismissed] = useState(false);
  const [spotlightTourOpen, setSpotlightTourOpen] = useState(false);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  const [pipelineStatusFilter, setPipelineStatusFilter] = useState<string>("all");
  const [pipelineStateFilter, setPipelineStateFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");

  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [drawerCustomer, setDrawerCustomer] = useState<Customer | null>(null);
  const [scheduleCustomer, setScheduleCustomer] = useState<Customer | null>(null);
  const [quickAddOpen, setQuickAddOpen] = useState(false);
  const [quickProductOpen, setQuickProductOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);
  const [resetModalOpen, setResetModalOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [tutorialOpen, setTutorialOpen] = useState(() => !localStorage.getItem("stridedesk_tutorial_v1"));

  const [scouting, setScouting] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const pendingSettingsRef = useRef<SettingsConfig | null>(null);
  const settingsTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setAuthReady(true), 4000);
    const unsub = subscribeToAuth((user) => {
      clearTimeout(timer);
      setFirebaseUser(user);
      setAuthReady(true);
      if (!user) {
        setDashboard(null);
        setCustomers([]);
        setProducts([]);
        setSmartBrain(null);
        setCalendarEvents([]);
        setSettings(null);
        setInitialLoaded(false);
        setOnboardingDismissed(false);
        setSpotlightTourOpen(false);
      }
    });
    return () => {
      clearTimeout(timer);
      unsub();
    };
  }, []);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((curr) => (curr === msg ? null : curr)), 4500);
  }, []);

  const closeTutorial = () => {
    localStorage.setItem("stridedesk_tutorial_v1", "1");
    setTutorialOpen(false);
  };

  const syncCustomerLocally = useCallback((updated: Customer) => {
    setCustomers((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    setDrawerCustomer((curr) => (curr?.id === updated.id ? updated : curr));
    setSelectedCustomer((curr) => (curr?.id === updated.id ? updated : curr));
  }, []);

  const refreshAll = useCallback(async () => {
    if (!firebaseUser) return;
    const statusParam =
      activeView === "inbox"
        ? "new"
        : activeView === "pipeline"
          ? pipelineStatusFilter
          : "all";

    const [dash, list, events, cfg, prods, brain] = await Promise.all([
      api.getDashboard(),
      api.listCustomers({
        status: statusParam,
        search: activeView === "pipeline" ? searchQuery : "",
      }),
      api.listCalendarEvents(),
      api.getSettings(),
      api.listProducts(),
      api.getSmartBrain(),
    ]);
    setDashboard(dash);
    setCustomers(list);
    setCalendarEvents(events);
    setSettings(cfg);
    setProducts(prods);
    setSmartBrain(brain);
    if (prods.length >= 3) {
      localStorage.setItem(`stridedesk_onboarded_${firebaseUser.uid}`, "1");
    }
    setInitialLoaded(true);
    if (list.length > 0 && focusIndex >= list.length) {
      setFocusIndex(list.length - 1);
    }
  }, [firebaseUser, activeView, pipelineStatusFilter, searchQuery, focusIndex]);

  useEffect(() => {
    if (authReady && firebaseUser) {
      refreshAll();
    }
  }, [authReady, firebaseUser, refreshAll]);

  const handleOpenDm = async (c: Customer, draftText: string) => {
    try {
      if (draftText !== c.drafted_dm) {
        await api.updateCustomer(c.id, { drafted_dm: draftText });
      }
      if (navigator.clipboard && draftText) {
        await navigator.clipboard.writeText(draftText).catch(() => { });
      }
      const res = await api.recordDmOpened(c.id, true);
      if (res.dm_url) {
        window.open(res.dm_url, "_blank", "noopener,noreferrer");
      }
      showToast(`Copied DM & opened @${c.username}! 48h follow-up reminder started.`);
      await refreshAll();
    } catch (err) {
      showToast(`Could not open chat: ${String(err)}`);
    }
  };

  const handleUpdateStatus = async (c: Customer, status: CustomerStatus) => {
    const updated = await api.updateCustomer(c.id, { status });
    syncCustomerLocally(updated);
    const label =
      status === "success"
        ? "Yay! Marked as Bought + Day-21 shake refill scheduled!"
        : status === "pending"
          ? "Moved to Waiting Reply."
          : "Skipped—we won't show them again.";
    showToast(label);
    await refreshAll();
  };

  const handleDeleteCard = async (c: Customer) => {
    await api.deleteCustomer(c.id);
    if (drawerCustomer?.id === c.id) setDrawerCustomer(null);
    if (selectedCustomer?.id === c.id) setSelectedCustomer(null);
    showToast(`Removed @${c.username}.`);
    await refreshAll();
  };

  const handleRegenerateDm = async (c: Customer, tone: DmTone) => {
    const updated = await api.regenerateDm(c.id, tone);
    syncCustomerLocally(updated);
  };

  const applyOptimisticSettings = useCallback(
    (patch: Partial<SettingsConfig>) => {
      setSettings((prev) => {
        const base = pendingSettingsRef.current || prev;
        if (!base) return prev;
        const next: SettingsConfig = { ...base, ...patch };
        pendingSettingsRef.current = next;
        if (settingsTimerRef.current) clearTimeout(settingsTimerRef.current);
        settingsTimerRef.current = setTimeout(() => {
          const toSave = pendingSettingsRef.current;
          pendingSettingsRef.current = null;
          if (!toSave) return;
          api.saveSettings(toSave).catch((err) => {
            showToast(`Could not save filter: ${err instanceof Error ? err.message : "network error"}`);
          });
        }, 350);
        return next;
      });
    },
    [showToast]
  );

  const toggleApp = (appId: string) => {
    const base = pendingSettingsRef.current || settings;
    if (!base) return;
    const currApps = base.enabled_platforms || [];
    const next = currApps.includes(appId)
      ? currApps.filter((a) => a !== appId)
      : [...currApps, appId];
    if (next.length === 0) {
      showToast("Keep at least 1 app selected!");
      return;
    }
    applyOptimisticSettings({ enabled_platforms: next });
  };

  const toggleTargetState = (stateName: string) => {
    const base = pendingSettingsRef.current || settings;
    if (!base) return;
    const curr = base.target_states?.length
      ? base.target_states
      : SOUTH_STATES.map((s) => s.id);
    const next = curr.includes(stateName)
      ? curr.filter((s) => s !== stateName)
      : [...curr, stateName];
    if (next.length === 0) {
      showToast("Keep at least 1 South India state selected!");
      return;
    }
    applyOptimisticSettings({ target_states: next });
  };

  const handleChangeFreshness = (days: number) => {
    if (!settings && !pendingSettingsRef.current) return;
    applyOptimisticSettings({ max_post_age_days: days });
  };

  const handleRunLiveScrape = async (opts?: { overrideSubs?: string[]; overrideKeywords?: string[] }) => {
    setScouting(true);
    setActiveView("inbox");
    try {
      const activePresets = DISCOVERY_TOPIC_PRESETS.filter((p) => selectedTopics.includes(p.label));
      const activeProductKws = products
        .filter((p) => p.active)
        .flatMap((p) => (p.keywords && p.keywords.length > 0 ? p.keywords.slice(0, 3) : [p.name]));
      const userKws = opts?.overrideKeywords
        ? opts.overrideKeywords
        : Array.from(
          new Set([
            ...(customTopic.trim() ? [customTopic.trim()] : []),
            ...activeProductKws,
            ...activePresets.flatMap((p) => p.keywords),
            ...(activePresets.length === 0 && !customTopic.trim() ? settings?.target_keywords || [] : []),
          ])
        );

      const mergedSubs = opts?.overrideSubs
        ? opts.overrideSubs
        : Array.from(
          new Set([
            ...activePresets.flatMap((p) => p.subs),
            ...(settings?.reddit_subreddits || []),
          ])
        );

      const enabled = settings?.enabled_platforms?.length
        ? settings.enabled_platforms
        : ["reddit", "instagram", "x", "threads", "facebook", "quora"];
      const activeStates = settings?.target_states?.length
        ? settings.target_states
        : SOUTH_STATES.map((s) => s.id);

      const res = await api.runScrape({
        platforms: enabled,
        keywords: userKws,
        reddit_subreddits: mergedSubs,
        reddit_search_all: settings?.reddit_search_all ?? true,
        limit_per_platform: 10,
        min_intent_score: 25,
        target_states: activeStates,
        south_india_only: settings?.south_india_only ?? true,
        max_age_days: settings?.max_post_age_days ?? 14,
      });

      const newlyInserted = res.inserted_customers || [];
      if (newlyInserted.length > 0) {
        const seen = new Set(newlyInserted.map(identityKey));
        setCustomers((prev) => [
          ...newlyInserted,
          ...prev.filter((x) => !seen.has(identityKey(x))),
        ]);
      }
      setFocusIndex(0);
      await refreshAll();
      if (res.run.inserted_new > 0) {
        showToast(`Found ${res.run.inserted_new} fresh South India buyers!`);
      } else {
        showToast("Checked Tamil Nadu, Karnataka, Kerala & Andhra Pradesh—try widening Freshness days or adding more topics!");
      }
    } catch (err) {
      showToast(`Search hit a snag (${err instanceof Error ? err.message : "network issue"}). Try again!`);
    } finally {
      setScouting(false);
    }
  };

  const handleLoadSamples = async () => {
    setScouting(true);
    setActiveView("inbox");
    try {
      const res = await api.loadSampleLeads();
      setFocusIndex(0);
      await refreshAll();
      showToast(`Added ${res.run.inserted_new} South India demo leads!`);
    } finally {
      setScouting(false);
    }
  };

  const handleResetInbox = async (mode: "clear_inbox" | "full_reset") => {
    const res = await api.resetInbox(mode);
    setSelectedCustomer(null);
    setFocusIndex(0);
    await refreshAll();
    showToast(
      mode === "full_reset"
        ? `Started fresh! Cleared ${res.deleted_inbox_count} cards.`
        : `Cleared ${res.deleted_inbox_count} cards from today's list.`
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
      await handleRunLiveScrape({ overrideSubs: nextSubs });
    } else if (act.type === "navigate" && act.payload.view) {
      const view = String(act.payload.view);
      setActiveView(view === "scout" ? "settings" : (view as NavView));
      setAssistantOpen(false);
    } else if (act.type === "apply_dm" && act.payload.customer_id) {
      const id = Number(act.payload.customer_id);
      const updated = await api.updateCustomer(id, {
        drafted_dm: String(act.payload.drafted_dm || ""),
        dm_tone: (act.payload.tone as DmTone) || "friendly",
      });
      syncCustomerLocally(updated);
      await refreshAll();
      showToast("Updated message!");
    } else if (act.type === "select_customer" && act.payload.customer_id) {
      const id = Number(act.payload.customer_id);
      const idx = customers.findIndex((x) => x.id === id);
      if (idx >= 0) {
        setActiveView("inbox");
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

  if (!authReady) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--ink-secondary)", fontWeight: 600 }}>
        Loading StrideDesk...
      </div>
    );
  }

  if (!firebaseUser) {
    return <AuthGate />;
  }

  // Wait for MongoDB/DB load before deciding onboarding vs dashboard (prevents both flash & false re-onboarding)
  if (!initialLoaded) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--ink-secondary)", fontWeight: 600 }}>
        Loading your workspace...
      </div>
    );
  }

  if (!onboardingDismissed && products.length < 3) {
    return (
      <OnboardingWizard
        userUid={firebaseUser.uid}
        userName={firebaseUser.displayName || firebaseUser.email}
        products={products}
        currencySymbol={settings?.currency_symbol || "₹"}
        onProductsChanged={setProducts}
        onStartSpotlightTour={() => {
          setOnboardingDismissed(true);
          setActiveView("inbox");
          setSpotlightTourOpen(true);
        }}
      />
    );
  }

  const toggleTopic = (label: string) => {
    setSelectedTopics((prev) =>
      prev.includes(label) ? prev.filter((x) => x !== label) : [...prev, label]
    );
  };

  const visiblePipelineCustomers =
    activeView === "pipeline"
      ? customers.filter((c) => {
        const statusOk = pipelineStatusFilter === "all" ? c.status !== "new" : true;
        const stateOk = pipelineStateFilter === "all" ? true : c.region_state === pipelineStateFilter;
        return statusOk && stateOk;
      })
      : customers;

  const counts = dashboard?.counts_by_status || {};
  const curr = settings?.currency_symbol || "₹";
  const enabledApps = settings?.enabled_platforms || ["reddit", "instagram", "x", "threads", "facebook", "quora"];
  const activeStates = settings?.target_states?.length
    ? settings.target_states
    : SOUTH_STATES.map((s) => s.id);
  const maxAgeDays = settings?.max_post_age_days ?? 14;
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
        productsCount={products.length}
        brandName={settings?.brand_name || "Herbalife South India"}
        userEmail={firebaseUser.email || firebaseUser.displayName || ""}
        onQuickAddProduct={() => {
          setEditingProduct(null);
          setQuickProductOpen(true);
        }}
        onOpenAssistant={() => setAssistantOpen(true)}
        onOpenTutorial={() => {
          setActiveView("inbox");
          setSpotlightTourOpen(true);
        }}
        onSignOut={() => signOutUser()}
      />

      <main className="page-container">
        {activeView === "brain" && (
          <SmartBrainView
            brain={smartBrain}
            scouting={scouting}
            onFindLeadsNow={() => handleRunLiveScrape()}
            onOpenLead={(c) => setDrawerCustomer(c)}
            onSendDm={handleOpenDm}
            onSendFollowup={async (c) => {
              await api.recordFollowup(c.id);
              if (c.dm_url) window.open(c.dm_url, "_blank", "noopener,noreferrer");
              showToast(`Logged follow-up nudge for @${c.username}!`);
              await refreshAll();
            }}
            onFilterState={(stateName) => {
              setPipelineStateFilter(stateName);
              setPipelineStatusFilter("all");
              setActiveView("pipeline");
            }}
          />
        )}

        {activeView === "inbox" && (
          <>
            <div className="desk-header">
              <div>
                <h1>Today&apos;s Customers</h1>
                <p>
                  Focused strictly on <strong>{activeStates.join(", ")}</strong> · fresh within{" "}
                  <strong>{maxAgeDays === 1 ? "24 hours" : `${maxAgeDays} days`}</strong>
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
                  {scouting ? "Searching..." : "Find 10 New People"}
                </button>
                <button
                  type="button"
                  className="btn btn-soft hide-xs"
                  onClick={() => {
                    setEditingProduct(null);
                    setQuickProductOpen(true);
                  }}
                >
                  <PackagePlus size={14} />
                  + Add Product
                </button>
                <button type="button" className="btn" onClick={() => setQuickAddOpen(true)}>
                  <PlusCircle size={14} />
                  + Add Person
                </button>
                {customers.length > 0 && (
                  <button type="button" className="btn" onClick={() => setResetModalOpen(true)}>
                    <RotateCcw size={14} />
                    Clear List
                  </button>
                )}
              </div>
            </div>

            {/* Mobile Compact Filter Toggle Bar */}
            <div className="mobile-filter-toggle-row">
              <button
                type="button"
                className={`btn btn-sm ${mobileFiltersOpen ? "btn-soft" : ""}`}
                onClick={() => setMobileFiltersOpen((v) => !v)}
                style={{ flex: 1, justifyContent: "space-between" }}
              >
                <span>
                  Filters · {activeStates.length} States · {enabledApps.length} Apps · {maxAgeDays === 1 ? "24h" : `${maxAgeDays}d`}
                </span>
                <span style={{ fontSize: 11, opacity: 0.75 }}>{mobileFiltersOpen ? "Hide ▲" : "Edit ▼"}</span>
              </button>
              {customers.length > 0 && (
                <button
                  type="button"
                  className="btn btn-sm btn-soft"
                  onClick={() => setInboxMode((m) => (m === "focus" ? "grid" : "focus"))}
                >
                  {inboxMode === "focus" ? <LayoutGrid size={13} /> : <Square size={13} />}
                  {inboxMode === "focus" ? "Grid" : "Focus"}
                </button>
              )}
            </div>

            {/* Target States, Apps, Freshness & View Mode */}
            <div className={`summary-strip filter-collapse-box ${(mobileFiltersOpen || spotlightTourOpen) ? "is-open" : ""}`} style={{ flexDirection: "column", alignItems: "stretch", gap: 10 }}>
              <div data-tour="geo-bar" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)", display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <MapPin size={13} color="var(--accent)" /> States:
                  </span>
                  {SOUTH_STATES.map((st) => {
                    const active = activeStates.includes(st.id);
                    return (
                      <button
                        key={st.id}
                        type="button"
                        className={`pill-btn ${active ? "active" : ""}`}
                        style={{ padding: "4px 10px", fontSize: 12, display: "inline-flex", alignItems: "center", gap: 4 }}
                        onClick={() => toggleTargetState(st.id)}
                      >
                        {active && <Check size={11} />}
                        {st.short}
                      </button>
                    );
                  })}
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)", display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <Clock size={13} /> Freshness:
                  </span>
                  <select
                    value={maxAgeDays}
                    onChange={(e) => handleChangeFreshness(Number(e.target.value))}
                    style={{
                      padding: "4px 10px",
                      borderRadius: 999,
                      border: "1px solid var(--border-strong)",
                      fontSize: 12,
                      background: "#fff",
                      fontWeight: 600,
                    }}
                  >
                    <option value={1}>Last 24h</option>
                    <option value={3}>Last 3 days</option>
                    <option value={7}>Last 7 days</option>
                    <option value={14}>Last 14 days</option>
                    <option value={30}>Last 30 days</option>
                  </select>
                </div>
              </div>

              <div data-tour="apps-bar" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-secondary)" }}>Apps:</span>
                  {APPS_LIST.map((appItem) => {
                    const active = enabledApps.includes(appItem.id);
                    return (
                      <button
                        key={appItem.id}
                        type="button"
                        className={`pill-btn ${active ? "active" : ""}`}
                        style={{ padding: "4px 10px", fontSize: 12, display: "inline-flex", alignItems: "center", gap: 4 }}
                        onClick={() => toggleApp(appItem.id)}
                      >
                        {active && <Check size={11} />}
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

            </div>

            {scouting ? (
              <SearchProgressCard platforms={enabledApps} />
            ) : customers.length === 0 ? (
              <div className="welcome-card">
                <h2>Who should we find in South India today?</h2>
                <p>
                  Select your goals or your added products below, press <strong>Find 10 People Looking to Buy</strong>, and StrideDesk hunts fresh leads strictly inside Tamil Nadu, Karnataka, Kerala &amp; Andhra Pradesh!
                </p>

                <div data-tour="topic-area" style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12, width: "100%" }}>
                  <div className="topic-grid">
                    {DISCOVERY_TOPIC_PRESETS.map((tp) => {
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
                      maxWidth: 460,
                      padding: "10px 15px",
                      borderRadius: 999,
                      border: "1px solid var(--border-strong)",
                      textAlign: "center",
                      fontSize: 14,
                    }}
                    placeholder="Or type any product goal or city (e.g. hair fall, coimbatore, skincare)"
                    value={customTopic}
                    onChange={(e) => setCustomTopic(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !scouting) {
                        e.preventDefault();
                        handleRunLiveScrape();
                      }
                    }}
                  />
                </div>

                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", justifyContent: "center", marginTop: 6 }}>
                  <button
                    data-tour="find-btn"
                    type="button"
                    className="btn btn-primary btn-lg"
                    onClick={() => handleRunLiveScrape()}
                    disabled={scouting}
                  >
                    <Play size={16} />
                    {scouting ? "Searching South India..." : "Find 10 People Looking to Buy"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-lg"
                    onClick={() => setSpotlightTourOpen(true)}
                  >
                    <HelpCircle size={16} />
                    Spotlight Guide
                  </button>
                </div>

                <div style={{ display: "flex", gap: 14, flexWrap: "wrap", justifyContent: "center", marginTop: 6, fontSize: 13 }}>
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
                    <Sparkles size={13} /> Try 5 South India demo leads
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
                  const updated = await api.updateCustomer(cust.id, { drafted_dm: text });
                  syncCustomerLocally(updated);
                  showToast("Message saved.");
                }}
                onSaveNote={async (cust, noteText) => {
                  const updated = await api.updateCustomer(cust.id, { notes: noteText });
                  syncCustomerLocally(updated);
                }}
                onRegenerateDm={handleRegenerateDm}
              />
            ) : (
              <div className="cards-grid">
                {customers.map((c) => (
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
                      const updated = await api.updateCustomer(cust.id, { drafted_dm: text });
                      syncCustomerLocally(updated);
                      showToast("Message saved.");
                    }}
                    onSaveNote={async (cust, noteText) => {
                      const updated = await api.updateCustomer(cust.id, { notes: noteText });
                      syncCustomerLocally(updated);
                    }}
                    onRegenerateDm={handleRegenerateDm}
                  />
                ))}
              </div>
            )}
          </>
        )}

        {activeView === "products" && (
          <ProductsView
            products={products}
            currencySymbol={curr}
            onQuickAdd={() => {
              setEditingProduct(null);
              setQuickProductOpen(true);
            }}
            onEditProduct={(p) => {
              setEditingProduct(p);
              setQuickProductOpen(true);
            }}
            onSearchForProduct={(p) => {
              const prodTerms = p.keywords.length > 0 ? p.keywords.slice(0, 5) : [p.name];
              setCustomTopic(prodTerms[0]);
              handleRunLiveScrape({ overrideKeywords: prodTerms });
            }}
            onProductsChanged={setProducts}
            onNotify={showToast}
          />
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
                  <PlusCircle size={14} /> + Add Person
                </button>
              </div>
            </div>

            <div className="filter-bar" style={{ gap: 10 }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: 1 }}>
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
                <div className="filter-pills">
                  <button
                    className={`pill-btn ${pipelineStateFilter === "all" ? "active" : ""}`}
                    style={{ fontSize: 11.5, padding: "4px 10px" }}
                    onClick={() => setPipelineStateFilter("all")}
                  >
                    All States
                  </button>
                  {SOUTH_STATES.map((s) => (
                    <button
                      key={s.id}
                      className={`pill-btn ${pipelineStateFilter === s.id ? "active" : ""}`}
                      style={{ fontSize: 11.5, padding: "4px 10px" }}
                      onClick={() => setPipelineStateFilter(s.id)}
                    >
                      {s.short}
                    </button>
                  ))}
                </div>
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
                <h2>No saved customers in this filter yet</h2>
                <p>
                  Go to <strong>Today&apos;s Customers</strong>, send a message or book a call, and prospects automatically organize themselves here.
                </p>
                <button className="btn btn-primary" onClick={() => setActiveView("inbox")}>
                  Go to Today&apos;s Customers
                </button>
              </div>
            ) : (
              <div className="cards-grid">
                {visiblePipelineCustomers.map((c) => (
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
                      const updated = await api.updateCustomer(cust.id, { drafted_dm: text });
                      syncCustomerLocally(updated);
                      showToast("Message saved.");
                    }}
                    onSaveNote={async (cust, noteText) => {
                      const updated = await api.updateCustomer(cust.id, { notes: noteText });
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
                <p>Upcoming discovery calls &amp; Day-21 shake refill check-ins (all times in IST).</p>
              </div>
            </div>
            <CalendarView
              events={calendarEvents}
              onMarkSynced={async (id) => {
                await api.markCalendarSynced(id);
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
                <p>Manage products, South India regions, freshness rules, and backups.</p>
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
          const updated = await api.updateCustomer(cust.id, patch);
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
            const ev = await api.scheduleCall(scheduleCustomer.id, payload);
            await refreshAll();
            showToast(`Call booked with ${scheduleCustomer.display_name || scheduleCustomer.username}!`);
            return ev;
          }}
          onMarkSynced={async (eventId) => {
            await api.markCalendarSynced(eventId);
            await refreshAll();
          }}
        />
      )}

      {quickAddOpen && (
        <QuickAddModal
          onClose={() => setQuickAddOpen(false)}
          onAdded={async (msg) => {
            showToast(msg);
            await refreshAll();
          }}
        />
      )}

      {quickProductOpen && (
        <QuickProductModal
          editingProduct={editingProduct}
          currencySymbol={curr}
          onClose={() => {
            setQuickProductOpen(false);
            setEditingProduct(null);
          }}
          onSaved={async (prod, isEdit) => {
            showToast(isEdit ? `Updated "${prod.name}".` : `Added "${prod.name}"!`);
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

      {tutorialOpen && (
        <TutorialModal
          onClose={closeTutorial}
          onStartRealSearch={() => {
            setActiveView("inbox");
            handleRunLiveScrape();
          }}
        />
      )}

      {spotlightTourOpen && activeView === "inbox" && (
        <SpotlightTour
          onClose={() => setSpotlightTourOpen(false)}
          onLaunchSearch={() => handleRunLiveScrape()}
        />
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

export default App;
