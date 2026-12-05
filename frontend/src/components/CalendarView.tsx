import React, { useMemo, useState } from "react";
import { CheckCircle2, ChevronLeft, ChevronRight, Download, ExternalLink } from "lucide-react";
import { api } from "../api";
import type { CalendarEvent } from "../types";
import { formatIstExact, parseUtcIso } from "../utils/time";
import { PlatformBadge } from "./PlatformBadge";

interface CalendarViewProps {
  events: CalendarEvent[];
  onMarkSynced: (eventId: number) => Promise<void>;
  onSelectCustomerById: (customerId: number) => void;
}

export const CalendarView: React.FC<CalendarViewProps> = ({
  events,
  onMarkSynced,
  onSelectCustomerById,
}) => {
  const [cursor, setCursor] = useState(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });

  const year = cursor.getFullYear();
  const month = cursor.getMonth();

  const days = useMemo(() => {
    const firstDayOfWeek = new Date(year, month, 1).getDay();
    const totalDays = new Date(year, month + 1, 0).getDate();
    const cells: { date: Date; inMonth: boolean }[] = [];

    for (let i = firstDayOfWeek - 1; i >= 0; i--) {
      cells.push({ date: new Date(year, month, -i), inMonth: false });
    }
    for (let d = 1; d <= totalDays; d++) {
      cells.push({ date: new Date(year, month, d), inMonth: true });
    }
    while (cells.length % 7 !== 0) {
      const next = cells.length - firstDayOfWeek - totalDays + 1;
      cells.push({ date: new Date(year, month + 1, next), inMonth: false });
    }
    return cells;
  }, [year, month]);

  const eventsByDay = useMemo(() => {
    const map = new Map<string, CalendarEvent[]>();
    for (const ev of events) {
      const d = parseUtcIso(ev.start_at);
      if (!d) continue;
      const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
      const list = map.get(key) || [];
      list.push(ev);
      map.set(key, list);
    }
    return map;
  }, [events]);

  const monthLabel = cursor.toLocaleDateString(undefined, { month: "long", year: "numeric" });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="panel">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 14,
            flexWrap: "wrap",
            gap: 10,
          }}
        >
          <div>
            <h2>{monthLabel}</h2>
            <div style={{ fontSize: 13, color: "var(--ink-secondary)" }}>
              Scheduled sales &amp; discovery calls — export straight to Google Calendar, Outlook, or .ICS
            </div>
          </div>

          <div style={{ display: "flex", gap: 6 }}>
            <button
              className="btn btn-sm"
              onClick={() => setCursor(new Date(year, month - 1, 1))}
            >
              <ChevronLeft size={15} />
            </button>
            <button
              className="btn btn-sm"
              onClick={() => {
                const now = new Date();
                setCursor(new Date(now.getFullYear(), now.getMonth(), 1));
              }}
            >
              Today
            </button>
            <button
              className="btn btn-sm"
              onClick={() => setCursor(new Date(year, month + 1, 1))}
            >
              <ChevronRight size={15} />
            </button>
          </div>
        </div>

        <div className="calendar-grid" style={{ marginBottom: 6 }}>
          {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((wd) => (
            <div
              key={wd}
              style={{
                fontSize: 11.5,
                fontWeight: 700,
                textTransform: "uppercase",
                color: "var(--ink-muted)",
                padding: "0 4px",
              }}
            >
              {wd}
            </div>
          ))}
        </div>

        <div className="calendar-grid">
          {days.map((cell, idx) => {
            const key = `${cell.date.getFullYear()}-${cell.date.getMonth()}-${cell.date.getDate()}`;
            const dayEvents = eventsByDay.get(key) || [];
            return (
              <div key={idx} className={`calendar-cell ${cell.inMonth ? "" : "muted"}`}>
                <div className="calendar-day-num">{cell.date.getDate()}</div>
                {dayEvents.map((ev) => (
                  <div
                    key={ev.id}
                    className="calendar-event-pill"
                    title={`${ev.title} (${new Date(ev.start_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })})`}
                    onClick={() => onSelectCustomerById(ev.customer_id)}
                  >
                    {new Date(ev.start_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}{" "}
                    @{ev.customer_username}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      </div>

      <div className="panel">
        <h3>Upcoming Scheduled Calls ({events.length})</h3>
        {events.length === 0 ? (
          <p style={{ color: "var(--ink-secondary)", marginTop: 8 }}>
            No calls scheduled yet. Click <strong>Schedule Call</strong> on any customer card to add one here and sync to Google Calendar or .ICS.
          </p>
        ) : (
          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date &amp; Time</th>
                  <th>Customer</th>
                  <th>Call Details</th>
                  <th>Calendar Sync</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td style={{ fontFamily: "var(--font-mono)", fontSize: 12, whiteSpace: "nowrap" }}>
                      {formatIstExact(ev.start_at)}
                      <div style={{ color: "var(--ink-muted)" }}>{ev.duration_mins} min</div>
                    </td>
                    <td>
                      <button
                        className="btn btn-sm"
                        style={{ marginBottom: 4 }}
                        onClick={() => onSelectCustomerById(ev.customer_id)}
                      >
                        @{ev.customer_username}
                      </button>
                      <div>
                        <PlatformBadge platform={ev.platform} />
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{ev.title}</div>
                      {ev.meeting_link && (
                        <a
                          href={ev.meeting_link}
                          target="_blank"
                          rel="noreferrer"
                          style={{ fontSize: 12, color: "var(--accent)" }}
                        >
                          {ev.meeting_link}
                        </a>
                      )}
                      {ev.notes && (
                        <div style={{ fontSize: 12.5, color: "var(--ink-secondary)", marginTop: 4 }}>
                          {ev.notes}
                        </div>
                      )}
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                        <a
                          className="btn btn-sm btn-primary"
                          href={ev.google_calendar_url}
                          target="_blank"
                          rel="noreferrer"
                          onClick={() => onMarkSynced(ev.id)}
                        >
                          <ExternalLink size={12} />
                          Google Cal
                        </a>
                        <a
                          className="btn btn-sm"
                          href={ev.outlook_calendar_url}
                          target="_blank"
                          rel="noreferrer"
                          onClick={() => onMarkSynced(ev.id)}
                        >
                          Outlook
                        </a>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={async () => {
                            await api.downloadIcs(ev.id);
                            onMarkSynced(ev.id);
                          }}
                        >
                          <Download size={12} />
                          .ICS
                        </button>
                        {ev.calendar_synced && (
                          <span
                            style={{
                              display: "inline-flex",
                              alignItems: "center",
                              gap: 4,
                              color: "var(--status-success)",
                              fontSize: 12,
                              fontWeight: 600,
                            }}
                          >
                            <CheckCircle2 size={13} /> Synced
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
