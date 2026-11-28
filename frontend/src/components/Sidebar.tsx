import React from "react";
import {
  Calendar,
  Database,
  Inbox,
  Layers,
  Package,
  Radar,
} from "lucide-react";
import type { DashboardSummary } from "../types";

export type NavView = "inbox" | "pipeline" | "calendar" | "scout" | "settings";

interface SidebarProps {
  activeView: NavView;
  onSelectView: (v: NavView) => void;
  dashboard: DashboardSummary | null;
  brandName: string;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeView,
  onSelectView,
  dashboard,
  brandName,
}) => {
  const counts = dashboard?.counts_by_status || {};
  const newCount = counts.new || 0;
  const pipelineCount =
    (counts.pending || 0) +
    (counts.call_scheduled || 0) +
    (counts.success || 0) +
    (counts.rejected || 0);
  const callsCount = dashboard?.upcoming_calls_count || 0;

  return (
    <aside className="sidebar">
      <div className="brand-lockup">
        <div className="brand-mark">
          <span className="brand-title">StrideDesk</span>
          <span className="brand-dot" />
        </div>
        <div className="brand-sub">{brandName}</div>
      </div>

      <div className="nav-group">
        <div className="nav-label">Desk</div>
        <button
          className={`nav-item ${activeView === "inbox" ? "active" : ""}`}
          onClick={() => onSelectView("inbox")}
        >
          <span className="nav-item-left">
            <Inbox size={16} />
            Scout Inbox
          </span>
          <span className="nav-count">{newCount}</span>
        </button>

        <button
          className={`nav-item ${activeView === "pipeline" ? "active" : ""}`}
          onClick={() => onSelectView("pipeline")}
        >
          <span className="nav-item-left">
            <Layers size={16} />
            Pipeline CRM
          </span>
          <span className="nav-count">{pipelineCount}</span>
        </button>

        <button
          className={`nav-item ${activeView === "calendar" ? "active" : ""}`}
          onClick={() => onSelectView("calendar")}
        >
          <span className="nav-item-left">
            <Calendar size={16} />
            Calls Calendar
          </span>
          <span className="nav-count">{callsCount}</span>
        </button>
      </div>

      <div className="nav-group">
        <div className="nav-label">Discovery</div>
        <button
          className={`nav-item ${activeView === "scout" ? "active" : ""}`}
          onClick={() => onSelectView("scout")}
        >
          <span className="nav-item-left">
            <Radar size={16} />
            Scout &amp; Dedupe
          </span>
        </button>

        <button
          className={`nav-item ${activeView === "settings" ? "active" : ""}`}
          onClick={() => onSelectView("settings")}
        >
          <span className="nav-item-left">
            <Package size={16} />
            Products &amp; Setup
          </span>
        </button>
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-footer-title">
          <span className="db-pulse" />
          <Database size={13} />
          SQLite Ledger Active
        </div>
        <div className="sidebar-footer-meta">
          {dashboard?.total_customers ?? 0} customers stored
          <br />
          {dashboard?.seen_posts_count ?? 0} posts · {dashboard?.seen_users_count ?? 0} users locked
        </div>
      </div>
    </aside>
  );
};
