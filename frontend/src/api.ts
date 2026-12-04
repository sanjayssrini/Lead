import { getFirebaseIdToken } from "./firebase";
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
  SmartBrainData,
} from "./types";

async function authorizedFetch(url: string, options?: RequestInit): Promise<Response> {
  const token = await getFirebaseIdToken();
  const buildHeaders = (tok: string | null) => ({
    "Content-Type": "application/json",
    ...(tok ? { Authorization: `Bearer ${tok}` } : {}),
    ...(options?.headers || {}),
  });

  let res = await fetch(url, {
    ...options,
    headers: buildHeaders(token),
  });

  if (res.status === 401 && token) {
    const fresh = await getFirebaseIdToken(true).catch(() => null);
    if (fresh) {
      res = await fetch(url, {
        ...options,
        headers: buildHeaders(fresh),
      });
    }
  }
  return res;
}

async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await authorizedFetch(url, options);
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(msg || `Request failed (${res.status})`);
  }
  return res.json();
}

async function triggerBlobDownload(url: string, filename: string): Promise<void> {
  const res = await authorizedFetch(url);
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(objUrl), 1000);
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
  downloadIcs: (eventId: number) =>
    triggerBlobDownload(`/api/calendar/events/${eventId}/ics`, `stridedesk-call-${eventId}.ics`),
  downloadCsv: () => triggerBlobDownload("/api/export/csv", "stridedesk-customers.csv"),
  runScrape: (payload: {
    platforms: string[];
    keywords?: string[];
    reddit_subreddits?: string[];
    reddit_search_all?: boolean;
    limit_per_platform?: number;
    min_intent_score?: number;
    target_states?: string[];
    south_india_only?: boolean;
    max_age_days?: number;
  }) =>
    req<{ run: ScrapeRun; inserted_customers: Customer[] }>("/api/scrape/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSmartBrain: () => req<SmartBrainData>("/api/brain"),
  recordFollowup: (id: number) =>
    req<Customer>(`/api/customers/${id}/record-followup`, { method: "POST" }),
  getObjectionReply: (id: number, reply_text: string, tone: DmTone = "friendly") =>
    req<{ detected_objection: string; strategy: string; suggested_reply: string }>(
      `/api/customers/${id}/objection-reply`,
      { method: "POST", body: JSON.stringify({ reply_text, tone }) }
    ),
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
  loadHerbalifeCatalog: () =>
    req<{ added_count: number; products: Product[] }>("/api/products/load-herbalife", {
      method: "POST",
    }),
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
