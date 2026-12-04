import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  CalendarPlus,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  MapPin,
  MessageSquareShare,
  RefreshCw,
  ShieldAlert,
  SkipForward,
  Sparkles,
  StickyNote,
} from "lucide-react";
import { api } from "../api";
import type { Customer, CustomerStatus, DmTone } from "../types";
import { formatPostTiming } from "../utils/time";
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
  const [warmupCopied, setWarmupCopied] = useState(false);
  const [showObjectionBox, setShowObjectionBox] = useState(false);
  const [objectionInput, setObjectionInput] = useState("");
  const [objectionResult, setObjectionResult] = useState<{
    detected_objection: string;
    strategy: string;
    suggested_reply: string;
  } | null>(null);
  const [busyObj, setBusyObj] = useState(false);

  useEffect(() => {
    setDraft(customer?.drafted_dm || "");
    setNote(customer?.notes || "");
    setNoteSavedFlag(false);
    setWarmupCopied(false);
    setShowObjectionBox(false);
    setObjectionInput("");
    setObjectionResult(null);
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
  const timing = formatPostTiming(customer.post_created_at, customer.created_at);

  const handleNoteCommit = async () => {
    if (note !== customer.notes) {
      await onSaveNote(customer, note);
      setNoteSavedFlag(true);
      setTimeout(() => setNoteSavedFlag(false), 2000);
    }
  };

  const handleCopyWarmup = async () => {
    if (!customer.warmup_comment) return;
    await navigator.clipboard?.writeText(customer.warmup_comment).catch(() => {});
    setWarmupCopied(true);
    setTimeout(() => setWarmupCopied(false), 2000);
  };

  const handleSolveObjection = async (preset?: string) => {
    const text = (preset ?? objectionInput).trim();
    if (!text) return;
    setObjectionInput(text);
    setBusyObj(true);
    try {
      const res = await api.getObjectionReply(customer.id, text, (customer.dm_tone as DmTone) || "friendly");
      setObjectionResult(res);
    } finally {
      setBusyObj(false);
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
              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <div className="lead-name">{customer.display_name || customer.username}</div>
                {(customer.region_city || customer.region_state) && (
                  <span className="badge-state">
                    <MapPin size={11} />
                    {customer.region_city ? `${customer.region_city}, ` : ""}
                    {customer.region_state}
                  </span>
                )}
                <span className={`urgency-chip urgency-${timing.urgencyTone}`}>
                  {timing.urgencyLabel}
                </span>
              </div>
              <div className="lead-handle">
                <PlatformBadge platform={customer.platform} />
                <span>@{customer.username}</span>
                <span>·</span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                  <Clock size={12} />
                  {timing.label}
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

        {/* Why StrideDesk matched + Smart Herbalife Combo */}
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
            <span className="product-chip">
              Best Herbalife match: {customer.recommended_product} ({currencySymbol}
              {customer.deal_value.toFixed(0)})
            </span>
            {customer.bundle_suggestion && customer.bundle_suggestion !== customer.recommended_product && (
              <span className="bundle-chip">
                <Sparkles size={12} /> Combo: {customer.bundle_suggestion} ({currencySymbol}
                {Number(customer.bundle_value || customer.deal_value).toFixed(0)})
              </span>
            )}
          </div>

          {customer.why_reasons?.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 5 }}>
              {customer.why_reasons.map((reason, idx) => (
                <span key={idx} className="why-pill">
                  {reason}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Step 1 Warmup Comment Hook */}
        {customer.warmup_comment && (
          <div className="warmup-box">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 4 }}>
              <span style={{ fontSize: 11.5, fontWeight: 700, color: "var(--status-call)" }}>
                Step 1 (Optional Warmup): Non-salesy reply under their post
              </span>
              <button type="button" className="btn btn-sm" style={{ padding: "3px 9px", fontSize: 11 }} onClick={handleCopyWarmup}>
                {warmupCopied ? <Check size={11} /> : <Copy size={11} />}
                {warmupCopied ? "Copied!" : "Copy Comment"}
              </button>
            </div>
            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>{customer.warmup_comment}</div>
          </div>
        )}

        {/* Step 2 Tailored DM Box */}
        <div className="dm-box">
          <div className="dm-box-top">
            <span className="dm-box-label">Step 2: Ready-to-send DM (tap to edit)</span>
            <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
              {(
                [
                  { id: "friendly", label: "Friendly" },
                  { id: "punchy", label: "Short" },
                  { id: "coach", label: "Coach" },
                  { id: "regional", label: "Local Warmth" },
                ] as { id: DmTone; label: string }[]
              ).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`pill-btn ${customer.dm_tone === t.id ? "active" : ""}`}
                  style={{ padding: "3px 9px", fontSize: 11.5 }}
                  onClick={() => onRegenerateDm(customer, t.id)}
                >
                  {t.label}
                </button>
              ))}
              <button
                type="button"
                className="btn btn-sm"
                style={{ padding: "3px 9px", fontSize: 11.5 }}
                onClick={() => onRegenerateDm(customer, (customer.dm_tone as DmTone) || "friendly")}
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

        {/* Objection Reply Buster Toggle */}
        <div>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setShowObjectionBox((s) => !s)}
          >
            <ShieldAlert size={13} color="var(--accent)" />
            {showObjectionBox ? "Hide Objection Coach" : "Customer Hesitating? Open Objection Coach"}
          </button>

          {showObjectionBox && (
            <div className="warmup-box" style={{ marginTop: 8, background: "var(--bg-canvas)" }}>
              <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>
                Tap what they asked or paste their reply:
              </div>
              <div style={{ display: "flex", gap: 5, flexWrap: "wrap", marginBottom: 8 }}>
                {[
                  "Too expensive for budget",
                  "Is Herbalife safe? Side effects?",
                  "Let me ask my doctor",
                  "I have no time for shakes",
                ].map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="pill-btn"
                    style={{ fontSize: 11, padding: "3px 9px" }}
                    onClick={() => handleSolveObjection(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
              <div style={{ display: "flex", gap: 6 }}>
                <input
                  style={{
                    flex: 1,
                    padding: "7px 11px",
                    borderRadius: 9,
                    border: "1px solid var(--border-strong)",
                    background: "#fff",
                  }}
                  value={objectionInput}
                  onChange={(e) => setObjectionInput(e.target.value)}
                  placeholder="Paste what customer said..."
                />
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => handleSolveObjection()}
                  disabled={busyObj}
                >
                  {busyObj ? "..." : "Draft Reply"}
                </button>
              </div>
              {objectionResult && (
                <div style={{ marginTop: 8, padding: 10, borderRadius: 9, background: "#fff", border: "1px solid var(--border)" }}>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: "var(--accent)", marginBottom: 4 }}>
                    {objectionResult.detected_objection} · {objectionResult.strategy}
                  </div>
                  <div style={{ fontSize: 12.5, marginBottom: 6 }}>{objectionResult.suggested_reply}</div>
                  <button
                    type="button"
                    className="btn btn-soft btn-sm"
                    onClick={() => {
                      navigator.clipboard?.writeText(objectionResult.suggested_reply).catch(() => {});
                      setDraft(objectionResult.suggested_reply);
                    }}
                  >
                    <Copy size={12} /> Copy &amp; Use as Reply
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Simple Auto-Saving Quick Note */}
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
            <button type="button" className="status-pill" onClick={() => onOpenSchedule(customer)}>
              <CalendarPlus size={13} /> Book a Call
            </button>
            <button type="button" className="status-pill" onClick={() => onUpdateStatus(customer, "success")}>
              <CheckCircle2 size={13} color="var(--status-success)" /> They Bought!
            </button>
            <button type="button" className="status-pill" onClick={() => onUpdateStatus(customer, "rejected")}>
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
