"""Gmail API integration for JARVIS: list, read, send, draft, label.

Ported from the Automation Hub's ``auto/gmail/gmail_client.py``. The CLI
``_main`` entry point is dropped — JARVIS calls these functions directly.
"""

from __future__ import annotations

import base64
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from typing import List, Optional

from googleapiclient.errors import HttpError

from .auth import get_service


def _gmail():
    return get_service("gmail", "gmail", "v1")


def list_unread(max_results: int = 10) -> list:
    """Return metadata for unread inbox messages."""
    service = _gmail()
    resp = (
        service.users()
        .messages()
        .list(userId="me", q="is:unread in:inbox", maxResults=max_results)
        .execute()
    )
    messages = resp.get("messages", [])
    results = []
    for msg in messages:
        meta = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=msg["id"],
                format="metadata",
                metadataHeaders=["Subject", "From", "Date"],
            )
            .execute()
        )
        headers = {h["name"]: h["value"] for h in meta["payload"].get("headers", [])}
        results.append(
            {
                "id": meta["id"],
                "thread_id": meta.get("threadId"),
                "subject": headers.get("Subject", "(no subject)"),
                "from": headers.get("From", ""),
                "date": headers.get("Date", ""),
                "snippet": meta.get("snippet", ""),
            }
        )
    return results


def read_message(message_id: str) -> dict:
    """Return a full message: headers plus decoded plain-text body."""
    service = _gmail()
    msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()
    headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
    body = _extract_text(msg.get("payload", {}))
    return {
        "id": msg["id"],
        "thread_id": msg.get("threadId"),
        "subject": headers.get("Subject", "(no subject)"),
        "from": headers.get("From", ""),
        "to": headers.get("To", ""),
        "date": headers.get("Date", ""),
        "body": body,
    }


def _extract_text(payload: dict) -> str:
    """Walk the MIME tree and return the first text/plain part found."""
    if payload.get("mimeType") == "text/plain":
        data = payload.get("body", {}).get("data")
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        text = _extract_text(part)
        if text:
            return text
    return ""


def _build_message(
    to: str,
    subject: str,
    body: str,
    attachment_paths: Optional[List[str]] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None,
) -> EmailMessage:
    """Build an EmailMessage with optional file attachments and reply headers."""
    message = EmailMessage()
    message.set_content(body)
    message["To"] = parseaddr(to)[1]
    message["Subject"] = subject
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
    if references:
        message["References"] = references
    for path in attachment_paths or []:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Attachment not found: {p}")
        maintype, _, subtype = (p.suffix.lstrip(".").lower() or "octet-stream").partition("+")
        if maintype == "pdf":
            maintype, subtype = "application", "pdf"
        else:
            maintype = "application"
        message.add_attachment(
            p.read_bytes(),
            maintype=maintype,
            subtype=subtype or "octet-stream",
            filename=p.name,
        )
    return message


def _encode(message: EmailMessage) -> str:
    return base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")


def send_message(
    to: str,
    subject: str,
    body: str,
    attachment_paths: Optional[List[str]] = None,
    thread_id: Optional[str] = None,
) -> dict:
    """Send a plain-text email (optionally with attachments) and return the response."""
    message = _build_message(to, subject, body, attachment_paths)
    raw = _encode(message)
    service = _gmail()
    body_payload: dict = {"raw": raw}
    if thread_id:
        body_payload["threadId"] = thread_id
    return service.users().messages().send(userId="me", body=body_payload).execute()


def create_draft(
    to: str,
    subject: str,
    body: str,
    attachment_paths: Optional[List[str]] = None,
    thread_id: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None,
) -> dict:
    """Create a draft reply (optionally with attachments) in an existing thread."""
    message = _build_message(to, subject, body, attachment_paths, in_reply_to, references)
    body_payload: dict = {"message": {"raw": _encode(message)}}
    if thread_id:
        body_payload["message"]["threadId"] = thread_id
    service = _gmail()
    return service.users().drafts().create(userId="me", body=body_payload).execute()


def list_drafts() -> list:
    """Return metadata for existing drafts."""
    service = _gmail()
    resp = service.users().drafts().list(userId="me", maxResults=25).execute()
    results = []
    for d in resp.get("drafts", []):
        msg = d.get("message", {})
        headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
        results.append(
            {
                "id": d["id"],
                "thread_id": msg.get("threadId"),
                "to": headers.get("To", ""),
                "subject": headers.get("Subject", ""),
                "snippet": msg.get("snippet", ""),
            }
        )
    return results


def delete_draft(draft_id: str) -> None:
    """Delete a draft by its draft id."""
    _gmail().users().drafts().delete(userId="me", id=draft_id).execute()


def apply_label(message_id: str, label_name: str) -> dict:
    """Apply a label by name, creating it if it does not exist."""
    service = _gmail()
    labels = service.users().labels().list(userId="me").execute().get("labels", [])
    label_id = next((lbl["id"] for lbl in labels if lbl["name"] == label_name), None)
    if label_id is None:
        created = (
            service.users()
            .labels()
            .create(userId="me", body={"name": label_name, "labelListVisibility": "labelShow",
                                       "messageListVisibility": "show"})
            .execute()
        )
        label_id = created["id"]
    return (
        service.users()
        .messages()
        .modify(userId="me", id=message_id, body={"addLabelIds": [label_id]})
        .execute()
    )


def get_profile() -> dict:
    """Return the authenticated user's profile (used to verify auth)."""
    return _gmail().users().getProfile(userId="me").execute()


def unread_count(max_results: int = 100) -> int:
    """Convenience: number of unread inbox messages (capped at max_results)."""
    return len(list_unread(max_results=max_results))