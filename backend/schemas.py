"""Pydantic request/response schemas for the StrideDesk API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

CustomerStatus = Literal["new", "pending", "call_scheduled", "success", "rejected"]
DmTone = Literal["friendly", "punchy", "coach", "regional"]


class ProductIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    category: str = "Weight Management & Meals"
    price: float = 0.0
    pitch: str = ""
    keywords: list[str] = Field(default_factory=list)
    product_url: str = ""
    active: bool = True


class ProductOut(ProductIn):
    id: int
    created_at: datetime


class ActivityOut(BaseModel):
    id: int
    customer_id: int
    event_type: str
    summary: str
    metadata: dict = Field(default_factory=dict)
    created_at: datetime


class CustomerOut(BaseModel):
    id: int
    platform: str
    username: str
    username_norm: str
    display_name: str
    avatar_url: str
    profile_url: str
    dm_url: str
    external_post_id: str
    post_url: str
    post_text: str
    post_created_at: Optional[datetime] = None
    matched_keywords: list[str] = Field(default_factory=list)
    source_mode: str
    intent_score: int
    fitness_goal: str
    recommended_product: str
    pain_points: list[str] = Field(default_factory=list)
    assistant_summary: str
    drafted_dm: str
    dm_tone: str
    status: CustomerStatus
    email: str
    phone: str
    deal_value: float
    tags: list[str] = Field(default_factory=list)
    notes: str
    dm_sent_count: int
    last_dm_at: Optional[datetime] = None
    call_scheduled_at: Optional[datetime] = None
    call_duration_mins: int
    call_title: str
    call_meeting_link: str
    call_notes: str
    calendar_added: bool
    created_at: datetime
    updated_at: datetime
    activities: list[ActivityOut] = Field(default_factory=list)

    # Smart Brain & South India geo-intelligence metadata
    region_state: str = ""
    region_city: str = ""
    dialect_cues: list[str] = Field(default_factory=list)
    buyer_stage: str = "Problem-Aware"
    life_event: str = ""
    why_reasons: list[str] = Field(default_factory=list)
    bundle_suggestion: str = ""
    bundle_value: float = 0.0
    warmup_comment: str = ""
    freshness_badge: str = ""
    followup_stage: int = 0
    followup_due_at: Optional[datetime] = None
    refill_due_at: Optional[datetime] = None


class CustomerUpdate(BaseModel):
    status: Optional[CustomerStatus] = None
    display_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    deal_value: Optional[float] = None
    recommended_product: Optional[str] = None
    tags: Optional[list[str]] = None
    notes: Optional[str] = None
    drafted_dm: Optional[str] = None
    dm_tone: Optional[DmTone] = None


class ScheduleCallIn(BaseModel):
    start_at: datetime
    duration_mins: int = Field(default=30, ge=5, le=240)
    title: Optional[str] = None
    meeting_link: str = ""
    notes: str = ""
    mark_calendar_added: bool = False


class CalendarEventOut(BaseModel):
    id: int
    customer_id: int
    customer_username: str
    customer_display_name: str
    platform: str
    title: str
    start_at: datetime
    duration_mins: int
    meeting_link: str
    notes: str
    calendar_synced: bool
    google_calendar_url: str
    outlook_calendar_url: str
    ics_download_url: str
    created_at: datetime


class ScrapeRequest(BaseModel):
    platforms: list[str] = Field(default_factory=lambda: ["reddit", "instagram", "x", "threads", "facebook"])
    keywords: Optional[list[str]] = None
    reddit_subreddits: Optional[list[str]] = None
    reddit_search_all: Optional[bool] = None
    limit_per_platform: int = Field(default=10, ge=1, le=50)
    min_intent_score: int = Field(default=25, ge=0, le=100)
    known_external_keys: list[str] = Field(default_factory=list)
    target_states: Optional[list[str]] = None
    south_india_only: Optional[bool] = None
    max_age_days: Optional[int] = Field(default=None, ge=1, le=365)


class CustomerRestoreIn(BaseModel):
    platform: str
    username: str
    display_name: str = ""
    avatar_url: str = ""
    profile_url: str = ""
    dm_url: str = ""
    external_post_id: str
    post_url: str = ""
    post_text: str = ""
    post_created_at: Optional[datetime] = None
    matched_keywords: list[str] = Field(default_factory=list)
    source_mode: str = "live"
    intent_score: int = 50
    fitness_goal: str = "General Fitness"
    recommended_product: str = ""
    pain_points: list[str] = Field(default_factory=list)
    assistant_summary: str = ""
    drafted_dm: str = ""
    dm_tone: DmTone = "friendly"
    status: CustomerStatus = "new"
    email: str = ""
    phone: str = ""
    deal_value: float = 0.0
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    dm_sent_count: int = 0
    last_dm_at: Optional[datetime] = None


class InboxResetIn(BaseModel):
    mode: Literal["clear_inbox", "full_reset"] = "clear_inbox"


class ManualIngestItem(BaseModel):
    platform: str = Field(..., min_length=1, max_length=40)
    username: str = Field(..., min_length=1, max_length=255)
    display_name: str = ""
    post_text: str = Field(..., min_length=1)
    post_url: str = ""
    external_post_id: str = ""
    profile_url: str = ""
    avatar_url: str = ""
    user_external_id: str = ""


class ManualIngestBatch(BaseModel):
    items: list[ManualIngestItem] = Field(..., min_length=1)


class ScrapeRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: Optional[datetime] = None
    platforms: list[str]
    keywords: list[str]
    mode: str
    found_total: int
    inserted_new: int
    skipped_duplicate_post: int
    skipped_duplicate_user: int
    skipped_low_relevance: int
    status: str
    notes: str


class AssistantMessageTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class AssistantQueryIn(BaseModel):
    message: str = Field(..., min_length=1)
    customer_id: Optional[int] = None
    selected_customer_key: Optional[str] = None
    tone: DmTone = "friendly"
    history: list[AssistantMessageTurn] = Field(default_factory=list)
    client_customers: list[CustomerRestoreIn] = Field(default_factory=list)


class AssistantAction(BaseModel):
    type: str
    label: str
    payload: dict = Field(default_factory=dict)


class AssistantResponseOut(BaseModel):
    reply: str
    engine: str
    suggested_dm: Optional[str] = None
    actions: list[AssistantAction] = Field(default_factory=list)


class ObjectionReplyIn(BaseModel):
    reply_text: str = Field(..., min_length=1)
    tone: DmTone = "friendly"


class SettingsPayload(BaseModel):
    brand_name: str = "StrideDesk Herbalife South India"
    client_name: str = "Maya"
    target_region: str = "India"
    target_states: list[str] = Field(
        default_factory=lambda: ["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"]
    )
    south_india_only: bool = True
    max_post_age_days: int = 14
    dialect_boost: bool = True
    currency_symbol: str = "₹"
    target_keywords: list[str] = Field(default_factory=list)
    enabled_platforms: list[str] = Field(default_factory=list)
    reddit_subreddits: list[str] = Field(default_factory=list)
    reddit_search_all: bool = True
    default_dm_tone: DmTone = "friendly"
    default_meeting_link: str = ""
    llm_provider: Literal["local", "xai", "gemini", "openai"] = "local"
    llm_api_key: str = ""
    llm_model: str = ""
    strict_official_apis: bool = False
    x_bearer_token: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    threads_access_token: str = ""
    instagram_access_token: str = ""
    instagram_user_id: str = ""
    facebook_access_token: str = ""
    facebook_page_ids: list[str] = Field(default_factory=list)
    apify_token: str = ""
    apify_dataset_ids: list[str] = Field(default_factory=list)
