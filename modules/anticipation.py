"""anticipation.py - Data-pulling helpers for proactive anticipation.

The ProactiveScheduler decides WHEN to speak; this module answers WHAT is worth
speaking about: upcoming calendar events, newly-important unread mail, tasks due
today, low disk space, and rain in your configured city.

Design rules:
  * Every source degrades silently. A missing API key, an expired token, or a
    Google outage returns nothing (or an empty list) -- never raises.
  * Results are deduped by the caller via stable keys (event id, message id,
    task id), so the same item is only announced once.
  * Expensive sources are rate-limited by the caller's cooldowns; these helpers
    are cheap-to-ask but still cache where the underlying API is quota-sensitive.
"""

from __future__ import annotations

import logging
import os
import shutil
import time
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

_log = logging.getLogger("jarvis.anticipation")


# ── Calendar ──────────────────────────────────────────────────────────────────

def next_event_soon(within_minutes: int = 15) -> Optional[Tuple[str, str, int]]:
    """Return (event_id, summary, minutes_until) for the soonest event starting
    within `within_minutes`, else None.

    Only considers events starting in the future (not ones already underway).
    """
    try:
        from integrations.google import calendar_api
        events = calendar_api.list_events(days=1, max_results=25)
    except Exception as exc:
        _log.debug(f"calendar unavailable: {exc}")
        return None

    now = datetime.now().astimezone()
    best = None
    for ev in events:
        start_raw = ev.get("start") or ""
        if not start_raw:
            continue
        try:
            # dateTime is ISO 8601 with offset; all-day events are bare dates.
            if "T" in start_raw:
                start = datetime.fromisoformat(start_raw)
            else:
                start = datetime.fromisoformat(start_raw + "T00:00:00").astimezone()
        except ValueError:
            continue
        delta_min = (start - now).total_seconds() / 60.0
        if 0 <= delta_min <= within_minutes:
            if best is None or delta_min < best[2]:
                best = (ev.get("id", ""), ev.get("summary", "(no title)"), int(round(delta_min)))
    return best


# ── Gmail ────────────────────────────────────────────────────────────────────

def new_important_mail(max_results: int = 10) -> List[dict]:
    """Return unread inbox messages, newest first (the caller dedupes by id).

    "Important" is approximated by Gmail's own unread:inbox query (already used
    by the integration). The caller decides how many to announce and how often.
    """
    try:
        from integrations.google import gmail
        return gmail.list_unread(max_results=max_results)
    except Exception as exc:
        _log.debug(f"gmail unavailable: {exc}")
        return []


# ── Tasks ───────────────────────────────────────────────────────────────────

def tasks_due_today() -> List[dict]:
    """Return open Google Tasks whose due date is today or overdue."""
    try:
        from integrations.google import tasks
        items = tasks.list_tasks(max_results=100)
    except Exception as exc:
        _log.debug(f"tasks unavailable: {exc}")
        return []

    today = datetime.now().date()
    due = []
    for t in items:
        if t.get("status") == "completed":
            continue
        raw = t.get("due") or ""
        if not raw:
            continue
        try:
            # Tasks returns RFC 3339, e.g. 2026-12-15T00:00:00.000Z
            d = datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        except ValueError:
            continue
        if d <= today:
            due.append({"id": t.get("id", ""), "title": t.get("title", ""), "due": raw[:10]})
    return due


# ── Environment ─────────────────────────────────────────────────────────────

_DISK_CACHE: dict = {"ts": 0.0, "value": None}
_DISK_INTERVAL = 600.0  # re-check free space at most every 10 min


def low_disk_space(threshold_gb: float = 5.0) -> Optional[Tuple[float, str]]:
    """Return (free_gb, drive) if the drive holding the project has less than
    `threshold_gb` free, else None. Cached for 10 minutes (cheap but not free)."""
    now = time.time()
    if now - _DISK_CACHE["ts"] < _DISK_INTERVAL:
        return _DISK_CACHE["value"]

    result = None
    try:
        root = os.path.abspath(os.sep)  # e.g. C:\ on Windows
        usage = shutil.disk_usage(root)
        free_gb = usage.free / (1024 ** 3)
        if free_gb < threshold_gb:
            result = (round(free_gb, 1), root.rstrip("\\/") or root)
    except Exception as exc:
        _log.debug(f"disk check failed: {exc}")

    _DISK_CACHE["ts"] = now
    _DISK_CACHE["value"] = result
    return result


def rain_expected(city: str = "") -> Optional[str]:
    """Return a short rain warning for `city` if precipitation is likely in the
    next few hours, else None. Uses the existing weather integration.

    `city` defaults to DEFAULT_CITY from the environment.
    """
    city = city or os.getenv("DEFAULT_CITY", "")
    if not city:
        return None
    try:
        from execution.system_actions import SystemActions
        info = SystemActions.get_weather_info(city)
    except Exception as exc:
        _log.debug(f"weather unavailable: {exc}")
        return None
    if not info:
        return None
    low = info.lower()
    if any(word in low for word in ("rain", "drizzle", "thunder", "shower", "storm")):
        return f"Rain looks likely in {city}, Boss. You may want an umbrella."
    return None
