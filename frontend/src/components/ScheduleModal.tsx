import React, { useState } from "react";
import { CalendarCheck, Download, ExternalLink, X } from "lucide-react";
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

function defaultTomorrowLocal(): string {
  const d = new Date(Date.now() + 24 * 3600 * 1000);
  d.setHours(10, 0, 0, 0);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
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
    `Fitness Product Call — @${customer.username} (${customer.recommended_product})`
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
            <h2 style={{ fontFamily: "var(--font-serif)", margin: 0, fontSize: 20 }}>
              Schedule Discovery Call
            </h2>
            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
              @{customer.username} on {customer.platform} · Status will update to Call Scheduled
            </div>
          </div>
          <button className="btn btn-sm" onClick={onClose} aria-label="Close">
            <X size={14} />
          </button>
        </div>

        {!createdEvent ? (
          <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: 13 }}>
            <div className="field">
              <label>Call Title</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>

            <div className="form-grid">
              <div className="field">
                <label>Date &amp; Time</label>
                <input
                  type="datetime-local"
                  required
                  value={dateTime}
                  onChange={(e) => setDateTime(e.target.value)}
                />
              </div>

              <div className="field">
                <label>Duration</label>
                <select
                  value={duration}
                  onChange={(e) => setDuration(Number(e.target.value))}
                >
                  <option value={15}>15 minutes</option>
                  <option value={30}>30 minutes</option>
                  <option value={45}>45 minutes</option>
                  <option value={60}>60 minutes</option>
                </select>
              </div>
            </div>

            <div className="field">
              <label>Meeting Link / Phone</label>
              <input
                value={meetingLink}
                onChange={(e) => setMeetingLink(e.target.value)}
                placeholder="https://meet.google.com/... or phone number"
              />
            </div>

            <div className="field">
              <label>Call Prep Notes</label>
              <textarea
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Goals, budget, product objections to address..."
              />
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
              <button type="button" className="btn" onClick={onClose}>
                Cancel
              </button>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <CalendarCheck size={15} />
                {saving ? "Saving..." : "Save Call & Ready Calendar Export"}
              </button>
            </div>
          </form>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div
              style={{
                padding: 14,
                borderRadius: 10,
                background: "var(--status-success-bg)",
                color: "var(--status-success)",
                fontWeight: 600,
              }}
            >
              Call saved to StrideDesk Calendar! Add it directly to your external calendar below:
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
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

              <a
                className="btn"
                href={createdEvent.ics_download_url}
                download
                onClick={() => onMarkSynced(createdEvent.id)}
              >
                <Download size={14} />
                Download .ICS Invite (Apple / Desktop)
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
