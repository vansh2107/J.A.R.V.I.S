"""Regression tests for Phase 2 Batch 5: shared config & OutputSink in media_search."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import patch

from core.output import BufferingOutputSink

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_media_search_no_longer_imports_jarvis() -> None:
    tree = ast.parse((REPO_ROOT / "execution" / "media_search.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "jarvis"
        elif isinstance(node, ast.Import):
            assert all(a.name != "jarvis" for a in node.names)


def test_media_search_uses_config_and_injected_output_sink() -> None:
    import config  # noqa: F401
    from execution.media_search import MediaSearcher

    sink = BufferingOutputSink()
    with (
        patch("execution.media_search.SystemActions.find_media_window", return_value=(False, None, "")),
        patch("execution.media_search.SystemActions.open_url") as mock_open,
        patch("execution.media_search.MediaSearcher._minimize_media_window"),
        patch("execution.media_search.time.sleep"),
    ):
        MediaSearcher.play_song(
            "faded new tab",
            platform="spotify",
            browser_exec="brave",
            output=sink,
        )

    mock_open.assert_called_once()
    assert "open.spotify.com/search/faded" in mock_open.call_args.args[0]
    recs = sink.records()
    assert len(recs) == 1
    assert "Opening in new tab" in recs[0].text
