"""Google Calendar API integration for JARVIS: list, create, update, delete.

Ported from the Automation Hub's ``auto/calendar/calendar_client.py``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from googleapiclient.errors import HttpError

from .auth import get_service


def _cal():
    return get_service("calendar", "calendar", "v3")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def list_events(days: int = 1, calendar_id: str = "primary", max_results: int = 25) -> list:
    """Return events starting from now through `days` ahead."""
    service = _cal()
    time_min = _now().isoformat()
    time_max = (_now() + timedelta(days=days)).isoformat()
    resp = (
        service.events()
        .list(
            calendarId=calendar_id,
            timeMin=time_min,
            timeMax=time_max,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )
    results = []
    for ev in resp.get("items", []):
        start = ev.get("start", {})
        results.append(
            {
                "id": ev["id"],
                "summary": ev.get("summary", "(no title)"),
                "start": start.get("dateTime") or start.get("date"),
                "end": (ev.get("end", {}) or {}).get("dateTime") or (ev.get("end", {}) or {}).get("date"),
                "location": ev.get("location", ""),
                "html_link": ev.get("htmlLink", ""),
            }
        )
    return results


def create_event(
    summary: str,
    start: str,
    end: str,
    attendees: Optional[List[str]] = None,
    description: str = "",
    calendar_id: str = "primary",
) -> dict:
    """Create an event. `start`/`end` are ISO 8601 strings."""
    service = _cal()
    body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start},
        "end": {"dateTime": end},
    }
    if attendees:
        body["attendees"] = [{"email": a.strip()} for a in attendees if a.strip()]
    return service.events().insert(calendarId=calendar_id, body=body, sendUpdates="all").execute()


def update_event(event_id: str, calendar_id: str = "primary", **fields) -> dict:
    """Patch an existing event. Supported: summary, description, start, end, location."""
    service = _cal()
    body = {}
    for key, value in fields.items():
        if value is None:
            continue
        if key in ("start", "end"):
            body[key] = {"dateTime": value}
        elif key in ("summary", "description", "location"):
            body[key] = value
    if not body:
        raise ValueError("No updatable fields provided.")
    return service.events().patch(calendarId=calendar_id, eventId=event_id, body=body).execute()


def delete_event(event_id: str, calendar_id: str = "primary") -> None:
    """Delete an event by id."""
    _cal().events().delete(calendarId=calendar_id, eventId=event_id, sendUpdates="all").execute()