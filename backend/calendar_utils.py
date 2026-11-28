"""Calendar export utilities: RFC 5545 .ics builder, Google Calendar & Outlook deep-links."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _escape_ics(text: str) -> str:
    return (
        (text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def build_google_calendar_url(
    title: str,
    start_at: datetime,
    duration_mins: int,
    details: str = "",
    location: str = "",
) -> str:
    """Build a pre-filled Google Calendar event creation URL."""
    start_utc = _ensure_utc(start_at)
    end_utc = start_utc + timedelta(minutes=max(5, duration_mins))
    dates = f"{start_utc.strftime('%Y%m%dT%H%M%SZ')}/{end_utc.strftime('%Y%m%dT%H%M%SZ')}"
    params = {
        "action": "TEMPLATE",
        "text": title,
        "dates": dates,
        "details": details,
        "location": location,
    }
    return f"https://calendar.google.com/calendar/render?{urlencode(params)}"


def build_outlook_calendar_url(
    title: str,
    start_at: datetime,
    duration_mins: int,
    details: str = "",
    location: str = "",
) -> str:
    """Build a pre-filled Outlook Web calendar event creation URL."""
    start_utc = _ensure_utc(start_at)
    end_utc = start_utc + timedelta(minutes=max(5, duration_mins))
    params = {
        "path": "/calendar/action/compose",
        "rru": "addevent",
        "subject": title,
        "startdt": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "enddt": end_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "body": details,
        "location": location,
    }
    return f"https://outlook.live.com/calendar/0/deeplink/compose?{urlencode(params)}"


def build_ics_content(
    event_id: int,
    title: str,
    start_at: datetime,
    duration_mins: int,
    details: str = "",
    location: str = "",
) -> str:
    """Generate an RFC 5545 compliant .ics calendar invite."""
    start_utc = _ensure_utc(start_at)
    end_utc = start_utc + timedelta(minutes=max(5, duration_mins))
    now_utc = datetime.now(timezone.utc)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//StrideDesk//Fitness Lead CRM//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:stridedesk-call-{event_id}@stridedesk.local",
        f"DTSTAMP:{now_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{start_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{end_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"SUMMARY:{_escape_ics(title)}",
        f"DESCRIPTION:{_escape_ics(details)}",
        f"LOCATION:{_escape_ics(location)}",
        "STATUS:CONFIRMED",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(lines)
