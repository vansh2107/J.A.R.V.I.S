"""Regression tests for Phase 2 Batch 3: whatsapp_listener & self_healing decoupling."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from core.output import BufferingOutputSink

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_batch3_migrated_modules_no_longer_import_jarvis() -> None:
    import ast

    for rel in ("modules/whatsapp_listener.py", "core/self_healing.py"):
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "jarvis", f"{rel} still imports from jarvis"
            elif isinstance(node, ast.Import):
                assert all(a.name != "jarvis" for a in node.names), f"{rel} still imports jarvis"


def test_whatsapp_listener_uses_injected_output_sink() -> None:
    from modules import whatsapp_listener as wl

    sink = BufferingOutputSink()
    old = wl._output_sink
    try:
        wl.set_output_sink(sink)
        wl._say("New WhatsApp message")
        recs = sink.records()
        assert len(recs) == 1
        assert recs[0].text == "New WhatsApp message"
        assert recs[0].sync is True
    finally:
        wl.set_output_sink(old)


def test_self_healing_notify_uses_engine_output_sink() -> None:
    from core.self_healing import SelfHealingEngine

    sink = BufferingOutputSink()
    eng = MagicMock()
    eng.output_sink = sink

    sh = SelfHealingEngine()
    sh._jarvis_engine = eng
    with patch("core.startup_orchestrator.startup_orchestrator.is_boot_complete", return_value=True):
        sh._notify_user("Watchdog recovered service.")

    recs = sink.records()
    assert len(recs) == 1
    assert recs[0].text == "Watchdog recovered service."
    assert recs[0].sync is False
