/**
 * Browser-side fallback mirror used ONLY when the backend reports `storage_mode === "ephemeral"`
 * (for example, Vercel serverless deployments running on `/tmp/stridedesk.db` without Postgres).
 * Keeps found leads, pipeline updates, notes, and scheduled calls seamless across cold starts.
 */

import type { CalendarEvent, Customer, DashboardSummary } from "./types";

const CUSTOMERS_KEY = "stridedesk_cloud_customers_v1";
const DISMISSED_USER_KEYS = "stridedesk_cloud_dismissed_v1";
const KNOWN_KEYS_KEY = "stridedesk_cloud_known_keys_v1";
const EVENTS_KEY = "stridedesk_cloud_events_v1";

function safeParse<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function safeSave(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore quota errors cleanly
  }
}

export function customerIdentityKey(c: Pick<Customer, "platform" | "username_norm" | "username">): string {
  const uname = (c.username_norm || c.username || "").trim().replace(/^@/, "").toLowerCase();
  return `${(c.platform || "").toLowerCase()}:${uname}`;
}

export function loadStoredCustomers(): Customer[] {
  return safeParse<Customer[]>(CUSTOMERS_KEY, []);
}

export function loadDismissedKeys(): string[] {
  return safeParse<string[]>(DISMISSED_USER_KEYS, []);
}

export function loadKnownExternalKeys(): string[] {
  return safeParse<string[]>(KNOWN_KEYS_KEY, []);
}

function recordKnownKeys(customers: Customer[]): void {
  const existing = new Set(loadKnownExternalKeys());
  for (const c of customers) {
    if (c.external_post_id) {
      existing.add(`post:${c.platform.toLowerCase()}:${c.external_post_id}`.toLowerCase());
    }
    const idKey = customerIdentityKey(c);
    if (idKey) {
      existing.add(`user:${idKey}`.toLowerCase());
    }
  }
  safeSave(KNOWN_KEYS_KEY, Array.from(existing).slice(-500));
}

export function mergeCustomersIntoStore(
  incoming: Customer[],
  options?: { preferIncoming?: boolean }
): Customer[] {
  const preferIncoming = options?.preferIncoming ?? true;
  const dismissed = new Set(loadDismissedKeys());
  const byKey = new Map<string, Customer>();

  for (const c of loadStoredCustomers()) {
    const k = customerIdentityKey(c);
    if (!dismissed.has(k)) {
      byKey.set(k, c);
    }
  }

  for (const c of incoming) {
    const k = customerIdentityKey(c);
    if (dismissed.has(k) && !preferIncoming) {
      continue;
    }
    if (preferIncoming && dismissed.has(k)) {
      const cleaned = Array.from(dismissed).filter((x) => x !== k);
      safeSave(DISMISSED_USER_KEYS, cleaned);
      dismissed.delete(k);
    }
    const prev = byKey.get(k);
    if (!prev || preferIncoming || new Date(c.updated_at).getTime() >= new Date(prev.updated_at).getTime()) {
      byKey.set(k, c);
    }
  }

  const merged = Array.from(byKey.values()).sort(
    (a, b) => b.intent_score - a.intent_score || new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  );
  safeSave(CUSTOMERS_KEY, merged);
  recordKnownKeys(merged);
  return merged;
}

export function removeCustomerFromStore(customer: Customer): Customer[] {
  const key = customerIdentityKey(customer);
  const dismissed = Array.from(new Set([...loadDismissedKeys(), key]));
  safeSave(DISMISSED_USER_KEYS, dismissed);
  recordKnownKeys([customer]);

  const remaining = loadStoredCustomers().filter((c) => customerIdentityKey(c) !== key);
  safeSave(CUSTOMERS_KEY, remaining);
  return remaining;
}

export function clearInboxFromStore(fullReset: boolean): Customer[] {
  const current = loadStoredCustomers();
  const kept = current.filter((c) => c.status !== "new");
  safeSave(CUSTOMERS_KEY, kept);

  if (fullReset) {
    const retainedKeys = new Set<string>();
    const known: string[] = [];
    for (const c of kept) {
      retainedKeys.add(customerIdentityKey(c));
      if (c.external_post_id) known.push(`post:${c.platform.toLowerCase()}:${c.external_post_id}`.toLowerCase());
      known.push(`user:${customerIdentityKey(c)}`.toLowerCase());
    }
    safeSave(DISMISSED_USER_KEYS, []);
    safeSave(KNOWN_KEYS_KEY, known);
  } else {
    recordKnownKeys(current);
  }
  return kept;
}

export function filterCustomersForView(all: Customer[], status: string, search: string): Customer[] {
  const q = search.trim().toLowerCase();
  return all.filter((c) => {
    if (status && status !== "all" && c.status !== status) {
      return false;
    }
    if (q) {
      const hay = `${c.username} ${c.display_name} ${c.post_text} ${c.recommended_product} ${c.notes}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export function loadStoredEvents(): CalendarEvent[] {
  return safeParse<CalendarEvent[]>(EVENTS_KEY, []);
}

export function mergeEventsIntoStore(incoming: CalendarEvent[]): CalendarEvent[] {
  const byKey = new Map<string, CalendarEvent>();
  for (const ev of loadStoredEvents()) {
    byKey.set(`${ev.customer_username}:${ev.start_at}:${ev.title}`, ev);
  }
  for (const ev of incoming) {
    byKey.set(`${ev.customer_username}:${ev.start_at}:${ev.title}`, ev);
  }
  const merged = Array.from(byKey.values()).sort(
    (a, b) => new Date(a.start_at).getTime() - new Date(b.start_at).getTime()
  );
  safeSave(EVENTS_KEY, merged);
  return merged;
}

export function buildMergedDashboard(
  serverDash: DashboardSummary,
  allCustomers: Customer[],
  allEvents: CalendarEvent[]
): DashboardSummary {
  const countsByStatus: Record<string, number> = {};
  const countsByPlatform: Record<string, number> = {};
  let closedRevenue = 0;

  for (const c of allCustomers) {
    countsByStatus[c.status] = (countsByStatus[c.status] || 0) + 1;
    countsByPlatform[c.platform] = (countsByPlatform[c.platform] || 0) + 1;
    if (c.status === "success") {
      closedRevenue += Number(c.deal_value || 0);
    }
  }

  const nowMs = Date.now();
  const upcomingCalls = allEvents.filter((ev) => new Date(ev.start_at).getTime() >= nowMs).length;

  return {
    ...serverDash,
    total_customers: allCustomers.length,
    counts_by_status: countsByStatus,
    counts_by_platform: countsByPlatform,
    closed_revenue: closedRevenue,
    upcoming_calls_count: upcomingCalls,
    seen_posts_count: Math.max(serverDash.seen_posts_count || 0, loadKnownExternalKeys().filter((k) => k.startsWith("post:")).length),
    seen_users_count: Math.max(serverDash.seen_users_count || 0, allCustomers.length),
  };
}
