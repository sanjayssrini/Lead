import React, { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, ArrowRight, Play, Sparkles, X } from "lucide-react";

export interface SpotlightStep {
  selector: string;
  badge: string;
  title: string;
  description: string;
}

const STEPS: SpotlightStep[] = [
  {
    selector: '[data-tour="geo-bar"]',
    badge: "Step 1 of 4 · Region & Freshness",
    title: "Lock onto South India & Fresh Posts",
    description:
      "Toggle Tamil Nadu, Karnataka, Kerala, or Andhra Pradesh here, and choose how recent posts should be (e.g. Last 14 days).",
  },
  {
    selector: '[data-tour="apps-bar"]',
    badge: "Step 2 of 4 · 6 Platforms",
    title: "Choose which social apps to scan",
    description:
      "StrideDesk searches Reddit, Instagram, X, Threads, Facebook & Quora simultaneously using the 3+ products you just added.",
  },
  {
    selector: '[data-tour="topic-area"]',
    badge: "Step 3 of 4 · Goals & Keywords",
    title: "Tap goals or type any keyword",
    description:
      "Select topic presets or type any product name, symptom, or city (like Coimbatore or Kochi) to focus your search.",
  },
  {
    selector: '[data-tour="find-btn"]',
    badge: "Step 4 of 4 · Live Discovery",
    title: "Click here to find 10 buyers!",
    description:
      "Tap \"Find 10 People Looking to Buy\" anytime—StrideDesk deduplicates everyone automatically so you never see repeats.",
  },
];

interface SpotlightTourProps {
  onClose: () => void;
  onLaunchSearch: () => void;
}

interface RectBox {
  top: number;
  left: number;
  width: number;
  height: number;
}

export const SpotlightTour: React.FC<SpotlightTourProps> = ({ onClose, onLaunchSearch }) => {
  const [stepIdx, setStepIdx] = useState(0);
  const [rect, setRect] = useState<RectBox | null>(null);
  const [vp, setVp] = useState({ w: window.innerWidth, h: window.innerHeight });

  const current = STEPS[stepIdx];

  const measure = useCallback(() => {
    setVp({ w: window.innerWidth, h: window.innerHeight });
    const el = document.querySelector(current.selector) as HTMLElement | null;
    if (!el) {
      setRect(null);
      return;
    }
    const r = el.getBoundingClientRect();
    const pad = 8;
    setRect({
      top: Math.max(8, r.top - pad),
      left: Math.max(8, r.left - pad),
      width: Math.min(window.innerWidth - 16, r.width + pad * 2),
      height: r.height + pad * 2,
    });
  }, [current.selector]);

  useEffect(() => {
    const el = document.querySelector(current.selector) as HTMLElement | null;
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    const t1 = setTimeout(measure, 120);
    const t2 = setTimeout(measure, 360);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [current.selector, measure]);

  const cardWidth = Math.min(360, vp.w - 24);
  const showBelow = rect ? rect.top + rect.height + 210 < vp.h : true;
  const cardTop = rect
    ? showBelow
      ? rect.top + rect.height + 14
      : Math.max(12, rect.top - 205)
    : Math.max(24, vp.h / 2 - 100);
  const cardLeft = rect
    ? Math.max(12, Math.min(vp.w - cardWidth - 12, rect.left + rect.width / 2 - cardWidth / 2))
    : Math.max(12, vp.w / 2 - cardWidth / 2);

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 1200,
        pointerEvents: "auto",
      }}
    >
      {/* Click-blocker backdrop when element isn't measured yet */}
      {!rect && (
        <div
          onClick={onClose}
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(24, 24, 27, 0.58)",
          }}
        />
      )}

      {/* Animated Spotlight Cutout Ring */}
      {rect && (
        <motion.div
          animate={{
            top: rect.top,
            left: rect.left,
            width: rect.width,
            height: rect.height,
          }}
          transition={{ type: "spring", stiffness: 260, damping: 28 }}
          style={{
            position: "fixed",
            borderRadius: 14,
            border: "2.5px solid var(--accent)",
            boxShadow: "0 0 0 9999px rgba(24, 24, 27, 0.58), 0 0 24px rgba(217, 93, 57, 0.45)",
            pointerEvents: "none",
          }}
        />
      )}

      {/* Floating Tooltip Card anchored near the spotlighted element */}
      <AnimatePresence mode="wait">
        <motion.div
          key={current.selector}
          initial={{ opacity: 0, y: 8, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -6, scale: 0.97 }}
          transition={{ duration: 0.22 }}
          style={{
            position: "fixed",
            top: cardTop,
            left: cardLeft,
            width: cardWidth,
            background: "var(--bg-surface)",
            border: "1px solid var(--border)",
            borderRadius: 16,
            padding: "16px 16px 14px",
            boxShadow: "0 20px 50px rgba(24, 24, 27, 0.25)",
            display: "flex",
            flexDirection: "column",
            gap: 10,
            zIndex: 1205,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <span
              style={{
                fontSize: 11,
                fontWeight: 700,
                color: "var(--accent)",
                background: "var(--accent-soft)",
                padding: "3px 9px",
                borderRadius: 999,
                display: "inline-flex",
                alignItems: "center",
                gap: 4,
              }}
            >
              <Sparkles size={11} /> {current.badge}
            </span>
            <button
              type="button"
              onClick={onClose}
              aria-label="Skip spotlight tour"
              style={{
                border: "none",
                background: "transparent",
                color: "var(--ink-muted)",
                cursor: "pointer",
                padding: 2,
              }}
            >
              <X size={16} />
            </button>
          </div>

          <div>
            <h3 style={{ fontFamily: "var(--font-serif)", fontSize: 18, margin: "0 0 4px" }}>
              {current.title}
            </h3>
            <p style={{ margin: 0, fontSize: 13, color: "var(--ink-secondary)", lineHeight: 1.5 }}>
              {current.description}
            </p>
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginTop: 2 }}>
            <div style={{ display: "flex", gap: 5 }}>
              {STEPS.map((st, idx) => (
                <span
                  key={st.selector}
                  style={{
                    width: idx === stepIdx ? 18 : 6,
                    height: 6,
                    borderRadius: 999,
                    background: idx === stepIdx ? "var(--accent)" : "var(--border-strong)",
                    transition: "all 0.2s ease",
                  }}
                />
              ))}
            </div>

            <div style={{ display: "flex", gap: 6 }}>
              {stepIdx > 0 && (
                <button type="button" className="btn btn-sm" onClick={() => setStepIdx((i) => i - 1)}>
                  <ArrowLeft size={13} /> Back
                </button>
              )}
              {stepIdx < STEPS.length - 1 ? (
                <button type="button" className="btn btn-primary btn-sm" onClick={() => setStepIdx((i) => i + 1)}>
                  Next <ArrowRight size={13} />
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => {
                    onClose();
                    onLaunchSearch();
                  }}
                >
                  <Play size={13} /> Run First Search!
                </button>
              )}
            </div>
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
};
