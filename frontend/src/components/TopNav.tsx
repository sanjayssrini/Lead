import React from "react";
import { Calendar, HelpCircle, LogOut, MessageCircleHeart, Settings, Sparkles, Users } from "lucide-react";
import type { DashboardSummary } from "../types";

export type NavView = "inbox" | "pipeline" | "calendar" | "settings";

interface TopNavProps {
  activeView: NavView;
  onSelectView: (v: NavView) => void;
  dashboard: DashboardSummary | null;
  brandName: string;
  userEmail?: string;
  onOpenAssistant: () => void;
  onOpenTutorial: () => void;
  onSignOut?: () => void;
}

export const TopNav: React.FC<TopNavProps> = ({
  activeView,
  onSelectView,
  dashboard,
  brandName,
  userEmail,
  onOpenAssistant,
  onOpenTutorial,
  onSignOut,
}) => {
  const counts = dashboard?.counts_by_status || {};
  const newCount = counts.new || 0;
  const savedCount =
    (counts.pending || 0) +
    (counts.call_scheduled || 0) +
    (counts.success || 0);
  const callsCount = dashboard?.upcoming_calls_count || 0;

  return (
    <header className="top-nav">
      <div className="brand-lockup">
        <div className="brand-title">
          StrideDesk <span className="brand-dot" />
        </div>
        <span className="brand-sub">{brandName}</span>
      </div>

      <nav className="nav-pills" aria-label="Main navigation">
        <button
          type="button"
          className={`nav-tab ${activeView === "inbox" ? "active" : ""}`}
          onClick={() => onSelectView("inbox")}
        >
          <Sparkles size={15} />
          Today&apos;s Customers
          {newCount > 0 && <span className="nav-badge">{newCount}</span>}
        </button>

        <button
          type="button"
          className={`nav-tab ${activeView === "pipeline" ? "active" : ""}`}
          onClick={() => onSelectView("pipeline")}
        >
          <Users size={15} />
          Saved People
          {savedCount > 0 && <span className="nav-badge">{savedCount}</span>}
        </button>

        <button
          type="button"
          className={`nav-tab ${activeView === "calendar" ? "active" : ""}`}
          onClick={() => onSelectView("calendar")}
        >
          <Calendar size={15} />
          My Calendar
          {callsCount > 0 && <span className="nav-badge">{callsCount}</span>}
        </button>
      </nav>

      <div className="top-nav-right">
        <button type="button" className="btn btn-sm" onClick={onOpenTutorial}>
          <HelpCircle size={14} />
          How It Works
        </button>

        <button
          type="button"
          className={`btn btn-sm ${activeView === "settings" ? "btn-soft" : ""}`}
          onClick={() => onSelectView("settings")}
        >
          <Settings size={14} />
          My Shop
        </button>

        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={onOpenAssistant}
        >
          <MessageCircleHeart size={14} />
          Ask Assistant
        </button>

        {onSignOut && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={onSignOut}
            title={userEmail ? `Signed in as ${userEmail}` : "Sign out"}
          >
            <LogOut size={13} />
            Sign Out
          </button>
        )}
      </div>
    </header>
  );
};
