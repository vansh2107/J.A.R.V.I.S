"""Regression tests for Phase 2 Batch 4: FRIDAY voice OutputSink injection."""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path

from core.output import BufferingOutputSink

REPO_ROOT = Path(__file__).resolve().parent.parent
FRIDAY_DIR = str(REPO_ROOT / "FRIDAY")


def _import_friday_voice():
    if FRIDAY_DIR not in sys.path:
        sys.path.insert(0, FRIDAY_DIR)
    from friday_core import friday_voice

    return friday_voice


def test_friday_voice_no_longer_imports_jarvis() -> None:
    src = (REPO_ROOT / "FRIDAY" / "friday_core" / "friday_voice.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "jarvis"
        elif isinstance(node, ast.Import):
            assert all(a.name != "jarvis" for a in node.names)


def test_friday_voice_forwards_text_color_and_female_voice_blocking() -> None:
    fv = _import_friday_voice()
    sink = BufferingOutputSink()
    old = fv._output_sink
    try:
        fv.set_output_sink(sink)
        fv.friday_jarvis_say("  Phone connected.  ", blocking=True)
        recs = sink.records()
        assert len(recs) == 1
        assert recs[0].text == "Phone connected."
        assert recs[0].voice == "female"
        assert recs[0].sync is False
    finally:
        fv.set_output_sink(old)


def test_friday_voice_async_dispatches_to_injected_sink() -> None:
    fv = _import_friday_voice()
    sink = BufferingOutputSink()
    fv.friday_jarvis_say("Battery at 80%", blocking=False, output=sink)
    deadline = time.time() + 2.0
    while not sink.records() and time.time() < deadline:
        time.sleep(0.02)
    recs = sink.records()
    assert len(recs) == 1
    assert recs[0].text == "Battery at 80%"
    assert recs[0].voice == "female"


def test_friday_voice_missing_sink_logs_without_crash(caplog) -> None:
    fv = _import_friday_voice()
    old = fv._output_sink
    try:
        fv.set_output_sink(None)
        with caplog.at_level("WARNING", logger="friday.voice"):
            fv.friday_jarvis_say("Hello", blocking=True)
        assert any("not configured" in r.message for r in caplog.records)
    finally:
        fv.set_output_sink(old)
