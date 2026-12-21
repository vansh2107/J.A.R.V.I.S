"""Regression tests for Phase 2 Batch 6: consolidated decoupling off jarvis.py."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import patch

from core.output import BufferingOutputSink

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_batch6_migrated_modules_no_longer_import_jarvis() -> None:
    targets = (
        "modules/proactive_intelligence.py",
        "automation/executor.py",
        "cognition/intent_router.py",
    )
    for rel in targets:
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "jarvis", f"{rel} still imports from jarvis"
            elif isinstance(node, ast.Import):
                assert all(a.name != "jarvis" for a in node.names), f"{rel} still imports jarvis"


def test_intent_router_ollama_fallback_uses_injected_output_sink() -> None:
    import config  # noqa: F401
    from cognition.intent_router import IntentRouter

    sink = BufferingOutputSink()
    with patch("core.http_service.CentralHTTPService.post", side_effect=RuntimeError("offline")):
        out = IntentRouter._ollama_fallback("hello", is_intent=True, output=sink)

    assert out == {"type": "fallback", "confidence": 0}
    recs = sink.records()
    assert len(recs) == 1
    assert "Ollama" in recs[0].text
