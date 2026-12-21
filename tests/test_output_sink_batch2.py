"""Regression tests for Phase 2 Batch 2: OutputSink migrations."""

from __future__ import annotations

import builtins
from pathlib import Path
from unittest.mock import MagicMock

from core.output import BufferingOutputSink

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_batch2_migrated_modules_do_not_import_jarvis() -> None:
    for rel in ("awareness/behavior_tracker.py", "interfaces/voice_manager.py"):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "from jarvis import" not in src
        assert "import jarvis" not in src


def test_behavior_tracker_uses_injected_output_sink(monkeypatch) -> None:
    from awareness.behavior_tracker import BehaviorTracker

    mem = MagicMock()
    mem.base_start_time = "09:00"
    mem.base_sleep_time = "23:00"
    mem.day_end_time = ""
    mem.last_active_date = "2026-01-01"
    mem.music_preferences = {"lofi": 3}
    mem.browser_usage = {"brave": 5}
    mem.day_start_time = "09:00"

    monkeypatch.setattr(BehaviorTracker, "current_time_in_minutes", staticmethod(lambda: 9 * 60))
    sink = BufferingOutputSink()
    BehaviorTracker.start_time_analysis(mem, output=sink)
    recs = sink.records()
    assert len(recs) == 1
    assert "Right on time" in recs[0].text

    sink.clear()
    BehaviorTracker.daily_insight(mem, output=sink)
    assert any("Brave" in r.text for r in sink.records())


def test_behavior_tracker_sleep_analysis_forwards_color(monkeypatch) -> None:
    from awareness.behavior_tracker import BehaviorTracker
    from utilities.colors import Colors

    mem = MagicMock()
    mem.base_sleep_time = "23:00"
    monkeypatch.setattr(BehaviorTracker, "current_time_in_minutes", staticmethod(lambda: 23 * 60))
    sink = BufferingOutputSink()
    BehaviorTracker.sleep_time_analysis(mem, output=sink)
    recs = sink.records()
    assert len(recs) == 1
    assert "Right on schedule" in recs[0].text
    assert recs[0].color == Colors.GREEN


def test_voice_manager_uses_injected_output_sink_on_missing_sr(monkeypatch) -> None:
    from interfaces.voice_manager import VoiceManager

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "speech_recognition":
            raise ImportError("missing")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    sink = BufferingOutputSink()
    result = VoiceManager.capture_voice_input(output=sink)
    assert result is None
    recs = sink.records()
    assert len(recs) == 1
    assert "Speech recognition library not found" in recs[0].text
