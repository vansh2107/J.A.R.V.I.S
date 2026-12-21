"""JARVIS-facing facade over the Google integrations.

Wraps the per-API modules with (a) uniform error handling so a bad token or a
Google outage never crashes the caller, and (b) short human-readable formatters
suitable for JARVIS to speak or print.

JARVIS commands call these methods; the startup briefing calls the *_summary
helpers. Nothing here raises on expected failures — it returns a spoken-style
message string instead.
"""

from __future__ import annotations

import logging
from typing import Optional

from . import gmail, calendar_api, contacts, docs, drive_sheets, tasks, youtube_api


def _fail(exc: Exception, label: str) -> str:
    """Turn a Google failure into a spoken line that names the real cause.

    An expired/revoked consent is not a network problem: saying "couldn't
    reach" hid it forever. GoogleAuthError carries an actionable reason, so
    it is spoken as such; everything else stays a generic apology.
    """
    from .auth import GoogleAuthError
    logging.debug(f"Google {label} error: {exc}", exc_info=True)
    if isinstance(exc, GoogleAuthError):
        return (f"Sorry Boss, {label.replace('your ', '')} needs a fresh Google sign-in: "
                f"{exc.reason}.")
    return f"Sorry Boss, I couldn't reach {label} just now."


class GoogleServices:
    """Stateless facade. Each method returns a speakable string on success/failure."""

    # ── Gmail ────────────────────────────────────────────────────────────────

    def unread_email_summary(self, max_results: int = 5) -> str:
        try:
            items = gmail.list_unread(max_results=max_results)
        except Exception as exc:
            return _fail(exc, "your Gmail")
        if not items:
            return "Your inbox is clear, Boss."
        lines = [f"You have unread mail. Here are {len(items)}:"]
        for m in items[:3]:
            sender = m.get("from", "").split("<")[0].strip() or "someone"
            lines.append(f"  — {sender}: {m.get('subject', '(no subject)')}")
        return " ".join(lines)

    def unread_email_count(self, max_results: int = 100) -> Optional[int]:
        """For the briefing. Returns None on failure so the caller can skip it."""
        try:
            return gmail.unread_count(max_results=max_results)
        except Exception as exc:
            logging.debug(f"Gmail count failed: {exc}")
            return None

    def list_unread(self, max_results: int = 10) -> str:
        try:
            items = gmail.list_unread(max_results=max_results)
        except Exception as exc:
            return _fail(exc, "your Gmail")
        if not items:
            return "No unread mail, Boss."
        return "\n".join(
            f"{m['id']}  {m['date']}  {m['from']}  {m['subject']}" for m in items
        )

    def list_unread_items(self, max_results: int = 10) -> list:
        """Structured unread messages for callers that need ids, not prose."""
        try:
            return gmail.list_unread(max_results=max_results)
        except Exception as exc:
            logging.debug(f"Gmail list failed: {exc}")
            return []

    def send_email(self, to: str, subject: str, body: str) -> str:
        try:
            resp = gmail.send_message(to, subject, body)
            return f"Email sent to {to}, Boss."
        except Exception as exc:
            return _fail(exc, "sending email")

    # ── Calendar ─────────────────────────────────────────────────────────────

    def calendar_summary(self, days: int = 1) -> str:
        try:
            events = calendar_api.list_events(days=days)
        except Exception as exc:
            return _fail(exc, "your calendar")
        if not events:
            return f"No events on your calendar for the next {days} day(s), Boss."
        lines = [f"You have {len(events)} event(s) coming up:"]
        for ev in events[:5]:
            when = (ev.get("start") or "").replace("T", " ")[:16]
            lines.append(f"  — {ev.get('summary')}: {when}")
        return " ".join(lines)

    def calendar_today(self, days: int = 1) -> str:
        return self.calendar_summary(days=days)

    def list_calendar(self, days: int = 1) -> str:
        try:
            events = calendar_api.list_events(days=days)
        except Exception as exc:
            return _fail(exc, "your calendar")
        if not events:
            return "Nothing on the calendar, Boss."
        return "\n".join(f"{ev['id']}  {ev['start']}  {ev['summary']}" for ev in events)

    def add_event(self, summary: str, start: str, end: str) -> str:
        try:
            ev = calendar_api.create_event(summary, start, end)
            return f"Added '{summary}' to your calendar, Boss."
        except Exception as exc:
            return _fail(exc, "adding a calendar event")

    # ── Compose flows (draft / send / reply) ──────────────────────────────────

    def read_email(self, message_id: str) -> str:
        try:
            msg = gmail.read_message(message_id)
        except Exception as exc:
            return _fail(exc, "that email")
        body = (msg.get("body") or "").strip()
        if len(body) > 1200:
            body = body[:1200] + " …"
        return (
            f"From {msg.get('from', '')} — {msg.get('subject', '(no subject)')}\n"
            f"{body or msg.get('snippet', '')}"
        )

    def draft_email(self, to: str, subject: str, body: str) -> tuple:
        """Create a Gmail draft. Returns (ok, message)."""
        try:
            gmail.create_draft(to, subject, body)
            return True, f"Draft ready for {to} — '{subject}'. Say 'send it' to send, or 'cancel' to drop it."
        except Exception as exc:
            return False, _fail(exc, "creating that draft")

    def send_email_now(self, to: str, subject: str, body: str) -> tuple:
        """Send an email. Returns (ok, message)."""
        try:
            gmail.send_message(to, subject, body)
            return True, f"Email sent to {to}, Boss."
        except Exception as exc:
            return False, _fail(exc, "sending that email")

    def add_event_summary(self, summary: str, start: str, end: str) -> str:
        return self.add_event(summary, start, end)

    # ── Contacts ─────────────────────────────────────────────────────────────

    def search_contacts(self, query: str) -> str:
        try:
            results = contacts.search_contacts(query)
        except Exception as exc:
            return _fail(exc, "your contacts")
        if not results:
            return f"No contacts matching '{query}', Boss."
        lines = []
        for c in results[:5]:
            email = c["emails"][0] if c["emails"] else ""
            phone = c["phones"][0] if c["phones"] else ""
            lines.append(f"  — {c['name']} {email} {phone}".rstrip())
        return " ".join(lines)

    def contacts_search_items(self, query: str) -> list:
        """Structured contact matches for callers that need emails, not prose."""
        try:
            return contacts.search_contacts(query)
        except Exception as exc:
            logging.debug(f"Contacts search failed: {exc}")
            return []

    # ── Tasks ────────────────────────────────────────────────────────────────

    def tasks_summary(self, max_results: int = 50) -> str:
        try:
            items = tasks.list_tasks(max_results=max_results)
        except Exception as exc:
            return _fail(exc, "your tasks")
        pending = [t for t in items if t.get("status") != "completed"]
        if not pending:
            return "You're all caught up on tasks, Boss."
        lines = [f"You have {len(pending)} open task(s):"]
        for t in pending[:5]:
            due = (t.get("due") or "")[:10]
            due_str = f" (due {due})" if due else ""
            lines.append(f"  — {t.get('title', '')}{due_str}")
        return " ".join(lines)

    def add_task(self, title: str, due: Optional[str] = None) -> str:
        try:
            tasks.add_task(title, due=due)
            return f"Added task '{title}', Boss."
        except Exception as exc:
            return _fail(exc, "adding a task")

    def list_tasks(self) -> str:
        try:
            items = tasks.list_tasks()
        except Exception as exc:
            return _fail(exc, "your tasks")
        if not items:
            return "No tasks, Boss."
        return "\n".join(
            f"{t['id']}  [{t.get('status','needsAction')}]  {(t.get('due') or '')[:10]}  {t.get('title','')}"
            for t in items
        )

    # ── Docs / Drive / YouTube (power-user, less common in briefing) ──────────

    def read_doc(self, document_id: str) -> str:
        try:
            return docs.read_text(document_id)
        except Exception as exc:
            return _fail(exc, "reading that document")

    def find_drive_file(self, name: str) -> str:
        try:
            files = drive_sheets.find_file(name, exact=False)
        except Exception as exc:
            return _fail(exc, "Google Drive")
        if not files:
            return f"I couldn't find '{name}' on Drive, Boss."
        return "\n".join(f"{f['id']}  {f['name']}" for f in files[:10])

    def youtube_channel(self) -> str:
        try:
            stats = youtube_api.channel_stats()
        except Exception as exc:
            return _fail(exc, "your YouTube channel")
        if not stats:
            return "No YouTube channel found for this account, Boss."
        return (
            f"Channel '{stats.get('title')}': {stats.get('subscribers')} subscribers, "
            f"{stats.get('views')} views, {stats.get('videos')} videos."
        )


# Module-level singleton for convenience.
google_services = GoogleServices()