import React from "react";

const PLATFORM_LABELS: Record<string, { label: string; color: string }> = {
  instagram: { label: "Instagram", color: "#B8326A" },
  tiktok: { label: "TikTok", color: "#1A1816" },
  x: { label: "X / Twitter", color: "#1A1816" },
  reddit: { label: "Reddit", color: "#C84B24" },
  facebook: { label: "Facebook", color: "#2557A7" },
  linkedin: { label: "LinkedIn", color: "#1E5288" },
  threads: { label: "Threads", color: "#363330" },
  bluesky: { label: "Bluesky", color: "#1D6FA5" },
  mastodon: { label: "Mastodon", color: "#5948A2" },
  lemmy: { label: "Lemmy", color: "#1D6B41" },
};

export const PlatformBadge: React.FC<{ platform: string }> = ({ platform }) => {
  const key = platform.toLowerCase();
  const meta = PLATFORM_LABELS[key] || { label: platform, color: "#58524B" };
  return (
    <span className="platform-badge">
      <span
        style={{
          width: 7,
          height: 7,
          borderRadius: "50%",
          background: meta.color,
          display: "inline-block",
        }}
      />
      {meta.label}
    </span>
  );
};
