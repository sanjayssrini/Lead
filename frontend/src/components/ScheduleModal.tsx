import React, { useState } from "react";
import { CalendarCheck, Download, ExternalLink, X } from "lucide-react";
import { api } from "../api";
import type { CalendarEvent, Customer } from "../types";

interface ScheduleModalProps {
  customer: Customer;
  defaultMeetingLink: string;
  onClose: () => void;
  onSubmit: (payload: {
    start_at: string;
    duration_mins: number;
    title: string;
    meeting_link: string;
    notes: string;
  }) => Promise<CalendarEvent>;
  onMarkSynced: (eventId: number) => Promise<void>;
}

function formatLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

function quickSlotLocal(daysOffset: number, hour: number): string {
  const d = new Date(Date.now() + daysOffset * 24 * 3600 * 1000);
  d.setHours(hour, 0, 0, 0);
  return formatLocalInput(d);
}

function defaultTomorrowLocal(): string {
  return quickSlotLocal(1, 11);
}

export const ScheduleModal: React.FC<ScheduleModalProps> = ({
  customer,
  defaultMeetingLink,
  onClose,
  onSubmit,
  onMarkSynced,
}) => {
  const [dateTime, setDateTime] = useState(defaultTomorrowLocal());
  const [duration, setDuration] = useState(30);
  const [title, setTitle] = useState(
    `Call with ${customer.display_name || customer.username} (${customer.recommended_product})`
  );
  const [meetingLink, setMeetingLink] = useState(
    customer.call_meeting_link || defaultMeetingLink || ""
  );
  const [notes, setNotes] = useState(customer.call_notes || "");
  const [saving, setSaving] = useState(false);
  const [createdEvent, setCreatedEvent] = useState<CalendarEvent | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const iso = new Date(dateTime).toISOString();
      const ev = await onSubmit({
        start_at: iso,
        duration_mins: duration,
        title,
        meeting_link: meetingLink,
        notes,
      });
      setCreatedEvent(ev);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 14,
          }}
        >
          <div>
            <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 21 }}>
              Book a Call
            </h2>
            <div style={{ fontSize: 13, color: "var(--ink-secondary)" }}>
              With {customer.display_name || customer.username} (@{customer.username})
            </div>
          </div>
          <button className="btn btn-sm" onClick={onClose} aria-label="Close">
            <X size={14} />
          </button>
        </div>

        {!createdEvent ? (
          <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 13 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink-secondary)" }}>
                Quick Pick a Time:
              </span>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <button type="button" className="pill-btn" onClick={() => setDateTime(quickSlotLocal(1, 11))}>
                  Tomorrow 11:00 AM
                </button>
                <button type="button" className="pill-btn" onClick={() => setDateTime(quickSlotLocal(1, 16))}>
                  Tomorrow 4:00 PM
                </button>
                <button type="button" className="pill-btn" onClick={() => setDateTime(quickSlotLocal(2, 11))}>
                  In 2 Days 11:00 AM
                </button>
              </div>
            </div>

            <div className="field">
              <label>What is the call about?</label>
              <input required value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>

            <div className="form-grid">
              <div className="field">
                <label>Pick Day &amp; Time</label>
                <input
                  type="datetime-local"
                  required
                  value={dateTime}
                  onChange={(e) => setDateTime(e.target.value)}
                />
              </div>

              <div className="field">
                <label>How long?</label>
                <select
                  value={duration}
                  onChange={(e) => setDuration(Number(e.target.value))}
                >
                  <option value={15}>15 minutes</option>
                  <option value={30}>30 minutes</option>
                  <option value={45}>45 minutes</option>
                  <option value={60}>1 hour</option>
                </select>
              </div>
            </div>

            <div className="field">
              <label>Video Link or Phone Number</label>
              <input
                value={meetingLink}
                onChange={(e) => setMeetingLink(e.target.value)}
                placeholder="Paste Google Meet / Zoom link or phone number"
              />
            </div>

            <div className="field">
              <label>Notes for yourself (Optional)</label>
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="What product they want, flavor preference, etc."
              />
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
              <button type="button" className="btn" onClick={onClose}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <CalendarCheck size={15} />
                {saving ? "Saving..." : "Save Call"}
              </button>
            </div>
          </form>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div
              style={{
                padding: 14,
                borderRadius: 12,
                background: "var(--status-success-bg)",
                color: "var(--status-success)",
                fontWeight: 600,
              }}
            >
              Booked! Tap a button below to save it onto your personal calendar too:
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
              <a
                className="btn btn-primary"
                href={createdEvent.google_calendar_url}
                target="_blank"
                rel="noreferrer"
                onClick={() => onMarkSynced(createdEvent.id)}
              >
                <ExternalLink size={14} />
                Add to Google Calendar
              </a>

              <button
                type="button"
                className="btn"
                onClick={async () => {
                  await api.downloadIcs(createdEvent.id);
                  onMarkSynced(createdEvent.id);
                }}
              >
                <Download size={14} />
                Add to Apple / Phone Calendar (.ics)
              </button>

              <a
                className="btn"
                href={createdEvent.outlook_calendar_url}
                target="_blank"
                rel="noreferrer"
                onClick={() => onMarkSynced(createdEvent.id)}
              >
                <ExternalLink size={14} />
                Add to Outlook Calendar
              </a>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button className="btn" onClick={onClose}>
                Done
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
