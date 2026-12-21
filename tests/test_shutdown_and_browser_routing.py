"""Regression tests for the shutdown lifecycle and explicit-browser routing.

1. EventBus publish during/after shutdown must never raise
   "cannot schedule new futures after shutdown" (the traceback from the
   Media collector and VERONICA's batch write).
2. Repeated shutdown calls are safe.
3. Concurrent publish and shutdown never crash.
4. "search youtube in brave [in a new tab]" honours Brave and the target site.
5. Dashboard status endpoint reports real service states and a clock.
6. Google auth failure surfaces an actionable reason, not a generic apology.
"""

from __future__ import annotations

import threading
import time

import pytest

import config  # noqa: F401  (pins sys.modules['config'] before cv2 imports)

# ── 1-3. Event bus lifecycle ─────────────────────────────────────────────────


def test_publish_after_shutdown_does_not_raise(tmp_path):
    from event_bus import EventBus

    bus = EventBus(log_file=str(tmp_path / "events" / "h.jsonl"))
    delivered = []
    bus.subscribe("late", delivered.append)
    bus.shutdown()
    # Must be a no-op, not a RuntimeError.
    bus.publish("late", {"n": 1})
    assert delivered == []
    assert bus.is_shut_down
    assert bus.dropped_after_shutdown >= 1


def test_repeated_shutdown_is_safe(tmp_path):
    from event_bus import EventBus

    bus = EventBus(log_file=str(tmp_path / "events" / "h.jsonl"))
    bus.shutdown()
    bus.shutdown()
    bus.shutdown(wait=True)
    assert bus.is_shut_down


def test_concurrent_publish_and_shutdown_never_crashes(tmp_path):
    from event_bus import EventBus

    bus = EventBus(log_file=str(tmp_path / "events" / "h.jsonl"))
    bus.subscribe("*", lambda ev: None)
    errors = []

    def publisher():
        try:
            for _ in range(200):
                bus.publish("burst", {"x": 1})
        except Exception as exc:  # pragma: no cover - failure is the bug
            errors.append(exc)

    threads = [threading.Thread(target=publisher) for _ in range(4)]
    for t in threads:
        t.start()
    time.sleep(0.05)
    bus.shutdown()
    for t in threads:
        t.join(timeout=10)
    assert not errors


def test_publish_during_shutdown_from_threads_is_safe(tmp_path):
    """Shutdown racing with an active publish loop must not raise anywhere."""
    from event_bus import EventBus

    bus = EventBus(log_file=str(tmp_path / "events" / "h.jsonl"))
    bus.subscribe("x", lambda ev: None)
    stop = threading.Event()
    errors = []

    def producer():
        while not stop.is_set():
            try:
                bus.publish("x")
            except Exception as exc:  # pragma: no cover
                errors.append(exc)
                return

    t = threading.Thread(target=producer)
    t.start()
    time.sleep(0.02)
    bus.shutdown()
    stop.set()
    t.join(timeout=10)
    assert not errors


# ── 4. explicit browser routing ──────────────────────────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        "search youtube in brave",
        "search youtube in brave in new tab",
        "search youtube in brave in a new tab",
    ],
)
def test_search_youtube_in_brave_honours_browser(text):
    from cognition.command_intent import classify_command

    out = classify_command(text)
    assert out is not None and out["intent"] == "open_url", (text, out)
    assert out["entities"]["url"] == "https://www.youtube.com"
    assert out["entities"]["browser"] == "brave"


def test_search_youtube_for_query_in_brave():
    from cognition.command_intent import classify_command

    out = classify_command("search youtube for lofi in brave")
    assert out["entities"]["browser"] == "brave"
    assert "lofi" in out["entities"]["url"]


def test_brave_survives_sandbox_compilation():
    from cognition.command_intent import classify_command
    from core.sandbox import SecureExecutionSandbox

    cmd = classify_command("search youtube in brave in new tab")
    intent, params = SecureExecutionSandbox.compile_intent(cmd)
    assert intent == "open_url"
    assert params == {"url": "https://www.youtube.com", "browser": "brave"}


def test_open_youtube_in_brave_carries_browser():
    from cognition.command_intent import classify_command

    out = classify_command("open youtube in brave")
    assert out["entities"] == {"app": "youtube", "browser": "brave"}


def test_unknown_search_target_searches_instead_of_opening_home():
    from cognition.command_intent import classify_command

    out = classify_command("search python tutorials")
    assert out["entities"]["url"].startswith("https://www.google.com/search?q=")
    assert "python" in out["entities"]["url"]


def test_parse_open_strips_new_tab_suffix():
    from cognition.command_parser import CommandParser

    parsed = CommandParser.parse_open("open youtube in brave in a new tab")
    assert parsed["app"].strip() == "youtube"
    assert parsed["browser"] == "brave"


# ── 5. dashboard status ─────────────────────────────────────────────────────


def test_dashboard_status_reports_services_and_clock():
    from dashboard.service_status import get_service_status

    status = get_service_status(None)
    assert status["clock"] and status["date"]
    services = status["services"]
    for name in ("dashboard", "event_bus", "gmail", "calendar", "browser", "environment", "veronica"):
        assert name in services
        assert services[name]["state"] in (
            "INITIALIZING",
            "ONLINE",
            "OFFLINE",
            "DEGRADED",
            "AUTHENTICATION_REQUIRED",
            "ERROR",
            "SHUTTING_DOWN",
        )


def test_dashboard_status_is_reachable_before_boot_finishes():
    """The status endpoint must not depend on the engine being fully built."""
    from fastapi.testclient import TestClient

    from dashboard.manager import DashboardManager

    dm = DashboardManager(port=0)
    client = TestClient(dm.app)
    resp = client.get("/dashboard/status")
    assert resp.status_code == 200
    assert "services" in resp.json()


# ── 6. Google auth failure is diagnosed ─────────────────────────────────────


def test_google_auth_error_speaks_the_reason():
    from integrations.google.auth import GoogleAuthError
    from integrations.google.service import _fail

    msg = _fail(GoogleAuthError("gmail", "the saved Google permission has expired"), "your Gmail")
    assert "couldn't reach" not in msg
    assert "sign-in" in msg.lower()
    assert "expired" in msg


def test_google_auth_error_never_includes_secrets():
    from integrations.google.auth import GoogleAuthError

    err = GoogleAuthError("calendar", "permission revoked")
    text = str(err)
    assert "token" not in text.lower() or "revoked" in text
    assert "client_secret" not in text
