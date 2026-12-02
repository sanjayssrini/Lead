import type {
  AssistantAction,
  CalendarEvent,
  Customer,
  CustomerStatus,
  DashboardSummary,
  DedupeLedger,
  DmTone,
  Product,
  ScrapeRun,
  SettingsConfig,
} from "./types";

async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(msg || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  getDashboard: () => req<DashboardSummary>("/api/dashboard"),
  listCustomers: (params?: {
    status?: string;
    platform?: string;
    search?: string;
    sort?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.platform) qs.set("platform", params.platform);
    if (params?.search) qs.set("search", params.search);
    if (params?.sort) qs.set("sort", params.sort);
    return req<Customer[]>(`/api/customers?${qs.toString()}`);
  },
  updateCustomer: (
    id: number,
    patch: Partial<{
      status: CustomerStatus;
      display_name: string;
      email: string;
      phone: string;
      deal_value: number;
      recommended_product: string;
      tags: string[];
      notes: string;
      drafted_dm: string;
      dm_tone: DmTone;
    }>
  ) =>
    req<Customer>(`/api/customers/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteCustomer: (id: number) =>
    req<{ deleted: boolean; dedupe_preserved: boolean }>(`/api/customers/${id}`, {
      method: "DELETE",
    }),
  resetInbox: (mode: "clear_inbox" | "full_reset") =>
    req<{ mode: string; deleted_inbox_count: number; cleared_dedupe_ledger: boolean }>(
      "/api/customers/inbox/reset",
      {
        method: "POST",
        body: JSON.stringify({ mode }),
      }
    ),
  recordDmOpened: (id: number, moveToPending = true) =>
    req<{ customer: Customer; dm_url: string }>(
      `/api/customers/${id}/dm-opened?move_to_pending=${moveToPending}`,
      { method: "POST" }
    ),
  regenerateDm: (id: number, tone: DmTone) =>
    req<Customer>(`/api/customers/${id}/regenerate-dm?tone=${tone}`, {
      method: "POST",
    }),
  scheduleCall: (
    id: number,
    payload: {
      start_at: string;
      duration_mins: number;
      title?: string;
      meeting_link?: string;
      notes?: string;
      mark_calendar_added?: boolean;
    }
  ) =>
    req<CalendarEvent>(`/api/customers/${id}/schedule-call`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listCalendarEvents: () => req<CalendarEvent[]>("/api/calendar/events"),
  markCalendarSynced: (eventId: number) =>
    req<CalendarEvent>(`/api/calendar/events/${eventId}/mark-synced`, {
      method: "PATCH",
    }),
  runScrape: (payload: {
    platforms: string[];
    keywords?: string[];
    reddit_subreddits?: string[];
    reddit_search_all?: boolean;
    limit_per_platform?: number;
    min_intent_score?: number;
    known_external_keys?: string[];
  }) =>
    req<{ run: ScrapeRun; inserted_customers: Customer[] }>("/api/scrape/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  restoreCustomer: (c: Customer) =>
    req<Customer>("/api/customers/restore", {
      method: "POST",
      body: JSON.stringify({
        platform: c.platform,
        username: c.username,
        display_name: c.display_name,
        avatar_url: c.avatar_url,
        profile_url: c.profile_url,
        dm_url: c.dm_url,
        external_post_id: c.external_post_id,
        post_url: c.post_url,
        post_text: c.post_text,
        post_created_at: c.post_created_at,
        matched_keywords: c.matched_keywords,
        source_mode: c.source_mode,
        intent_score: c.intent_score,
        fitness_goal: c.fitness_goal,
        recommended_product: c.recommended_product,
        pain_points: c.pain_points,
        assistant_summary: c.assistant_summary,
        drafted_dm: c.drafted_dm,
        dm_tone: c.dm_tone,
        status: c.status,
        email: c.email,
        phone: c.phone,
        deal_value: c.deal_value,
        tags: c.tags,
        notes: c.notes,
        dm_sent_count: c.dm_sent_count,
        last_dm_at: c.last_dm_at,
      }),
    }),
  loadSampleLeads: () =>
    req<{ run: ScrapeRun; inserted_customers: Customer[] }>("/api/scrape/sample", {
      method: "POST",
    }),
  ingestManualBatch: (
    items: {
      platform: string;
      username: string;
      display_name?: string;
      post_text: string;
      post_url?: string;
      external_post_id?: string;
      profile_url?: string;
    }[]
  ) =>
    req<{ run: ScrapeRun; inserted_customers: Customer[] }>("/api/leads/ingest", {
      method: "POST",
      body: JSON.stringify({ items }),
    }),
  listScrapeRuns: () => req<ScrapeRun[]>("/api/scrape/runs"),
  getDedupeLedger: (search = "") =>
    req<DedupeLedger>(`/api/dedupe/ledger?search=${encodeURIComponent(search)}`),
  queryAssistant: (payload: {
    message: string;
    customer_id?: number | null;
    tone?: DmTone;
    history?: { role: "user" | "assistant"; text: string }[];
  }) =>
    req<{
      reply: string;
      engine: string;
      suggested_dm: string | null;
      actions: AssistantAction[];
    }>("/api/assistant/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listProducts: () => req<Product[]>("/api/products"),
  createProduct: (payload: Omit<Product, "id" | "created_at">) =>
    req<Product>("/api/products", { method: "POST", body: JSON.stringify(payload) }),
  updateProduct: (id: number, payload: Omit<Product, "id" | "created_at">) =>
    req<Product>(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteProduct: (id: number) =>
    req<{ deleted: boolean }>(`/api/products/${id}`, { method: "DELETE" }),
  getSettings: () => req<SettingsConfig>("/api/settings"),
  saveSettings: (payload: SettingsConfig) =>
    req<SettingsConfig>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
};
