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
          <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 20 }}>
            Clear or Reset Scout Inbox
          </h2>
          <button className="btn btn-sm" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        <p style={{ color: "var(--ink-secondary)", marginTop: 0, fontSize: 13.5 }}>
          You currently have <strong>{inboxCount}</strong> uncontacted leads in Scout Inbox. Your Pipeline customers (DM Sent, Call Booked, Won, Passed) are always kept safe.
        </p>

        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <button
            type="button"
            className="btn"
            style={{ justifyContent: "flex-start", padding: "12px 14px", textAlign: "left" }}
            disabled={busy}
            onClick={() => run("clear_inbox")}
          >
            <Trash2 size={16} color="var(--accent)" />
            <div>
              <div style={{ fontWeight: 700 }}>Clear Inbox Cards Only</div>
              <div style={{ fontSize: 12, color: "var(--ink-secondary)", fontWeight: 400 }}>
                Deletes current Fresh Leads in Inbox, while keeping them locked in Dedupe Ledger so they won&apos;t be scraped again.
              </div>
            </div>
          </button>

          <button
            type="button"
            className="btn"
            style={{
              justifyContent: "flex-start",
              padding: "12px 14px",
              textAlign: "left",
              borderColor: "#E4B4B4",
            }}
            disabled={busy}
            onClick={() => run("full_reset")}
          >
            <RotateCcw size={16} color="#9B2C2C" />
            <div>
              <div style={{ fontWeight: 700, color: "#9B2C2C" }}>
                Full Reset (Clear Inbox + Reset Dedupe &amp; Cursors)
              </div>
              <div style={{ fontSize: 12, color: "var(--ink-secondary)", fontWeight: 400 }}>
                Deletes Inbox cards AND resets unused dedupe history &amp; pagination so Scout starts fresh (active Pipeline customers stay protected).
              </div>
            </div>
          </button>
        </div>
      </div>
    </div>
  );
};
