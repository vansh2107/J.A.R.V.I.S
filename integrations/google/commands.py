"""Natural-language command layer for the Google integrations.

The old routing only understood fixed prefixes ("email ...", "calendar ..."),
so a natural request like "read my emails" or "draft a mail to raj about the
invoice" fell through to the AI and came back as chat instead of an action.

GoogleCommandLayer sits between the prefix handler and the AI router:

    handle(text) -> (handled, message)

When `handled` is True the command was executed (or a follow-up question was
asked) and the caller must return. When it is False the text was not a Google
action and normal routing continues.

Compose flows are two-step: a draft is held as a pending item, and "send it" /
"cancel" resolve it through the dialogue-continuity engine, so nothing is ever
sent without the user seeing what will be sent first.

Every method that touches the network goes through the GoogleServices facade,
which never raises on auth/network failure, so a bad token produces a spoken
apology instead of a crash.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional, Tuple

from .service import GoogleServices, google_services
from utilities.nl_datetime import parse_when, parse_duration, strip_when, to_iso_local

log = logging.getLogger("jarvis.google_commands")


@dataclass
class PendingRequest:
    """A compose action waiting for the user to fill a missing field."""
    kind: str                       # "email" | "event" | "task" | "reply"
    fields: Dict[str, Any] = field(default_factory=dict)
    question: str = ""
    created: float = 0.0


_CONTROL_WORDS = r"it|that|this|them|those"
_EMAIL_TARGET = r"[\w.\-+@']+(?:\s+[\w.\-+']+){0,3}?"
_TO_RE = re.compile(rf"\b(?:to|for)\s+({_EMAIL_TARGET})(?=\s+(?:about|regarding|saying|that|with|on|re:|subject)\b|\s*$)", re.I)
_SUBJECT_RE = re.compile(r"\b(?:about|regarding|re:?|subject:?)\s+(.+?)(?=\s+(?:saying|that|body|message|with text)\b|$)", re.I)
_BODY_RE = re.compile(r"\b(?:saying|that|body|message|with text)\s+(.+)$", re.I)

# An input that starts a brand-new command rather than answering a question.
_NEW_COMMAND_RE = re.compile(
    r"^(open|launch|start|play|pause|resume|skip|next|previous|read|check|schedule|"
    r"book|add|create|make|remind|close|mute|unmute|increase|decrease|set|take|"
    r"translate|analyze|search|find|show|list|delete|remove|update|whatsapp|"
    r"reply\s+to|send\s+\w+\s+on)\b",
    re.I,
)


class GoogleCommandLayer:
    def __init__(self, services: Optional[GoogleServices] = None):
        self.services = services or google_services
        self.pending: Optional[PendingRequest] = None

    # ── Entry point ──────────────────────────────────────────────────────────

    def handle(self, text: str) -> Tuple[bool, str]:
        """Try to interpret `text` as a Google action.

        Returns (handled, message). `message` is what JARVIS should say when
        handled is True.
        """
        cmd = (text or "").strip()
        low = cmd.lower()
        if not low:
            return False, ""

        # A pending compose question owns the next input first.
        if self.pending is not None:
            resolved = self._resolve_pending(cmd)
            if resolved is not None:
                return True, resolved

        for matcher in (
            self._match_read_email_item,
            self._match_read_mail,
            self._match_compose_mail,
            self._match_send_pending,
            self._match_cancel_pending,
            self._match_meeting,
            self._match_task_add,
        ):
            result = matcher(low, cmd)
            if result is not None:
                return True, result
        return False, ""

    # ── Reading mail ────────────────────────────────────────────────────────

    def _match_read_mail(self, low: str, cmd: str) -> Optional[str]:
        if not re.search(r"\b(read|check|show|open|any|what'?s in|go through)\b", low):
            return None
        if not re.search(r"\b(e-?mails?|mails?|inbox)\b", low):
            return None
        # "read my emails out loud" style extras are harmless; just summarize.
        return self.services.list_unread()

    def _match_read_email_item(self, low: str, cmd: str) -> Optional[str]:
        m = re.match(r"^(?:read|open)\s+(?:email|mail|message)\s+(\S+)$", low)
        if not m:
            m = re.match(r"^(?:read|open)\s+(?:the\s+)?(?:first|last|latest)\s+(?:email|mail|message)$", low)
            if not m:
                return None
            # Resolve against the unread list.
            try:
                items = self.services.list_unread_items()
            except Exception:
                items = []
            if not items:
                return "Your inbox is clear, Boss."
            target = items[0] if "first" in low else items[-1]
            return self.services.read_email(target["id"])
        return self.services.read_email(m.group(1))

    # ── Composing mail ──────────────────────────────────────────────────────

    def _match_compose_mail(self, low: str, cmd: str) -> Optional[str]:
        verb = re.match(r"^(?:please\s+)?(draft|compose|write|prepare|send)\b", low)
        if not verb:
            return None
        if not re.search(r"\b(e-?mail|mail|message)\b", low):
            return None
        want_send = verb.group(1) == "send"

        # Strip the verb and the word "email" to get the content part.
        rest = cmd[verb.end():].strip()
        rest = re.sub(r"^(?:an?|the)\s+", "", rest, flags=re.I)
        rest = re.sub(r"^(?:e-?mail|mail|message)\s*", "", rest, flags=re.I)

        to = ""
        m = _TO_RE.search(rest)
        if m:
            to = m.group(1).strip()
            rest = (rest[:m.start()] + " " + rest[m.end():]).strip()

        subject = ""
        ms = _SUBJECT_RE.search(rest)
        if ms:
            subject = ms.group(1).strip()
            rest_wo = (rest[:ms.start()] + " " + rest[ms.end():]).strip()
        else:
            rest_wo = rest

        body = ""
        mb = _BODY_RE.search(rest_wo)
        if mb:
            body = mb.group(1).strip()
        if not body and subject and not re.search(r"\b(about|regarding|re:|subject:?)\b", rest, re.I):
            # "draft a mail to raj the invoice" with no separator: the trailing
            # words double as the message body.
            body = rest_wo.strip()

        fields = {"to": to, "subject": subject, "body": body, "want_send": want_send}

        missing = self._missing_mail_field(fields)
        if missing:
            question = {
                "to": "Who should I address it to, Boss? Give me a name or email address.",
                "body": "What should the message say, Boss?",
            }[missing]
            self._set_pending("email", fields, question)
            return question

        return self._finish_email(fields)

    @staticmethod
    def _missing_mail_field(fields: Dict[str, Any]) -> Optional[str]:
        if not fields.get("to"):
            return "to"
        if not fields.get("body"):
            return "body"
        return None

    def _finish_email(self, fields: Dict[str, Any]) -> str:
        to = self._resolve_contact(fields["to"])
        subject = fields.get("subject") or "(no subject)"
        body = fields["body"]
        if fields.get("want_send"):
            # Never send on the first pass: hold the content and require one
            # confirmation word, so a misparse cannot email someone garbage.
            self._set_pending(
                "email",
                {"to": to, "subject": subject, "body": body, "want_send": True},
                "Confirm send.",
            )
            return (f"Ready to send to {to} — '{subject}'. "
                    "Say 'send it' to confirm, or 'cancel' to drop it.")
        ok, msg = self.services.draft_email(to, subject, body)
        if ok:
            self._set_pending(
                "email",
                {"to": to, "subject": subject, "body": body, "want_send": True},
                "Draft ready.",
            )
        return msg

    def _resolve_contact(self, target: str) -> str:
        """Turn a bare name ("raj") into an email address when Contacts knows it."""
        target = (target or "").strip()
        if "@" in target or not target:
            return target
        try:
            matches = self.services.contacts_search_items(target)
        except Exception:
            matches = []
        for c in matches or []:
            emails = c.get("emails") or []
            name = (c.get("name") or "").lower()
            if emails and (target.lower() in name or name in target.lower()):
                return emails[0]
            if emails:
                return emails[0]
        return target

    # ── Send / cancel the pending draft ─────────────────────────────────────

    def _match_send_pending(self, low: str, cmd: str) -> Optional[str]:
        if self.pending is None or self.pending.kind != "email":
            return None
        if not re.match(
            r"^(yes|yeah|yep|confirm|ok(?:ay)?|send|send it|send that|"
            r"send the (draft|email|mail)|go ahead|do it)\b",
            low,
        ):
            return None
        fields = self.pending.fields
        self.pending = None
        ok, msg = self.services.send_email_now(fields.get("to", ""), fields.get("subject", ""), fields.get("body", ""))
        return msg

    def _match_cancel_pending(self, low: str, cmd: str) -> Optional[str]:
        if self.pending is None:
            return None
        if re.match(r"^(cancel|discard|drop it|never ?mind|forget it|scrap (it|that))\b", low):
            self.pending = None
            return "Okay, dropped it, Boss."
        return None

    def _resolve_pending(self, cmd: str) -> Optional[str]:
        """Fill the missing field of the pending compose from free text."""
        p = self.pending
        if p is None:
            return None
        low = cmd.lower().strip()
        if re.match(r"^(cancel|discard|drop it|never ?mind|forget it)\b", low):
            self.pending = None
            return "Okay, dropped it, Boss."

        # A question is only owned by the input that answers it. If the user
        # starts a different command ("open chrome") while a compose is
        # pending, drop the pending request and let normal routing continue
        # rather than treating the command as an email body.
        if _NEW_COMMAND_RE.match(low) and not re.match(r"^(send|cancel|discard)\b", low):
            self.pending = None
            return None

        if p.kind == "email":
            if not p.fields.get("to"):
                # Accept a name, an address, or "to X".
                value = re.sub(r"^(to|for)\s+", "", cmd, flags=re.I).strip()
                if value:
                    p.fields["to"] = value
                    missing = self._missing_mail_field(p.fields)
                    if missing:
                        p.question = "What should the message say, Boss?"
                        return p.question
                    fields, self.pending = p.fields, None
                    return self._finish_email(fields)
            elif not p.fields.get("body"):
                p.fields["body"] = cmd.strip()
                fields, self.pending = p.fields, None
                if not fields.get("subject"):
                    fields["subject"] = fields["body"][:40]
                return self._finish_email(fields)
        return None

    def _set_pending(self, kind: str, fields: Dict[str, Any], question: str) -> None:
        import time
        self.pending = PendingRequest(kind=kind, fields=fields, question=question, created=time.time())

    # ── Meetings / calendar events ─────────────────────────────────────────

    def _match_meeting(self, low: str, cmd: str) -> Optional[str]:
        if not re.search(r"\b(schedule|book|set up|create|add|put)\b", low):
            return None
        if not re.search(r"\b(meeting|event|appointment|call|reminder)\b", low):
            return None
        if "task" in low and "meeting" not in low:
            return None

        when = parse_when(cmd)
        if when is None:
            # Keep the title around and ask for the time.
            title = strip_when(re.sub(r"^\s*(schedule|book|set up|create|add|put)\b\s*", "", cmd, flags=re.I))
            title = re.sub(r"^(a|an|the)\s+", "", title, flags=re.I).strip() or "Meeting"
            self._set_pending("event", {"summary": title}, "When should I schedule it, Boss?")
            return "When should I schedule it, Boss?"

        title = strip_when(re.sub(r"^\s*(schedule|book|set up|create|add|put)\b\s*", "", cmd, flags=re.I))
        title = re.sub(r"^(a|an|the)\s+", "", title, flags=re.I).strip() or "Meeting"
        duration = parse_duration(cmd, default=timedelta(hours=1)) or timedelta(hours=1)
        start = when
        end = start + duration
        msg = self.services.add_event(title, to_iso_local(start), to_iso_local(end))
        return msg

    # ── Tasks ──────────────────────────────────────────────────────────────

    def _match_task_add(self, low: str, cmd: str) -> Optional[str]:
        m = re.match(r"^(?:add|create|set|make)\s+(?:a\s+)?(?:task|to-?do|reminder)\s+(?:to\s+)?(.+)$", low)
        if not m:
            m = re.match(r"^(?:remind me to)\s+(.+)$", low)
        if not m:
            return None
        title = m.group(1).strip()
        due_dt = parse_when(cmd)
        due = None
        if due_dt is not None:
            due = due_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            title = strip_when(title)
        if not title:
            return "What should the task say, Boss?"
        return self.services.add_task(title, due=due)


google_command_layer = GoogleCommandLayer()
