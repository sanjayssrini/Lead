import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  CalendarPlus,
  Check,
  CheckCircle2,
  Clock,
  ExternalLink,
  MessageSquareShare,
  RefreshCw,
  SkipForward,
  StickyNote,
} from "lucide-react";
import type { Customer, CustomerStatus, DmTone } from "../types";
import { PlatformBadge } from "./PlatformBadge";

interface FocusCardProps {
  customers: Customer[];
  index: number;
  currencySymbol: string;
  onChangeIndex: (nextIndex: number) => void;
  onOpenDm: (c: Customer, draftText: string) => Promise<void>;
  onUpdateStatus: (c: Customer, status: CustomerStatus) => Promise<void>;
  onOpenSchedule: (c: Customer) => void;
  onOpenDetail: (c: Customer) => void;
  onSaveDraft: (c: Customer, draftText: string) => Promise<void>;
  onSaveNote: (c: Customer, noteText: string) => Promise<void>;
  onRegenerateDm: (c: Customer, tone: DmTone) => Promise<void>;
}

function friendlyTime(iso: string | null, fallbackIso: string): string {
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
  const exact = d.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
  return `${iso ? "Posted" : "Added"} ${rel} · ${exact}`;
}

export const FocusCard: React.FC<FocusCardProps> = ({
  customers,
  index,
  currencySymbol,
  onChangeIndex,
  onOpenDm,
  onUpdateStatus,
  onOpenSchedule,
  onOpenDetail,
  onSaveDraft,
  onSaveNote,
  onRegenerateDm,
}) => {
  const safeIdx = Math.max(0, Math.min(index, customers.length - 1));
  const customer = customers[safeIdx];
  const [draft, setDraft] = useState(customer?.drafted_dm || "");
  const [note, setNote] = useState(customer?.notes || "");
  const [noteSavedFlag, setNoteSavedFlag] = useState(false);

  useEffect(() => {
    setDraft(customer?.drafted_dm || "");
    setNote(customer?.notes || "");
    setNoteSavedFlag(false);
  }, [customer?.id, customer?.drafted_dm, customer?.notes]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase() || "";
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }
      if (e.key === "ArrowLeft" && safeIdx > 0) {
        onChangeIndex(safeIdx - 1);
      } else if (e.key === "ArrowRight" && safeIdx < customers.length - 1) {
        onChangeIndex(safeIdx + 1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [safeIdx, customers.length, onChangeIndex]);

  if (!customer) return null;

  const pct = Math.round(((safeIdx + 1) / customers.length) * 100);
  const initials = (customer.display_name || customer.username || "?").slice(0, 2).toUpperCase();

  const handleNoteCommit = async () => {
    if (note !== customer.notes) {
      await onSaveNote(customer, note);
      setNoteSavedFlag(true);
      setTimeout(() => setNoteSavedFlag(false), 2000);
    }
  };

  return (
    <div className="focus-wrap">
      <div className="focus-nav-bar">
        <div className="progress-pill">
          <span>
            Person {safeIdx + 1} of {customers.length}
          </span>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: `${pct}%` }} />
          </div>
        </div>

        <div style={{ display: "flex", gap: 6 }}>
          <button
            type="button"
            className="btn btn-sm"
            disabled={safeIdx === 0}
            onClick={() => onChangeIndex(safeIdx - 1)}
          >
            <ArrowLeft size={14} /> Back
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={safeIdx >= customers.length - 1}
            onClick={() => onChangeIndex(safeIdx + 1)}
          >
            Next <ArrowRight size={14} />
          </button>
        </div>
      </div>

      <article className="focus-card">
        <div className="lead-card-header">
          <div className="lead-identity">
            <div className="lead-avatar">
              {customer.avatar_url ? (
                <img src={customer.avatar_url} alt={customer.username} />
              ) : (
                initials
              )}
            </div>
            <div>
              <div className="lead-name">{customer.display_name || customer.username}</div>
              <div className="lead-handle">
                <PlatformBadge platform={customer.platform} />
                <span>@{customer.username}</span>
                <span>·</span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                  <Clock size={12} />
                  {friendlyTime(customer.post_created_at, customer.created_at)}
                </span>
              </div>
            </div>
          </div>

          {customer.post_url && (
            <a className="btn btn-sm" href={customer.post_url} target="_blank" rel="noreferrer">
              View Post <ExternalLink size={12} />
            </a>
          )}
        </div>

        <div className="post-quote">{customer.post_text}</div>

        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
          <span className="product-chip">
            Best fit: {customer.recommended_product} ({currencySymbol}
            {customer.deal_value.toFixed(0)})
          </span>
        </div>

        <div className="dm-box">
          <div className="dm-box-top">
            <span className="dm-box-label">Ready-to-send message (tap to edit)</span>
            <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
              {(
                [
                  { id: "friendly", label: "Friendly" },
                  { id: "punchy", label: "Short" },
                  { id: "coach", label: "Coach" },
                ] as { id: DmTone; label: string }[]
              ).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`pill-btn ${customer.dm_tone === t.id ? "active" : ""}`}
                  style={{ padding: "2px 9px", fontSize: 11.5 }}
                  onClick={() => onRegenerateDm(customer, t.id)}
                >
                  {t.label}
                </button>
              ))}
              <button
                type="button"
                className="btn btn-sm"
                style={{ padding: "3px 9px", fontSize: 11.5 }}
                onClick={() => onRegenerateDm(customer, customer.dm_tone || "friendly")}
                title="Write a fresh version"
              >
                <RefreshCw size={11} /> Fresh
              </button>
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

          <button
            type="button"
            className="btn btn-primary btn-lg"
            style={{ width: "100%" }}
            onClick={() => onOpenDm(customer, draft)}
          >
            <MessageSquareShare size={17} />
            Copy &amp; Send DM on {customer.platform}
          </button>
        </div>

        {/* Simple Auto-Saving Quick Note right on the main card */}
        <div className="quick-note-bar">
          <StickyNote size={14} color="var(--ink-muted)" />
          <input
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onBlur={handleNoteCommit}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.currentTarget.blur();
              }
            }}
            placeholder="Jot a quick note here (auto-saves)..."
          />
          {noteSavedFlag && (
            <span style={{ fontSize: 11.5, color: "var(--status-success)", fontWeight: 700, display: "inline-flex", alignItems: "center", gap: 3 }}>
              <Check size={12} /> Saved
            </span>
          )}
        </div>

        <div className="status-bar">
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="status-pill"
              onClick={() => onOpenSchedule(customer)}
            >
              <CalendarPlus size={13} /> Book a Call
            </button>
            <button
              type="button"
              className="status-pill"
              onClick={() => onUpdateStatus(customer, "success")}
            >
              <CheckCircle2 size={13} color="var(--status-success)" /> They Bought!
            </button>
            <button
              type="button"
              className="status-pill"
              onClick={() => onUpdateStatus(customer, "rejected")}
            >
              <SkipForward size={13} /> Skip
            </button>
          </div>

          <button
            type="button"
            style={{
              border: "none",
              background: "transparent",
              color: "var(--ink-muted)",
              fontSize: 12.5,
              fontWeight: 600,
              cursor: "pointer",
              textDecoration: "underline",
            }}
            onClick={() => onOpenDetail(customer)}
          >
            Full profile &amp; phone
          </button>
        </div>
      </article>
    </div>
  );
};
