import React, { useEffect, useState } from "react";
import { Check, Radar } from "lucide-react";

interface SearchProgressCardProps {
  platforms: string[];
}

const LABELS: Record<string, string> = {
  reddit: "Reddit",
  instagram: "Instagram",
  x: "X (Twitter)",
  threads: "Threads",
  facebook: "Facebook",
  quora: "Quora",
};

const STEPS = [
  "Scanning Tamil Nadu, Karnataka, Kerala & Andhra Pradesh...",
  "Filtering out stale posts, brand ads & global noise...",
  "Matching people to your products & services...",
  "Drafting local warmups & tailored DMs...",
];

export const SearchProgressCard: React.FC<SearchProgressCardProps> = ({ platforms }) => {
  const [stepIdx, setStepIdx] = useState(0);
  const [doneCount, setDoneCount] = useState(0);

  useEffect(() => {
    const t1 = setInterval(() => {
      setStepIdx((prev) => (prev + 1) % STEPS.length);
    }, 1500);
    const t2 = setInterval(() => {
      setDoneCount((prev) => (prev < platforms.length ? prev + 1 : prev));
    }, 950);
    return () => {
      clearInterval(t1);
      clearInterval(t2);
    };
  }, [platforms.length]);

  return (
    <div className="welcome-card search-anim-card">
      <div className="radar-ring-wrap">
        <div className="radar-pulse" />
        <div className="radar-core">
          <Radar size={28} color="#ffffff" />
        </div>
      </div>

      <h2 style={{ marginTop: 4 }}>Finding real people looking to buy...</h2>
      <p style={{ fontSize: 14, color: "var(--accent)", fontWeight: 600 }}>
        {STEPS[stepIdx]}
      </p>

      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 8, marginTop: 6 }}>
        {platforms.map((p, idx) => {
          const checked = idx < doneCount;
          return (
            <span
              key={p}
              className={`pill-btn ${checked ? "active" : ""}`}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 6,
                cursor: "default",
                transition: "all 0.25s ease",
              }}
            >
              {checked ? <Check size={13} /> : <span className="dot-spin" />}
              {LABELS[p] || p}
            </span>
          );
        })}
      </div>
    </div>
  );
};
