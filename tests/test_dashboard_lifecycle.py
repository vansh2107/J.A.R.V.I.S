"""Regression tests for Task 0.3: dashboard WebSocket route & shutdown lifecycle."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_index_js_connects_to_prefixed_dashboard_ws() -> None:
    src = (REPO_ROOT / "dashboard" / "static" / "index.js").read_text(encoding="utf-8")
    assert "/dashboard/ws" in src
    assert "${wsHost}/ws`" not in src


def test_dashboard_lifespan_starts_and_stops_broadcast_bridge() -> None:
    from dashboard.manager import DashboardManager

    mgr = DashboardManager(port=0)
    assert mgr.bridge._running is False
    with TestClient(mgr.app):
        assert mgr.bridge._running is True
        assert mgr.bridge._broadcast_task is not None
    assert mgr.bridge._running is False
    assert mgr.bridge._broadcast_task is None


def test_dashboard_stop_unsubscribes_and_signals_server_exit() -> None:
    from core.conversation_bus import conversation_bus
    from dashboard.manager import DashboardManager

    mgr = DashboardManager(port=0)
    before = len(conversation_bus._subscribers)
    mgr._wire_conversation()
    assert len(conversation_bus._subscribers) == before + 1

    # Calling _wire_conversation again must not leak duplicate subscribers.
    mgr._wire_conversation()
    assert len(conversation_bus._subscribers) == before + 1

    fake_server = MagicMock(should_exit=False)
    mgr._server = fake_server
    mgr.stop()

    assert fake_server.should_exit is True
    assert mgr._turn_cb is None
    assert len(conversation_bus._subscribers) == before
