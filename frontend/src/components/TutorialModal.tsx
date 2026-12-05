import React, { useState } from "react";
import {
  ArrowRight,
  CalendarCheck,
  Check,
  CheckCircle2,
  MessageSquareShare,
  Sparkles,
  X,
} from "lucide-react";

interface TutorialModalProps {
  onClose: () => void;
  onStartRealSearch: () => void;
}

export const TutorialModal: React.FC<TutorialModalProps> = ({
  onClose,
  onStartRealSearch,
}) => {
  const [step, setStep] = useState(0);

  // Interactive Practice State
  const [practiceApps, setPracticeApps] = useState<string[]>(["Reddit", "Instagram", "X"]);
  const [practiceDmSent, setPracticeDmSent] = useState(false);
  const [practiceNote, setPracticeNote] = useState("");
  const [practiceOutcome, setPracticeOutcome] = useState<"" | "call" | "bought">("");

  const togglePracticeApp = (app: string) => {
    setPracticeApps((prev) =>
      prev.includes(app) ? (prev.length > 1 ? prev.filter((x) => x !== app) : prev) : [...prev, app]
    );
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <span
            style={{
              fontSize: 12,
              fontWeight: 700,
              color: "var(--accent)",
              background: "var(--accent-soft)",
              padding: "4px 11px",
              borderRadius: 999,
            }}
          >
            Interactive Practice Guide · Step {step + 1} of 3
          </span>
          <button className="btn btn-sm" onClick={onClose} aria-label="Close tutorial">
            <X size={14} />
          </button>
        </div>

        {step === 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 23, margin: 0 }}>
              1. Pick which apps to search
            </h2>
            <p style={{ margin: 0, color: "var(--ink-secondary)", fontSize: 14 }}>
              Try tapping the buttons below! You control where StrideDesk searches—and it remembers everyone automatically so nobody ever repeats.
            </p>

            <div
              style={{
                padding: 16,
                borderRadius: 14,
                background: "var(--bg-canvas)",
                border: "1px solid var(--border)",
                display: "flex",
                flexDirection: "column",
                gap: 10,
                alignItems: "center",
              }}
            >
              <div style={{ fontSize: 12.5, fontWeight: 700, color: "var(--ink-secondary)" }}>
                Tap to try turning apps on &amp; off:
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "center" }}>
                {["Reddit", "Instagram", "X", "Threads", "Facebook", "Quora"].map((app) => {
                  const on = practiceApps.includes(app);
                  return (
                    <button
                      key={app}
                      type="button"
                      className={`pill-btn ${on ? "active" : ""}`}
                      style={{ display: "inline-flex", alignItems: "center", gap: 5 }}
                      onClick={() => togglePracticeApp(app)}
                    >
                      {on && <Check size={12} />} {app}
                    </button>
                  );
                })}
              </div>
              <div style={{ fontSize: 12.5, color: "var(--status-success)", fontWeight: 600 }}>
                Nice! Searching {practiceApps.join(", ")} (10 new people at a time).
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-primary" onClick={() => setStep(1)}>
                Try Messaging Someone <ArrowRight size={14} />
              </button>
            </div>
          </div>
        )}

        {step === 1 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 23, margin: 0 }}>
              2. Try sending a message &amp; adding a note
            </h2>
            <p style={{ margin: 0, color: "var(--ink-secondary)", fontSize: 14 }}>
              Here is a practice customer card. Tap the orange button below to see how fast it works!
            </p>

            <div
              style={{
                padding: 16,
                borderRadius: 14,
                background: "var(--bg-canvas)",
                border: "1px solid var(--border)",
                display: "flex",
                flexDirection: "column",
                gap: 10,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong>Divya N. · Chennai (Reddit)</strong>
                <span className="product-chip">Matched Product</span>
              </div>
              <div className="post-quote" style={{ background: "#fff", fontSize: 13 }}>
                &ldquo;Anna Nagar, Chennai — looking for trusted local recommendations right now. Any suggestions?&rdquo;
              </div>

              <button
                type="button"
                className={`btn ${practiceDmSent ? "btn-soft" : "btn-primary"}`}
                onClick={() => setPracticeDmSent(true)}
              >
                {practiceDmSent ? (
                  <>
                    <CheckCircle2 size={15} /> Copied &amp; Opened Chat! (Moved to Waiting Reply)
                  </>
                ) : (
                  <>
                    <MessageSquareShare size={15} /> Tap Here: Send DM on Reddit
                  </>
                )}
              </button>

              <input
                style={{
                  padding: "8px 12px",
                  borderRadius: 999,
                  border: "1px solid var(--border-strong)",
                  background: "#fff",
                  fontSize: 13,
                }}
                value={practiceNote}
                onChange={(e) => setPracticeNote(e.target.value)}
                placeholder="Try typing a quick note here (e.g. likes chocolate flavor)"
              />
              {practiceNote && (
                <div style={{ fontSize: 12, color: "var(--status-success)", fontWeight: 600 }}>
                  Note auto-saved!
                </div>
              )}
            </div>

            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <button type="button" className="btn btn-sm" onClick={() => setStep(0)}>
                Back
              </button>
              <button type="button" className="btn btn-primary" onClick={() => setStep(2)}>
                Next: Track Calls &amp; Sales <ArrowRight size={14} />
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={{ fontFamily: "var(--font-serif)", fontSize: 23, margin: 0 }}>
              3. Track calls, sales &amp; calendar
            </h2>
            <p style={{ margin: 0, color: "var(--ink-secondary)", fontSize: 14 }}>
              Once they reply, just tap one of these buttons—everything updates and saves to your Calendar automatically!
            </p>

            <div
              style={{
                padding: 16,
                borderRadius: 14,
                background: "var(--bg-canvas)",
                border: "1px solid var(--border)",
                display: "flex",
                flexDirection: "column",
                gap: 10,
                alignItems: "center",
              }}
            >
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "center" }}>
                <button
                  type="button"
                  className={`status-pill ${practiceOutcome === "call" ? "active-call_scheduled" : ""}`}
                  onClick={() => setPracticeOutcome("call")}
                >
                  <CalendarCheck size={14} /> Tap: Book a Call
                </button>
                <button
                  type="button"
                  className={`status-pill ${practiceOutcome === "bought" ? "active-success" : ""}`}
                  onClick={() => setPracticeOutcome("bought")}
                >
                  <CheckCircle2 size={14} /> Tap: They Bought!
                </button>
              </div>

              {practiceOutcome === "call" && (
                <div style={{ fontSize: 13, color: "var(--status-call)", fontWeight: 600, textAlign: "center" }}>
                  Awesome! You can pick a time in 1 tap and send it straight to Google or Apple Calendar.
                </div>
              )}
              {practiceOutcome === "bought" && (
                <div style={{ fontSize: 13, color: "var(--status-success)", fontWeight: 600, textAlign: "center" }}>
                  Woohoo! Their order value automatically adds to your Sales Won total!
                </div>
              )}
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", marginTop: 4 }}>
              <button type="button" className="btn btn-sm" onClick={() => setStep(1)}>
                Back
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  onClose();
                  onStartRealSearch();
                }}
              >
                <Sparkles size={15} /> Find My First 10 Real Customers!
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
