export type CustomerStatus = "new" | "pending" | "call_scheduled" | "success" | "rejected";
export type DmTone = "friendly" | "punchy" | "coach" | "regional";

export interface ActivityItem {
  id: number;
  customer_id: number;
  event_type: string;
  summary: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface Customer {
  id: number;
  platform: string;
  username: string;
  username_norm: string;
  display_name: string;
  avatar_url: string;
  profile_url: string;
  dm_url: string;
  external_post_id: string;
  post_url: string;
  post_text: string;
  post_created_at: string | null;
  matched_keywords: string[];
  source_mode: string;
  intent_score: number;
  fitness_goal: string;
  recommended_product: string;
  pain_points: string[];
  assistant_summary: string;
  drafted_dm: string;
  dm_tone: DmTone;
  status: CustomerStatus;
  email: string;
  phone: string;
  deal_value: number;
  tags: string[];
  notes: string;
  dm_sent_count: number;
  last_dm_at: string | null;
  call_scheduled_at: string | null;
  call_duration_mins: number;
  call_title: string;
  call_meeting_link: string;
  call_notes: string;
  calendar_added: boolean;
  created_at: string;
  updated_at: string;
  activities: ActivityItem[];
  region_state: string;
  region_city: string;
  dialect_cues: string[];
  buyer_stage: string;
  life_event: string;
  why_reasons: string[];
  bundle_suggestion: string;
  bundle_value: number;
  warmup_comment: string;
  freshness_badge: string;
  followup_stage: number;
  followup_due_at: string | null;
  refill_due_at: string | null;
}

export interface SmartBrainData {
  summary_counts: {
    fresh_to_dm: number;
    followup_due: number;
    reorder_due: number;
    upcoming_calls: number;
    closed_revenue: number;
    currency_symbol: string;
  };
  state_counts: Record<string, number>;
  top_region_spotlight: string;
  today_gameplan: string[];
  golden_window_leads: Customer[];
  followup_due_leads: Customer[];
  reorder_due_leads: Customer[];
}

export interface CalendarEvent {
  id: number;
  customer_id: number;
  customer_username: string;
  customer_display_name: string;
  platform: string;
  title: string;
  start_at: string;
  duration_mins: number;
  meeting_link: string;
  notes: string;
  calendar_synced: boolean;
  google_calendar_url: string;
  outlook_calendar_url: string;
  ics_download_url: string;
  created_at: string;
}

export interface ScrapeRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  platforms: string[];
  keywords: string[];
  mode: string;
  found_total: number;
  inserted_new: number;
  skipped_duplicate_post: number;
  skipped_duplicate_user: number;
  skipped_low_relevance: number;
  status: string;
  notes: string;
}

export interface DashboardSummary {
  total_customers: number;
  counts_by_status: Record<string, number>;
  counts_by_platform: Record<string, number>;
  closed_revenue: number;
  seen_posts_count: number;
  seen_users_count: number;
  upcoming_calls_count: number;
  last_run: ScrapeRun | null;
  storage_mode?: "firebase" | "local";
  database_backend?: "firestore" | "sqlite";
}

export interface Product {
  id: number;
  name: string;
  category: string;
  price: number;
  pitch: string;
  keywords: string[];
  product_url: string;
  active: boolean;
  created_at: string;
}

export interface SettingsConfig {
  brand_name: string;
  client_name: string;
  target_region: string;
  target_states: string[];
  south_india_only: boolean;
  max_post_age_days: number;
  dialect_boost: boolean;
  currency_symbol: string;
  target_keywords: string[];
  enabled_platforms: string[];
  reddit_subreddits: string[];
  reddit_search_all: boolean;
  default_dm_tone: DmTone;
  default_meeting_link: string;
  llm_provider: "local" | "xai" | "gemini" | "openai";
  llm_api_key: string;
  llm_model: string;
  strict_official_apis: boolean;
  x_bearer_token: string;
  reddit_client_id: string;
  reddit_client_secret: string;
  threads_access_token: string;
  instagram_access_token: string;
  instagram_user_id: string;
  facebook_access_token: string;
  facebook_page_ids: string[];
  apify_token: string;
  apify_dataset_ids: string[];
}

export interface AssistantAction {
  type: string;
  label: string;
  payload: Record<string, unknown>;
}

export interface AssistantMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  engine?: string;
  actions?: AssistantAction[];
}

export interface DedupeLedger {
  total_seen_posts: number;
  total_seen_users: number;
  seen_posts: {
    id: number;
    platform: string;
    external_post_id: string;
    post_url_canonical: string;
    author_username_norm: string;
    first_seen_at: string;
  }[];
  seen_users: {
    id: number;
    platform: string;
    username_norm: string;
    user_external_id: string;
    first_seen_at: string;
  }[];
}
