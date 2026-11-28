import React, { useEffect, useState } from "react";
import {
  CalendarPlus,
  Clock,
  ExternalLink,
  MessageSquareShare,
  PanelRightOpen,
  RefreshCw,
  Trash2,
} from "lucide-react";
import type { Customer, CustomerStatus, DmTone } from "../types";
import { PlatformBadge } from "./PlatformBadge";

interface LeadCardProps {
  customer: Customer;
  currencySymbol: string;
  isSelected: boolean;
  onSelect: (c: Customer) => void;
  onOpenDetail: (c: Customer) => void;
  onOpenDm: (c: Customer, draftText: string) => void;
  onUpdateStatus: (c: Customer, status: CustomerStatus) => void;
  onOpenSchedule: (c: Customer) => void;
  onDelete: (c: Customer) => void;
  onSaveDraft: (c: Customer, draftText: string) => void;
  onRegenerateDm: (c: Customer, tone: DmTone) => void;
}

const STATUS_BUTTONS: { value: CustomerStatus; label: string }[] = [
  { value: "pending", label: "DM Sent" },
  { value: "call_scheduled", label: "Book Call" },
  { value: "success", label: "Won" },
  { value: "rejected", label: "Pass" },
];

const STATUS_BADGE_TEXT: Record<CustomerStatus, string> = {
  new: "Fresh Lead",
  pending: "DM Sent",
  call_scheduled: "Call Booked",
  success: "Won",
  rejected: "Passed",
};

function formatPostTimestamp(iso: string | null, fallbackIso: string): { text: string; isPostTime: boolean } {
  const target = iso || fallbackIso;
  const d = new Date(target);
  if (Number.isNaN(d.getTime())) return { text: "", isPostTime: Boolean(iso) };
  const diffMins = Math.max(0, Math.round((Date.now() - d.getTime()) / 60000));
  let rel = "";
  if (diffMins < 60) rel = `${diffMins}m ago`;
  else if (diffMins < 1440) rel = `${Math.floor(diffMins / 60)}h ago`;
  else rel = `${Math.floor(diffMins / 1440)}d ago`;

  const formatted = d.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
  return { text: `${formatted} (${rel})`, isPostTime: Boolean(iso) };
}

export const LeadCard: React.FC<LeadCardProps> = ({
  customer,
  currencySymbol,
  isSelected,
  onSelect,
  onOpenDetail,
  onOpenDm,
  onUpdateStatus,
  onOpenSchedule,
  onDelete,
  onSaveDraft,
  onRegenerateDm,
}) => {
  const [draft, setDraft] = useState(customer.drafted_dm);

  useEffect(() => {
    setDraft(customer.drafted_dm);
  }, [customer.drafted_dm, customer.id]);

  const intentClass =
    customer.intent_score >= 70
      ? "intent-high"
      : customer.intent_score >= 45
      ? "intent-warm"
      : "intent-cool";

  const intentText =
    customer.intent_score >= 70
      ? `Hot Lead · ${customer.intent_score}%`
      : customer.intent_score >= 45
      ? `Warm · ${customer.intent_score}%`
      : `Casual · ${customer.intent_score}%`;

  const initials = (customer.display_name || customer.username || "?")
    .slice(0, 2)
    .toUpperCase();

  const postTime = formatPostTimestamp(customer.post_created_at, customer.created_at);

  return (
    <article
      className={`lead-card ${isSelected ? "selected" : ""}`}
      onClick={() => onSelect(customer)}
    >
      <div className="lead-card-header">
        <div className="lead-identity">
          <div className="lead-avatar">
            {customer.avatar_url ? (
              <img src={customer.avatar_url} alt={customer.username} />
            ) : (
              initials
            )}
          </div>
          <div style={{ minWidth: 0 }}>
            <div className="lead-name">{customer.display_name || customer.username}</div>
            <div className="lead-handle">
              <PlatformBadge platform={customer.platform} />
              <span>@{customer.username}</span>
              {customer.dm_sent_count > 0 && <span>· DM×{customer.dm_sent_count}</span>}
            </div>
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span className={`intent-badge ${intentClass}`}>{intentText}</span>
          <button
            type="button"
            className="btn btn-sm"
            style={{ padding: "4px 7px" }}
            title="Delete card (user remains blocked from re-scraping)"
            onClick={(e) => {
              e.stopPropagation();
              onDelete(customer);
            }}
          >
            <Trash2 size={13} color="var(--ink-muted)" />
          </button>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 6,
          fontSize: 12,
          fontFamily: "var(--font-mono)",
          color: "var(--ink-secondary)",
        }}
      >
        <Clock size={12} color="var(--ink-muted)" />
        <span>
          {postTime.isPostTime ? "Posted" : "Captured"} {postTime.text}
        </span>
      </div>

      <div className="post-quote">{customer.post_text}</div>

      <div className="fit-row">
        <span className="product-chip">
          Pitch: {customer.recommended_product} ({currencySymbol}
          {customer.deal_value.toFixed(0)})
        </span>
        <span style={{ color: "var(--ink-muted)", fontSize: 12 }}>
          Goal: <strong style={{ color: "var(--ink-secondary)" }}>{customer.fitness_goal}</strong>
        </span>
      </div>

      <div className="scout-note">{customer.assistant_summary}</div>

      {customer.call_scheduled_at && customer.status === "call_scheduled" && (
        <div
          style={{
            padding: "8px 11px",
            borderRadius: 8,
            background: "var(--status-call-bg)",
            color: "var(--status-call)",
            fontSize: 12.5,
            fontWeight: 600,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 8,
          }}
        >
          <span>Call: {new Date(customer.call_scheduled_at).toLocaleString()}</span>
          <span>{customer.calendar_added ? "Calendar synced" : "Local only"}</span>
        </div>
      )}

      <div className="dm-box" onClick={(e) => e.stopPropagation()}>
        <div className="dm-box-top">
          <span className="dm-box-label">Suggested DM (Editable)</span>
          <div className="tone-switch">
            {(["friendly", "punchy", "coach"] as DmTone[]).map((tone) => (
              <button
                key={tone}
                type="button"
                className={`tone-chip ${customer.dm_tone === tone ? "active" : ""}`}
                onClick={() => onRegenerateDm(customer, tone)}
                title={`Rewrite in ${tone} tone`}
              >
                {tone}
              </button>
            ))}
          </div>
        </div>

        <textarea
          className="dm-textarea"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={() => {
            if (draft !== customer.drafted_dm) {
              onSaveDraft(customer, draft);
            }
          }}
        />

        <div className="card-cta-row">
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => onOpenDm(customer, draft)}
          >
            <MessageSquareShare size={14} />
            Copy Message &amp; Open DM
          </button>

          {customer.post_url && (
            <a
              className="btn btn-sm"
              href={customer.post_url}
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={13} />
              View Post
            </a>
          )}

          <button
            type="button"
            className="btn btn-sm"
            onClick={() => onRegenerateDm(customer, customer.dm_tone || "friendly")}
            title="Regenerate DM opener"
          >
            <RefreshCw size={13} />
          </button>

          <button
            type="button"
            className="btn btn-sm"
            style={{ marginLeft: "auto" }}
            onClick={() => onOpenDetail(customer)}
          >
            <PanelRightOpen size={13} />
            Details
          </button>
        </div>
      </div>

      <div className="status-bar" onClick={(e) => e.stopPropagation()}>
        <span className={`status-tag ${customer.status}`}>
          {STATUS_BADGE_TEXT[customer.status]}
        </span>
        <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginLeft: "auto" }}>
          {STATUS_BUTTONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              className={`status-pill ${
                customer.status === opt.value ? `active-${opt.value}` : ""
              }`}
              onClick={() => {
                if (opt.value === "call_scheduled") {
                  onOpenSchedule(customer);
                } else {
                  onUpdateStatus(customer, opt.value);
                }
              }}
            >
              {opt.value === "call_scheduled" ? (
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                  <CalendarPlus size={11} /> {opt.label}
                </span>
              ) : (
                opt.label
              )}
            </button>
          ))}
        </div>
      </div>
    </article>
  );
};
