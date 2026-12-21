"""Offline tests for the integrations.google package.

No live Google API is contacted: the discovery service objects returned by
``auth.get_service`` are mocked, so we exercise the ported logic (response
shaping, error handling, scope wiring, facade formatting) purely in-process.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from integrations.google import auth

# ── Scope / token wiring ──────────────────────────────────────────────────────


def test_all_seven_scope_keys_present():
    assert set(auth.SCOPES) == {"gmail", "calendar", "contacts", "docs", "tasks", "drive", "youtube"}


def test_gmail_scopes_match_source():
    assert "https://www.googleapis.com/auth/gmail.modify" in auth.SCOPES["gmail"]
    assert "https://www.googleapis.com/auth/gmail.settings.basic" in auth.SCOPES["gmail"]


def test_drive_scope_covers_sheets():
    # Drive + Sheets share one token in the source project.
    assert "https://www.googleapis.com/auth/drive.file" in auth.SCOPES["drive"]
    assert "https://www.googleapis.com/auth/spreadsheets" in auth.SCOPES["drive"]


def test_unknown_scope_key_raises():
    with pytest.raises(KeyError):
        auth.get_credentials("not_a_real_api")


def test_valid_cached_token_is_reused_without_network():
    # A token file whose creds report valid must be returned as-is, no refresh.
    creds = MagicMock()
    creds.valid = True
    creds.expired = False
    with patch.object(auth, "Credentials") as MockCreds, patch.object(auth.Path, "exists", return_value=True):
        MockCreds.from_authorized_user_file.return_value = creds
        out = auth.get_credentials("gmail")
    assert out is creds
    creds.refresh.assert_not_called()


# ── Facade formatting (service.py) with mocked API modules ────────────────────


def test_unread_email_summary_empty():
    from integrations.google import service

    with patch.object(service.gmail, "list_unread", return_value=[]):
        assert "clear" in service.google_services.unread_email_summary()


def test_unread_email_summary_shapes_top_three():
    from integrations.google import service

    items = [
        {"from": "Alice <a@x.com>", "subject": "Hello", "date": "d", "id": "1"},
        {"from": "Bob <b@x.com>", "subject": "Hi", "date": "d", "id": "2"},
        {"from": "Cyd <c@x.com>", "subject": "Yo", "date": "d", "id": "3"},
    ]
    with patch.object(service.gmail, "list_unread", return_value=items):
        msg = service.google_services.unread_email_summary()
    assert "3" in msg and "Alice" in msg and "Hello" in msg


def test_unread_email_count_returns_int():
    from integrations.google import service

    with patch.object(service.gmail, "unread_count", return_value=7):
        assert service.google_services.unread_email_count() == 7


def test_unread_email_count_none_on_failure():
    from integrations.google import service

    with patch.object(service.gmail, "unread_count", side_effect=RuntimeError("boom")):
        assert service.google_services.unread_email_count() is None


def test_facade_never_raises_on_api_error():
    # Every facade method must swallow exceptions and return a spoken string.
    from integrations.google import service

    gs = service.google_services
    with (
        patch.object(service.gmail, "list_unread", side_effect=RuntimeError("x")),
        patch.object(service.calendar_api, "list_events", side_effect=RuntimeError("x")),
        patch.object(service.contacts, "search_contacts", side_effect=RuntimeError("x")),
        patch.object(service.tasks, "list_tasks", side_effect=RuntimeError("x")),
    ):
        assert "couldn't" in gs.list_unread().lower() or "Sorry" in gs.list_unread()
        assert isinstance(gs.calendar_summary(), str)
        assert isinstance(gs.search_contacts("bob"), str)
        assert isinstance(gs.tasks_summary(), str)


def test_calendar_summary_no_events():
    from integrations.google import service

    with patch.object(service.calendar_api, "list_events", return_value=[]):
        assert "No events" in service.google_services.calendar_summary()


def test_calendar_summary_lists_events():
    from integrations.google import service

    events = [
        {"summary": "Standup", "start": "2026-12-20T09:00:00+05:30", "end": "", "location": "", "id": "e1"}
    ]
    with patch.object(service.calendar_api, "list_events", return_value=events):
        msg = service.google_services.calendar_summary()
    assert "Standup" in msg and "1 event" in msg


def test_tasks_summary_filters_completed():
    from integrations.google import service

    items = [
        {"title": "open one", "status": "needsAction", "due": "2026-12-20"},
        {"title": "done one", "status": "completed", "due": ""},
    ]
    with patch.object(service.tasks, "list_tasks", return_value=items):
        msg = service.google_services.tasks_summary()
    assert "open one" in msg and "done one" not in msg


def test_send_email_success_message():
    from integrations.google import service

    with patch.object(service.gmail, "send_message", return_value={"id": "m1"}):
        assert "sent" in service.google_services.send_email("a@b.com", "s", "body").lower()


# ── gmail.py response shaping with a mocked service ───────────────────────────


def test_gmail_list_unread_shaping():
    from integrations.google import gmail

    svc = MagicMock()
    # list() -> one message id
    svc.users().messages().list().execute.return_value = {"messages": [{"id": "m1"}]}
    # get() -> metadata with headers
    svc.users().messages().get().execute.return_value = {
        "id": "m1",
        "threadId": "t1",
        "snippet": "snip",
        "payload": {
            "headers": [
                {"name": "Subject", "value": "Test subj"},
                {"name": "From", "value": "Me <me@x.com>"},
                {"name": "Date", "value": "today"},
            ]
        },
    }
    with patch.object(gmail, "_gmail", return_value=svc):
        out = gmail.list_unread()
    assert out[0]["subject"] == "Test subj"
    assert out[0]["id"] == "m1"


def test_gmail_extract_text_walks_mime():
    import base64

    from integrations.google import gmail

    body = base64.urlsafe_b64encode(b"hello world").decode()
    payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": body}},
        ],
    }
    assert gmail._extract_text(payload) == "hello world"


# ── contacts.py chaining sanity (the bug class we fixed during the port) ───────


def test_contacts_uses_people_resource_methods_directly():
    # _people() returns the people resource; calls must be .connections()/.searchContacts
    # directly, NOT .people().connections(). Import the module and confirm the
    # source text no longer double-chains .people().
    import inspect

    from integrations.google import contacts

    src = inspect.getsource(contacts)
    assert ".people().connections()" not in src
    assert ".people().searchContacts" not in src
    assert "_people().people()" not in src
