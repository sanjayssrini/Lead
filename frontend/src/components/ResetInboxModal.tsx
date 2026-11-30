import React, { useState } from "react";
import { RotateCcw, Trash2, X } from "lucide-react";

interface ResetInboxModalProps {
  inboxCount: number;
  onClose: () => void;
  onConfirm: (mode: "clear_inbox" | "full_reset") => Promise<void>;
}

export const ResetInboxModal: React.FC<ResetInboxModalProps> = ({
  inboxCount,
  onClose,
  onConfirm,
}) => {
  const [busy, setBusy] = useState(false);

  const run = async (mode: "clear_inbox" | "full_reset") => {
    setBusy(true);
    try {
      await onConfirm(mode);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 21 }}>
            Clear Today&apos;s List?
          </h2>
          <button className="btn btn-sm" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        <p style={{ color: "var(--ink-secondary)", marginTop: 0, fontSize: 13.5 }}>
          You have <strong>{inboxCount}</strong> people waiting to be messaged. Don&apos;t worry—anyone you already messaged, booked, or sold to stays safely saved in <strong>Saved People</strong>.
        </p>

        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <button
            type="button"
            className="btn"
            style={{ justifyContent: "flex-start", padding: "13px 15px", textAlign: "left", borderRadius: 12 }}
            disabled={busy}
            onClick={() => run("clear_inbox")}
          >
            <Trash2 size={17} color="var(--accent)" />
            <div>
              <div style={{ fontWeight: 700 }}>Clear list &amp; find brand new people next time</div>
              <div style={{ fontSize: 12, color: "var(--ink-secondary)", fontWeight: 400 }}>
                Removes these {inboxCount} cards and remembers them so they never show up again.
              </div>
            </div>
          </button>

          <button
            type="button"
            className="btn"
            style={{
              justifyContent: "flex-start",
              padding: "13px 15px",
              textAlign: "left",
              borderRadius: 12,
              borderColor: "#E4B4B4",
            }}
            disabled={busy}
            onClick={() => run("full_reset")}
          >
            <RotateCcw size={17} color="#9B2C2C" />
            <div>
              <div style={{ fontWeight: 700, color: "#9B2C2C" }}>
                Start completely fresh (allow seeing these posts again)
              </div>
              <div style={{ fontSize: 12, color: "var(--ink-secondary)", fontWeight: 400 }}>
                Clears these {inboxCount} cards and resets your search memory for a fresh start.
              </div>
            </div>
          </button>
        </div>
      </div>
    </div>
  );
};
