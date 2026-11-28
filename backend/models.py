"""Normalized SQLAlchemy ORM models for leads, permanent dedupe ledger, CRM, and calendar."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


def utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class ScrapeRun(Base):
    """Audit log of every social media scraping or batch import execution."""

    __tablename__ = "scrape_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    platforms_json: Mapped[str] = mapped_column(Text, default="[]")
    keywords_json: Mapped[str] = mapped_column(Text, default="[]")
    mode: Mapped[str] = mapped_column(String(32), default="live")  # live | ingest | sample
    found_total: Mapped[int] = mapped_column(Integer, default=0)
    inserted_new: Mapped[int] = mapped_column(Integer, default=0)
    skipped_duplicate_post: Mapped[int] = mapped_column(Integer, default=0)
    skipped_duplicate_user: Mapped[int] = mapped_column(Integer, default=0)
    skipped_low_relevance: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="completed")
    notes: Mapped[str] = mapped_column(Text, default="")


class SeenPost(Base):
    """Permanent deduplication ledger for scraped posts (survives card deletion/rejection)."""

    __tablename__ = "seen_posts"
    __table_args__ = (
        UniqueConstraint("platform", "external_post_id", name="uq_seen_post_platform_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(40), index=True)
    external_post_id: Mapped[str] = mapped_column(String(255))
    post_url_canonical: Mapped[str] = mapped_column(String(512), default="", index=True)
    author_username_norm: Mapped[str] = mapped_column(String(255), default="", index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    scrape_run_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("scrape_runs.id", ondelete="SET NULL"), nullable=True
    )


class SeenUser(Base):
    """Permanent deduplication ledger for scraped users (survives card deletion/rejection)."""

    __tablename__ = "seen_users"
    __table_args__ = (
        UniqueConstraint("platform", "username_norm", name="uq_seen_user_platform_handle"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(40), index=True)
    username_norm: Mapped[str] = mapped_column(String(255))
    user_external_id: Mapped[str] = mapped_column(String(255), default="", index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    scrape_run_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("scrape_runs.id", ondelete="SET NULL"), nullable=True
    )


class Product(Base):
    """Client's fitness product catalog used for smart matching and DM personalization."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(80), default="Supplements")
    price: Mapped[float] = mapped_column(Float, default=0.0)
    pitch: Mapped[str] = mapped_column(Text, default="")
    keywords_json: Mapped[str] = mapped_column(Text, default="[]")
    product_url: Mapped[str] = mapped_column(String(512), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Customer(Base):
    """Full CRM customer card created from a discovered social post."""

    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("platform", "username_norm", name="uq_customer_platform_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(40), index=True)
    username: Mapped[str] = mapped_column(String(255))
    username_norm: Mapped[str] = mapped_column(String(255), index=True)
    user_external_id: Mapped[str] = mapped_column(String(255), default="")
    display_name: Mapped[str] = mapped_column(String(255), default="")
    avatar_url: Mapped[str] = mapped_column(String(512), default="")
    profile_url: Mapped[str] = mapped_column(String(512), default="")
    dm_url: Mapped[str] = mapped_column(String(1024), default="")

    external_post_id: Mapped[str] = mapped_column(String(255), index=True)
    post_url: Mapped[str] = mapped_column(String(512), default="")
    post_text: Mapped[str] = mapped_column(Text, default="")
    post_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    matched_keywords_json: Mapped[str] = mapped_column(Text, default="[]")
    source_mode: Mapped[str] = mapped_column(String(32), default="live")  # live | ingest | sample

    intent_score: Mapped[int] = mapped_column(Integer, default=50, index=True)
    fitness_goal: Mapped[str] = mapped_column(String(120), default="General Fitness")
    recommended_product: Mapped[str] = mapped_column(String(160), default="")
    pain_points_json: Mapped[str] = mapped_column(Text, default="[]")
    assistant_summary: Mapped[str] = mapped_column(Text, default="")
    drafted_dm: Mapped[str] = mapped_column(Text, default="")
    dm_tone: Mapped[str] = mapped_column(String(32), default="friendly")

    status: Mapped[str] = mapped_column(
        String(32), default="new", index=True
    )  # new | pending | call_scheduled | success | rejected
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    deal_value: Mapped[float] = mapped_column(Float, default=0.0)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    notes: Mapped[str] = mapped_column(Text, default="")

    dm_sent_count: Mapped[int] = mapped_column(Integer, default=0)
    last_dm_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    call_scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    call_duration_mins: Mapped[int] = mapped_column(Integer, default=30)
    call_title: Mapped[str] = mapped_column(String(255), default="")
    call_meeting_link: Mapped[str] = mapped_column(String(512), default="")
    call_notes: Mapped[str] = mapped_column(Text, default="")
    calendar_added: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    activities: Mapped[list["ActivityLog"]] = relationship(
        "ActivityLog", back_populates="customer", cascade="all, delete-orphan", order_by="ActivityLog.created_at.desc()"
    )
    calendar_events: Mapped[list["CalendarEvent"]] = relationship(
        "CalendarEvent", back_populates="customer", cascade="all, delete-orphan"
    )


class ActivityLog(Base):
    """Immutable chronological audit trail for every interaction with a customer."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(64))  # scraped | dm_opened | status_changed | call_scheduled | calendar_exported | note_updated
    summary: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="activities")


class CalendarEvent(Base):
    """Persistent scheduled discovery/sales calls linked to customer records."""

    __tablename__ = "calendar_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duration_mins: Mapped[int] = mapped_column(Integer, default=30)
    meeting_link: Mapped[str] = mapped_column(String(512), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    calendar_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="calendar_events")


class AppSetting(Base):
    """Key-value persistent settings store for brand voice, keywords, and optional connectors."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
