"""Tests for the voice toggle shared by the HUD mic button and the web dashboard.

The microphone and speech recognition are mocked: these tests verify the
control flow (toggle on/off, phrase dispatch, error recovery, TTS self-echo
guard) and the dashboard endpoints, never real audio.
"""

from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock

import pytest


class _FakeContinuousManager:
    """Stand-in for VoiceInputManager used by the dashboard endpoint tests."""

    def __init__(self, start_result=True):
        self.is_continuous = False
        self._start_result = start_result
        self.on_result = None

    def toggle_continuous(self, on_result, on_error=None):
        self.on_result = on_result
        if self.is_continuous:
            self.is_continuous = False
            return False
        if not self._start_result:
            return False
        self.is_continuous = True
        return True


# ── VoiceInputManager.start_continuous / stop_continuous ───────────────────

@pytest.fixture()
def manager(monkeypatch):
    from modules.voice_input import VoiceInputManager
    VoiceInputManager._instance = None          # fresh singleton per test
    mgr = VoiceInputManager()
    phrases = iter(["open chrome", "pause the music"])

    def fake_capture():
        try:
            return next(phrases)
        except StopIteration:
            # No more fake speech: block until toggled off.
            mgr._continuous_stop.wait(timeout=5)
            return None

    monkeypatch.setattr(mgr, "_do_capture", fake_capture)
    monkeypatch.setattr("modules.voice_input._tts_busy", lambda: False)
    yield mgr
    mgr.stop_continuous()
    time.sleep(0.05)
    VoiceInputManager._instance = None


def test_start_continuous_dispatches_each_phrase(manager):
    seen = []
    got_two = threading.Event()

    def on_result(text):
        seen.append(text)
        if len(seen) == 2:
            got_two.set()

    assert manager.start_continuous(on_result=on_result) is True
    assert manager.is_continuous is True
    assert got_two.wait(timeout=5)
    assert seen == ["open chrome", "pause the music"]


def test_stop_continuous_ends_the_loop(manager):
    manager.start_continuous(on_result=lambda _t: None)
    assert manager.is_continuous is True
    manager.stop_continuous()
    deadline = time.time() + 5
    while manager.is_active and time.time() < deadline:
        time.sleep(0.02)
    assert manager.is_active is False
    assert manager.is_continuous is False


def test_second_start_is_refused_while_running(manager):
    manager.start_continuous(on_result=lambda _t: None)
    assert manager.start_continuous(on_result=lambda _t: None) is False


def test_toggle_flips_state(manager):
    assert manager.toggle_continuous(on_result=lambda _t: None) is True
    assert manager.toggle_continuous(on_result=lambda _t: None) is False


def test_error_keeps_loop_alive_and_reports(manager, monkeypatch):
    calls = {"n": 0}
    errors = []
    recovered = threading.Event()

    def flaky_capture():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("mic unavailable")
        recovered.set()
        manager._continuous_stop.wait(timeout=5)
        return None

    monkeypatch.setattr(manager, "_do_capture", flaky_capture)
    manager.start_continuous(
        on_result=lambda _t: None,
        on_error=errors.append,
    )
    assert recovered.wait(timeout=5)
    assert errors == ["mic unavailable"]
    assert manager.is_continuous is True


def test_waits_for_tts_before_listening(manager, monkeypatch):
    order = []
    busy = threading.Event()
    busy.set()

    def fake_busy():
        order.append("busy" if busy.is_set() else "free")
        return busy.is_set()

    monkeypatch.setattr("modules.voice_input._tts_busy", fake_busy)
    original_capture = manager._do_capture

    def capture():
        order.append("capture")
        return original_capture()

    monkeypatch.setattr(manager, "_do_capture", capture)
    manager.start_continuous(on_result=lambda _t: None)
    time.sleep(0.3)
    assert "capture" not in order          # still speaking → never listens
    busy.clear()
    deadline = time.time() + 5
    while "capture" not in order and time.time() < deadline:
        time.sleep(0.02)
    assert "capture" in order


# ── Dashboard endpoints ───────────────────────────────────────────────────────

@pytest.fixture()
def dashboard(monkeypatch):
    from fastapi.testclient import TestClient
    import modules.voice_input as vi
    from dashboard.manager import DashboardManager

    fake = _FakeContinuousManager()
    monkeypatch.setattr(vi, "voice_manager", fake)
    dm = DashboardManager(port=8099)
    engine = MagicMock()
    dm._jarvis_engine = engine
    return TestClient(dm.app), fake, engine


def test_voice_toggle_endpoint_starts_and_stops(dashboard):
    client, fake, engine = dashboard
    r = client.post("/dashboard/voice/toggle").json()
    assert r == {"ok": True, "listening": True}
    assert fake.is_continuous is True
    r = client.post("/dashboard/voice/toggle").json()
    assert r == {"ok": True, "listening": False}
    assert fake.is_continuous is False


def test_voice_status_endpoint(dashboard):
    client, fake, engine = dashboard
    assert client.get("/dashboard/voice/status").json()["listening"] is False
    fake.is_continuous = True
    assert client.get("/dashboard/voice/status").json()["listening"] is True


def test_recognised_speech_routes_into_engine(dashboard):
    client, fake, engine = dashboard
    client.post("/dashboard/voice/toggle")
    fake.on_result("play some jazz")
    deadline = time.time() + 5
    while not engine.handle_command.called and time.time() < deadline:
        time.sleep(0.02)
    engine.handle_command.assert_called_once_with("play some jazz")


def test_toggle_refused_when_engine_missing(monkeypatch):
    from fastapi.testclient import TestClient
    import modules.voice_input as vi
    from dashboard.manager import DashboardManager

    fake = _FakeContinuousManager()
    monkeypatch.setattr(vi, "voice_manager", fake)
    client = TestClient(DashboardManager(port=8098).app)   # no _jarvis_engine
    r = client.post("/dashboard/voice/toggle").json()
    assert r["ok"] is False
    assert fake.is_continuous is False


def test_mic_busy_reports_failure(monkeypatch):
    from fastapi.testclient import TestClient
    import modules.voice_input as vi
    from dashboard.manager import DashboardManager

    fake = _FakeContinuousManager(start_result=False)
    monkeypatch.setattr(vi, "voice_manager", fake)
    dm = DashboardManager(port=8097)
    dm._jarvis_engine = MagicMock()
    r = TestClient(dm.app).post("/dashboard/voice/toggle").json()
    assert r == {"ok": True, "listening": False}
