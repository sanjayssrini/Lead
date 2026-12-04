import React from "react";
import {
  ArrowRight,
  BrainCircuit,
  CalendarCheck,
  Clock,
  Flame,
  MapPin,
  MessageSquareShare,
  Play,
  RefreshCw,
} from "lucide-react";
import type { Customer, SmartBrainData } from "../types";
import { formatPostTiming } from "../utils/time";
import { PlatformBadge } from "./PlatformBadge";

interface SmartBrainViewProps {
  brain: SmartBrainData | null;
  scouting: boolean;
  onFindLeadsNow: () => void;
  onOpenLead: (c: Customer) => void;
  onSendDm: (c: Customer, text: string) => void;
  onSendFollowup: (c: Customer) => Promise<void>;
  onFilterState: (stateName: string) => void;
}

export const SmartBrainView: React.FC<SmartBrainViewProps> = ({
  brain,
  scouting,
  onFindLeadsNow,
  onOpenLead,
  onSendDm,
  onSendFollowup,
  onFilterState,
}) => {
  const counts = brain?.summary_counts;
  const curr = counts?.currency_symbol || "₹";
  const states = ["Tamil Nadu", "Karnataka", "Kerala", "Andhra Pradesh"];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="desk-header">
        <div>
          <h1>Smart Brain Morning Briefing</h1>
          <p>
            Your automatic daily coach—ranks hot South India buyers by urgency decay, tracks 48h follow-ups, and flags Day-21 shake refills!
          </p>
        </div>
        <div className="desk-actions">
          <button type="button" className="btn btn-primary" onClick={onFindLeadsNow} disabled={scouting}>
            <Play size={14} /> {scouting ? "Searching South India..." : "Find 10 New People"}
          </button>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="cards-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))" }}>
        <div className="panel" style={{ padding: 15 }}>
          <div style={{ fontSize: 12, color: "var(--ink-muted)", fontWeight: 700 }}>STRIKE NOW (NEW)</div>
          <div style={{ fontSize: 28, fontWeight: 800, fontFamily: "var(--font-serif)", color: "var(--accent)" }}>
            {counts?.fresh_to_dm ?? 0}
          </div>
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>Fresh buyers waiting DM</div>
        </div>
        <div className="panel" style={{ padding: 15 }}>
          <div style={{ fontSize: 12, color: "var(--ink-muted)", fontWeight: 700 }}>FOLLOW-UPS DUE</div>
          <div style={{ fontSize: 28, fontWeight: 800, fontFamily: "var(--font-serif)", color: "var(--status-pending)" }}>
            {counts?.followup_due ?? 0}
          </div>
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>48h–72h nudge timer hit</div>
        </div>
        <div className="panel" style={{ padding: 15 }}>
          <div style={{ fontSize: 12, color: "var(--ink-muted)", fontWeight: 700 }}>DAY-21 REFILLS</div>
          <div style={{ fontSize: 28, fontWeight: 800, fontFamily: "var(--font-serif)", color: "var(--status-call)" }}>
            {counts?.reorder_due ?? 0}
          </div>
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>Repeat shake opportunities</div>
        </div>
        <div className="panel" style={{ padding: 15 }}>
          <div style={{ fontSize: 12, color: "var(--ink-muted)", fontWeight: 700 }}>SALES WON</div>
          <div style={{ fontSize: 28, fontWeight: 800, fontFamily: "var(--font-serif)", color: "var(--status-success)" }}>
            {curr}{Number(counts?.closed_revenue || 0).toFixed(0)}
          </div>
          <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{counts?.upcoming_calls ?? 0} call(s) booked</div>
        </div>
      </div>

      {/* South India State Spotlight & Morning Action Plan */}
      <div className="form-grid" style={{ alignItems: "start" }}>
        <div className="panel">
          <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <BrainCircuit size={18} color="var(--accent)" /> Today&apos;s Automatic Action Plan
          </h2>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
            {(brain?.today_gameplan || []).map((step, i) => (
              <div
                key={i}
                style={{
                  padding: "10px 12px",
                  borderRadius: 10,
                  background: "var(--bg-canvas)",
                  border: "1px solid var(--border)",
                  display: "flex",
                  alignItems: "center",
                  gap: 9,
                  fontSize: 13.5,
                  fontWeight: 600,
                }}
              >
                <span className="nav-badge" style={{ marginLeft: 0 }}>{i + 1}</span>
                <span>{step}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <MapPin size={18} color="var(--accent)" /> South India State Radar
          </h2>
          <p style={{ margin: "4px 0 12px", fontSize: 13, color: "var(--ink-secondary)" }}>
            Tap a state to view leads in Tamil Nadu, Karnataka, Kerala, or Andhra Pradesh:
          </p>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            {states.map((st) => (
              <button
                key={st}
                type="button"
                className="btn"
                style={{ justifyContent: "space-between", padding: "10px 12px" }}
                onClick={() => onFilterState(st)}
              >
                <span>{st}</span>
                <span className="nav-badge">{brain?.state_counts?.[st] ?? 0}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Hot Golden Window Leads */}
      <div className="panel">
        <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Flame size={18} color="var(--accent)" /> Top Priority Leads to Message Right Now
        </h2>
        {(brain?.golden_window_leads || []).length === 0 ? (
          <p style={{ margin: "10px 0 0", color: "var(--ink-secondary)" }}>
            Inbox clear! Click <strong>Find 10 New People</strong> above to scan Tamil Nadu, Karnataka, Kerala &amp; Andhra Pradesh.
          </p>
        ) : (
          <div className="cards-grid" style={{ marginTop: 12 }}>
            {(brain?.golden_window_leads || []).map((c) => {
              const t = formatPostTiming(c.post_created_at, c.created_at);
              return (
                <article key={c.id} className="lead-card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                      <PlatformBadge platform={c.platform} />
                      <strong>{c.display_name || c.username}</strong>
                      {(c.region_city || c.region_state) && (
                        <span className="badge-state">
                          <MapPin size={11} /> {c.region_city || c.region_state}
                        </span>
                      )}
                    </div>
                    <span className={`intent-pill ${c.intent_score >= 70 ? "intent-hot" : "intent-warm"}`}>
                      {c.intent_score}%
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--ink-muted)", display: "flex", alignItems: "center", gap: 5 }}>
                    <Clock size={12} /> {t.label}
                  </div>
                  <div className="post-quote">{c.post_text}</div>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 6, flexWrap: "wrap" }}>
                    <span className="product-chip">{c.bundle_suggestion || c.recommended_product}</span>
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => onSendDm(c, c.drafted_dm)}
                    >
                      <MessageSquareShare size={13} /> Copy &amp; Send DM
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => onOpenLead(c)}>
                      Details <ArrowRight size={12} />
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Follow-ups Due & Day-21 Refills */}
      {(brain?.followup_due_leads?.length || 0) > 0 && (
        <div className="panel">
          <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <RefreshCw size={17} color="var(--status-pending)" /> 48h Follow-Ups Due Today
          </h2>
          <div className="cards-grid" style={{ marginTop: 12 }}>
            {(brain?.followup_due_leads || []).map((c) => (
              <article key={c.id} className="lead-card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>@{c.username} · {c.region_city || c.region_state || c.platform}</strong>
                  <span className="status-tag pending">Stage {Math.max(1, c.followup_stage)}</span>
                </div>
                <div className="post-quote">{c.post_text}</div>
                <div style={{ display: "flex", gap: 6 }}>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={async () => {
                      await onSendFollowup(c);
                    }}
                  >
                    <MessageSquareShare size={13} /> Send Nudge &amp; Advance Stage
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => onOpenLead(c)}>
                    Open
                  </button>
                </div>
              </article>
            ))}
          </div>
        </div>
      )}

      {(brain?.reorder_due_leads?.length || 0) > 0 && (
        <div className="panel">
          <h2 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <CalendarCheck size={17} color="var(--status-call)" /> Day-21 Herbalife Shake Refills Approaching
          </h2>
          <div className="cards-grid" style={{ marginTop: 12 }}>
            {(brain?.reorder_due_leads || []).map((c) => (
              <article key={c.id} className="lead-card">
                <strong>{c.display_name || c.username} · {c.recommended_product}</strong>
                <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
                  Bought earlier — time to check 21-day results &amp; offer next month&apos;s refill pack!
                </div>
                <button
                  type="button"
                  className="btn btn-soft btn-sm"
                  onClick={() =>
                    onSendDm(
                      c,
                      `Hey ${c.display_name || c.username}! Checking in on your 21-day progress with ${c.recommended_product}—how are energy & digestion feeling so far? Ready to plan your next month refill?`
                    )
                  }
                >
                  <MessageSquareShare size={13} /> Send Refill Check-In
                </button>
              </article>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
