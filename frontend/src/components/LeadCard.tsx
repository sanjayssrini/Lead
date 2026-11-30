import React, { useEffect, useState } from "react";
import {
  CalendarPlus,
  Check,
  CheckCircle2,
  Clock,
  ExternalLink,
  MessageSquareShare,
  StickyNote,
  Trash2,
  XCircle,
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
  onSaveNote: (c: Customer, noteText: string) => Promise<void>;
  onRegenerateDm: (c: Customer, tone: DmTone) => void;
}

const STATUS_BADGE_TEXT: Record<CustomerStatus, string> = {
  new: "New",
  pending: "Waiting Reply",
  call_scheduled: "Call Booked",
  success: "Bought!",
  rejected: "Skipped",
};

function formatPostTimestamp(iso: string | null, fallbackIso: string): string {
  const target = iso || fallbackIso;
  const d = new Date(target);
  if (Number.isNaN(d.getTime())) return "";
  const mins = Math.max(0, Math.round((Date.now() - d.getTime()) / 60000));
  const rel =
    mins < 60
      ? `${mins}m ago`
      : mins < 1440
      ? `${Math.floor(mins / 60)}h ago`
      : `${Math.floor(mins / 1440)}d ago`;
  return `${iso ? "Posted" : "Added"} ${rel}`;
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
  onSaveNote,
}) => {
  const [draft, setDraft] = useState(customer.drafted_dm);
  const [note, setNote] = useState(customer.notes || "");
  const [noteSaved, setNoteSaved] = useState(false);

  useEffect(() => {
    setDraft(customer.drafted_dm);
    setNote(customer.notes || "");
    setNoteSaved(false);
  }, [customer.drafted_dm, customer.notes, customer.id]);

  const initials = (customer.display_name || customer.username || "?")
    .slice(0, 2)
    .toUpperCase();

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
              <span>·</span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                <Clock size={11} />
                {formatPostTimestamp(customer.post_created_at, customer.created_at)}
              </span>
            </div>
          </div>
        </div>

        <button
          type="button"
          className="btn btn-sm"
          style={{ padding: "4px 6px", borderColor: "transparent" }}
          title="Remove"
          onClick={(e) => {
            e.stopPropagation();
            onDelete(customer);
          }}
        >
          <Trash2 size={14} color="var(--ink-muted)" />
        </button>
      </div>

      <div className="post-quote">{customer.post_text}</div>

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
        <span className="product-chip">
          {customer.recommended_product} · {currencySymbol}
          {customer.deal_value.toFixed(0)}
        </span>
        {customer.post_url && (
          <a
            href={customer.post_url}
            target="_blank"
            rel="noreferrer"
            onClick={(e) => e.stopPropagation()}
            style={{ fontSize: 12, color: "var(--ink-secondary)", fontWeight: 600, textDecoration: "none" }}
          >
            See post <ExternalLink size={11} />
          </a>
        )}
      </div>

      {customer.call_scheduled_at && customer.status === "call_scheduled" && (
        <div
          style={{
            padding: "8px 11px",
            borderRadius: 8,
            background: "var(--status-call-bg)",
            color: "var(--status-call)",
            fontSize: 12.5,
            fontWeight: 600,
          }}
        >
          Call: {new Date(customer.call_scheduled_at).toLocaleString()}
        </div>
      )}

      <div className="dm-box" onClick={(e) => e.stopPropagation()}>
        <textarea
          className="dm-textarea"
          style={{ minHeight: 60 }}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={() => {
            if (draft !== customer.drafted_dm) {
              onSaveDraft(customer, draft);
            }
          }}
        />
        <button
          type="button"
          className="btn btn-primary"
          style={{ width: "100%" }}
          onClick={() => onOpenDm(customer, draft)}
        >
          <MessageSquareShare size={15} />
          Send DM on {customer.platform}
        </button>
      </div>

      <div className="quick-note-bar" onClick={(e) => e.stopPropagation()}>
        <StickyNote size={13} color="var(--ink-muted)" />
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          onBlur={async () => {
            if (note !== (customer.notes || "")) {
              await onSaveNote(customer, note);
              setNoteSaved(true);
              setTimeout(() => setNoteSaved(false), 1800);
            }
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.currentTarget.blur();
          }}
          placeholder="Add a quick note (auto-saves)..."
        />
        {noteSaved && (
          <span style={{ fontSize: 11, color: "var(--status-success)", fontWeight: 700, display: "inline-flex", alignItems: "center", gap: 3 }}>
            <Check size={11} /> Saved
          </span>
        )}
      </div>

      <div className="status-bar" onClick={(e) => e.stopPropagation()}>
        <span className={`status-tag ${customer.status}`}>
          {STATUS_BADGE_TEXT[customer.status]}
        </span>
        <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginLeft: "auto" }}>
          <button
            type="button"
            className={`status-pill ${customer.status === "call_scheduled" ? "active-call_scheduled" : ""}`}
            onClick={() => onOpenSchedule(customer)}
          >
            <CalendarPlus size={12} /> Book Call
          </button>
          <button
            type="button"
            className={`status-pill ${customer.status === "success" ? "active-success" : ""}`}
            onClick={() => onUpdateStatus(customer, "success")}
          >
            <CheckCircle2 size={12} /> Bought!
          </button>
          <button
            type="button"
            className={`status-pill ${customer.status === "rejected" ? "active-rejected" : ""}`}
            onClick={() => onUpdateStatus(customer, "rejected")}
          >
            <XCircle size={12} /> Skip
          </button>
          <button
            type="button"
            className="status-pill"
            onClick={() => onOpenDetail(customer)}
          >
            Notes
          </button>
        </div>
      </div>
    </article>
  );
};
