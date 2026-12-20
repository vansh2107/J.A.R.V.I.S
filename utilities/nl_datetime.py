"""Natural-language date/time parsing for command entities.

Small, deterministic and dependency-free: it understands the phrasings people
actually use for meetings and reminders ("tomorrow at 3", "next friday 10am",
"in 30 minutes", "tonight at 8") and returns a concrete datetime. Unknown
phrases return None so callers can ask a clarifying question instead of
guessing.

All results are naive local datetimes; use `to_iso_local` to hand them to APIs
that expect RFC 3339.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Optional

_WEEKDAY_NAMES = (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
)
_WEEKDAYS = {name: i for i, name in enumerate(_WEEKDAY_NAMES)}
_WEEKDAY_ALT = "|".join(_WEEKDAY_NAMES)

_REL_RE = re.compile(r"\bin\s+(\d+)\s*(minutes?|mins?|hours?|hrs?|days?)\b", re.I)
_DAY_WORD_RE = re.compile(r"\b(today|tomorrow|tonight)\b", re.I)
_WEEKDAY_RE = re.compile(rf"\b(next|this)?\s*({_WEEKDAY_ALT})\b", re.I)
_DURATION_RE = re.compile(r"\bfor\s+(\d+)\s*(minutes?|mins?|hours?|hrs?)\b", re.I)


def _find_time(text: str) -> Optional[tuple]:
    """Return (hour, minute, meridiem) for an explicit clock time, else None.

    Deliberately requires "at", a colon, or am/pm so a bare number in a title
    ("meeting with 2 people") is never mistaken for a time.
    """
    m = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text, re.I)
    if m:
        return int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower() or None
    m = re.search(r"\b(\d{1,2})\s*(am|pm)\b", text, re.I)
    if m:
        return int(m.group(1)), 0, m.group(2).lower()
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", text)
    if m:
        return int(m.group(1)), int(m.group(2)), None
    return None


def parse_when(text: str, now: Optional[datetime] = None) -> Optional[datetime]:
    """Parse a natural-language date/time out of `text`.

    Examples (with now = Sunday 20 Dec 2026, 18:00):
      "tomorrow at 3"      -> Mon 21 Dec 15:00   (bare 3 means 3pm)
      "next friday 10am"   -> Fri 25 Dec 10:00
      "in 30 minutes"      -> 18:30 today
      "tonight at 8"       -> 20:00 today
      "at 9"              -> 09:00 tomorrow (already past today)

    Returns None when no date or time is recognisable.
    """
    if not text:
        return None
    now = now or datetime.now()
    t = text.lower()

    # ── Relative offsets: "in 30 minutes", "in 2 hours" ─────────────────────
    m = _REL_RE.search(t)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        if unit.startswith("min"):
            delta = timedelta(minutes=n)
        elif unit.startswith(("hour", "hr")):
            delta = timedelta(hours=n)
        else:
            delta = timedelta(days=n)
        return (now + delta).replace(second=0, microsecond=0)

    # ── Base date ───────────────────────────────────────────────────────────
    base = now
    weekday_matched = False
    if _DAY_WORD_RE.search(t):
        word = _DAY_WORD_RE.search(t).group(1).lower()
        if word == "tomorrow":
            base = now + timedelta(days=1)
        # "today"/"tonight" keep today's date
    else:
        m = _WEEKDAY_RE.search(t)
        if m:
            modifier, name = (m.group(1) or "").lower(), m.group(2).lower()
            ahead = (_WEEKDAYS[name] - now.weekday()) % 7
            if modifier == "next" and ahead == 0:
                ahead = 7
            base = now + timedelta(days=ahead)
            weekday_matched = True

    # ── Time of day ─────────────────────────────────────────────────────────
    found = _find_time(t)
    if found is None:
        # Date only: schedule in the morning if it is another day.
        if base.date() != now.date():
            return base.replace(hour=9, minute=0, second=0, microsecond=0)
        return None

    hour, minute, meridiem = found
    if meridiem == "pm" and hour < 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    elif meridiem is None and "tonight" in t and hour < 12:
        # "tonight at 8" is 20:00, not 08:00 tomorrow.
        hour += 12
    elif meridiem is None and 0 < hour < 8:
        # "at 3" in a scheduling context means 3pm, not 3am.
        hour += 12
    if hour > 23 or minute > 59:
        return None

    dt = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if dt < now:
        dt += timedelta(days=7 if weekday_matched else 1)
    return dt


def parse_duration(text: str, default: Optional[timedelta] = None) -> Optional[timedelta]:
    """Parse "for 30 minutes" / "for 2 hours" into a timedelta."""
    m = _DURATION_RE.search(text or "")
    if not m:
        return default
    n = int(m.group(1))
    unit = m.group(2).lower()
    return timedelta(hours=n) if unit.startswith(("hour", "hr")) else timedelta(minutes=n)


_STRIP_PATTERNS = (
    _REL_RE,
    re.compile(r"\b(?:on\s+|at\s+|by\s+)?(?:today|tomorrow|tonight)\b", re.I),
    re.compile(rf"\b(?:on\s+)?(?:next|this)\s+(?:{_WEEKDAY_ALT})\b", re.I),
    re.compile(rf"\b(?:on\s+)?(?:{_WEEKDAY_ALT})\b", re.I),
    re.compile(r"\bat\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", re.I),
    re.compile(r"\b\d{1,2}\s*(?:am|pm)\b", re.I),
    re.compile(r"\b\d{1,2}:\d{2}\b"),
)


def strip_when(text: str) -> str:
    """Remove date/time expressions from `text`, leaving the title behind."""
    out = text or ""
    for pattern in _STRIP_PATTERNS:
        out = pattern.sub(" ", out)
    out = re.sub(r"\s{2,}", " ", out)
    return out.strip(" ,.-")


def to_iso_local(dt: datetime) -> str:
    """RFC 3339 with the local UTC offset, as Google Calendar expects."""
    return dt.astimezone().isoformat(timespec="seconds")
