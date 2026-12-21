"""Regression tests for Phase 2 Batch 8: vision decoupling & sandbox output forwarding."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import patch

from core.output import BufferingOutputSink
from core.sandbox import SecureExecutionSandbox

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_vision_agent_no_longer_imports_jarvis() -> None:
    tree = ast.parse((REPO_ROOT / "vision" / "agent.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "jarvis", "vision/agent.py still imports from jarvis"
        elif isinstance(node, ast.Import):
            assert all(a.name != "jarvis" for a in node.names), "vision/agent.py still imports jarvis"


def test_sandbox_play_song_forwards_registered_output_sink() -> None:
    sink = BufferingOutputSink()
    old = SecureExecutionSandbox._output_sink
    try:
        SecureExecutionSandbox.set_output_sink(sink)
        with patch("execution.media_search.MediaSearcher.play_song") as mock_play:
            ok = SecureExecutionSandbox.execute_action(
                "play_song",
                {"song": "faded", "platform": "youtube", "browser": "brave"},
            )
        assert ok is True
        mock_play.assert_called_once_with(
            "faded",
            platform="youtube",
            browser_exec="brave",
            output=sink,
        )
    finally:
        SecureExecutionSandbox.set_output_sink(old)
