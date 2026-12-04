export interface FormattedPostTime {
  label: string;
  exactLabel: string;
  urgencyLabel: string;
  urgencyTone: "golden" | "fresh" | "week" | "older";
  ageHours: number | null;
}

export function parseUtcIso(raw: string | null | undefined): Date | null {
  if (!raw || !raw.trim()) return null;
  let norm = raw.trim();
  // Ensure bare ISO timestamps without timezone suffix are parsed strictly as UTC, not browser local time
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(norm)) {
    norm = `${norm}Z`;
  }
  const d = new Date(norm);
  return Number.isNaN(d.getTime()) ? null : d;
}

function formatRelDuration(mins: number): string {
  if (mins < 2) return "just now";
  if (mins < 60) return `${mins}m ago`;
  if (mins < 1440) return `${Math.floor(mins / 60)}h ago`;
  const days = Math.floor(mins / 1440);
  if (days < 30) return `${days}d ago`;
  return `${Math.floor(days / 30)}mo ago`;
}

export function formatIstExact(raw: string | null | undefined): string {
  const dt = parseUtcIso(raw);
  if (!dt) return "";
  return (
    dt.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "numeric",
      month: "short",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    }) + " IST"
  );
}

export function formatPostTiming(
  postCreatedAt: string | null | undefined,
  capturedAt: string
): FormattedPostTime {
  const postDt = parseUtcIso(postCreatedAt);
  const capDt = parseUtcIso(capturedAt);

  if (postDt) {
    const mins = Math.max(0, Math.round((Date.now() - postDt.getTime()) / 60000));
    const hrs = mins / 60;
    const rel = formatRelDuration(mins);
    const exactLabel = formatIstExact(postCreatedAt);

    let urgencyLabel = "Older";
    let urgencyTone: FormattedPostTime["urgencyTone"] = "older";
    if (hrs <= 6) {
      urgencyLabel = "Strike Now (<6h)";
      urgencyTone = "golden";
    } else if (hrs <= 24) {
      urgencyLabel = "Fresh (<24h)";
      urgencyTone = "fresh";
    } else if (hrs <= 168) {
      urgencyLabel = "This Week";
      urgencyTone = "week";
    }

    return {
      label: `Posted ${rel} · ${exactLabel}`,
      exactLabel,
      urgencyLabel,
      urgencyTone,
      ageHours: hrs,
    };
  }

  const capRel = capDt ? formatRelDuration(Math.max(0, Math.round((Date.now() - capDt.getTime()) / 60000))) : "today";
  const capExact = formatIstExact(capturedAt);
  return {
    label: `Found ${capRel} (${capExact}) · Source date hidden`,
    exactLabel: capExact,
    urgencyLabel: "Date Unverified",
    urgencyTone: "week",
    ageHours: null,
  };
}
