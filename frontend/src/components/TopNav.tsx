import React from "react";
import {
  BrainCircuit,
  Calendar,
  HelpCircle,
  LogOut,
  MessageCircleHeart,
  Package,
  Plus,
  Settings,
  Sparkles,
  Users,
} from "lucide-react";
import type { DashboardSummary } from "../types";

export type NavView = "brain" | "inbox" | "products" | "pipeline" | "calendar" | "settings";

interface TopNavProps {
  activeView: NavView;
  onSelectView: (v: NavView) => void;
  dashboard: DashboardSummary | null;
  productsCount: number;
  brandName: string;
  userEmail?: string;
  onQuickAddProduct: () => void;
  onOpenAssistant: () => void;
  onOpenTutorial: () => void;
  onSignOut?: () => void;
}

export const TopNav: React.FC<TopNavProps> = ({
  activeView,
  onSelectView,
  dashboard,
  productsCount,
  brandName,
  userEmail,
  onQuickAddProduct,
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
    <>
      <header className="top-nav">
        <div className="brand-lockup">
          <div className="brand-title">
            StrideDesk <span className="brand-dot" />
          </div>
          <span className="brand-sub hide-xs">{brandName}</span>
        </div>

        <nav className="nav-pills" aria-label="Main navigation">
          <button
            type="button"
            className={`nav-tab ${activeView === "brain" ? "active" : ""}`}
            onClick={() => onSelectView("brain")}
          >
            <BrainCircuit size={15} />
            Smart Brain
          </button>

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
            className={`nav-tab ${activeView === "products" ? "active" : ""}`}
            onClick={() => onSelectView("products")}
          >
            <Package size={15} />
            Products
            {productsCount > 0 && <span className="nav-badge">{productsCount}</span>}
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
            Calendar
            {callsCount > 0 && <span className="nav-badge">{callsCount}</span>}
          </button>
        </nav>

        <div className="top-nav-right">
          <button
            type="button"
            className="btn btn-soft btn-sm outside-add-prod-btn"
            onClick={onQuickAddProduct}
            title="Quickly add a product or service"
          >
            <Plus size={14} />
            <span className="hide-xs">Add </span>Product
          </button>

          <button type="button" className="btn btn-sm hide-xs" onClick={onOpenTutorial}>
            <HelpCircle size={14} />
            Guide
          </button>

          <button
            type="button"
            className={`btn btn-sm ${activeView === "settings" ? "btn-soft" : ""}`}
            onClick={() => onSelectView("settings")}
          >
            <Settings size={14} />
            <span className="hide-xs">Setup</span>
          </button>

          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={onOpenAssistant}
          >
            <MessageCircleHeart size={14} />
            <span className="hide-xs">Assistant</span>
          </button>

          {onSignOut && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={onSignOut}
              title={userEmail ? `Signed in as ${userEmail}` : "Sign out"}
            >
              <LogOut size={13} />
              <span className="hide-xs">Sign Out</span>
            </button>
          )}
        </div>
      </header>

      {/* Thumb-friendly Mobile Bottom Navigation Bar */}
      <nav className="mobile-bottom-nav" aria-label="Mobile navigation">
        <button
          type="button"
          className={`mobile-nav-btn ${activeView === "brain" ? "active" : ""}`}
          onClick={() => onSelectView("brain")}
        >
          <BrainCircuit size={18} />
          <span>Brain</span>
        </button>
        <button
          type="button"
          className={`mobile-nav-btn ${activeView === "inbox" ? "active" : ""}`}
          onClick={() => onSelectView("inbox")}
        >
          <Sparkles size={18} />
          <span>Today{newCount > 0 ? ` (${newCount})` : ""}</span>
        </button>
        <button
          type="button"
          className={`mobile-nav-btn ${activeView === "products" ? "active" : ""}`}
          onClick={() => onSelectView("products")}
        >
          <Package size={18} />
          <span>Products</span>
        </button>
        <button
          type="button"
          className={`mobile-nav-btn ${activeView === "pipeline" ? "active" : ""}`}
          onClick={() => onSelectView("pipeline")}
        >
          <Users size={18} />
          <span>Saved</span>
        </button>
        <button
          type="button"
          className={`mobile-nav-btn ${activeView === "calendar" ? "active" : ""}`}
          onClick={() => onSelectView("calendar")}
        >
          <Calendar size={18} />
          <span>Calls</span>
        </button>
      </nav>
    </>
  );
};
