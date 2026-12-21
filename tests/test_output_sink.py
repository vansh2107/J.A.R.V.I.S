"""Regression tests for Phase 2: OutputSink protocol & dependency decoupling."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from core.output import BufferingOutputSink, NullOutputSink, OutputSink

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_null_and_buffering_sinks_satisfy_protocol() -> None:
    assert isinstance(NullOutputSink(), OutputSink)
    assert isinstance(BufferingOutputSink(), OutputSink)


def test_buffering_sink_records_and_flushes_in_order() -> None:
    buf = BufferingOutputSink()
    buf.say("hello", "cyan", voice="male")
    buf.say_sync("world", "green", voice="female")
    recs = buf.records()
    assert len(recs) == 2
    assert recs[0].text == "hello" and recs[0].voice == "male" and recs[0].sync is False
    assert recs[1].text == "world" and recs[1].voice == "female" and recs[1].sync is True

    target = MagicMock(spec=OutputSink)
    flushed = buf.flush_to(target)
    assert flushed == 2
    assert buf.records() == []
    target.say.assert_called_once_with("hello", "cyan", voice="male")
    target.say_sync.assert_called_once_with("world", "green", voice="female")


def test_migrated_modules_no_longer_import_jarvis() -> None:
    for rel in ("awareness/learner.py", "environment_awareness/environment_manager.py"):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "from jarvis import" not in src
        assert "import jarvis" not in src


def test_learner_uses_injected_output_sink(tmp_path: Path, monkeypatch) -> None:
    from awareness.learner import JarvisLearner
    from utilities.logger import JarvisLogger

    log_file = tmp_path / "logs.json"
    entries = [{"browser": "brave", "platform": "youtube"} for _ in range(5)]
    log_file.write_text(json.dumps(entries), encoding="utf-8")
    monkeypatch.setattr(JarvisLogger, "LOG_FILE", str(log_file))

    mem = MagicMock()
    mem.last_browser = "chrome"
    mem.last_platform = "spotify"
    sink = BufferingOutputSink()

    JarvisLearner.update_preferences_from_logs(mem, output=sink)
    texts = [r.text for r in sink.records()]
    assert any("Brave" in t for t in texts)
    assert any("Youtube" in t for t in texts)
    assert mem.last_browser == "brave"
    assert mem.last_platform == "youtube"


def test_environment_manager_speaks_through_injected_sink() -> None:
    from environment_awareness.environment_manager import EnvironmentManager

    sink = BufferingOutputSink()
    mgr = EnvironmentManager(output=sink)
    ev = MagicMock(payload={"message": "Take a short break, Boss."})
    mgr._on_system_speak(ev)
    recs = sink.records()
    assert len(recs) == 1
    assert recs[0].text == "Take a short break, Boss."
    assert recs[0].sync is True
