"""Regression tests for Task 0.2: confirmed runtime correctness bugs."""

from __future__ import annotations

import ast
import typing
from pathlib import Path
from unittest.mock import MagicMock, patch

from core import startup_guard

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_no_f821_undefined_names_in_fixed_modules() -> None:
    """Modules fixed for F821 must parse and resolve typing annotations cleanly."""
    import veronica.di as vdi
    import veronica.logging as vlog

    assert "Optional" in vars(vdi)
    assert "Optional" in vars(vlog)
    # get_type_hints would raise NameError if Optional were missing.
    hints_di = typing.get_type_hints(vdi.VeronicaDI)
    assert "_instance" in hints_di
    hints_log = typing.get_type_hints(vlog.VeronicaLogger)
    assert "_logger" in hints_log

    vision_src = (REPO_ROOT / "vision" / "actions.py").read_text(encoding="utf-8")
    tree = ast.parse(vision_src)
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert "logging" in imported


def test_startup_guard_forwards_voice_argument() -> None:
    mock_say = MagicMock()
    mock_orch = MagicMock()
    mock_orch.is_boot_complete.return_value = True

    old_say = startup_guard._original_jarvis_say
    try:
        startup_guard._original_jarvis_say = mock_say
        with patch("core.startup_orchestrator.startup_orchestrator", mock_orch):
            startup_guard._guarded_jarvis_say("Hello Boss", "\x1b[36m", voice="female")
        mock_say.assert_called_once_with("Hello Boss", "\x1b[36m", "female")
    finally:
        startup_guard._original_jarvis_say = old_say


def test_jarvis_realtime_fallback_has_no_duplicate_else_branch() -> None:
    src = (REPO_ROOT / "jarvis.py").read_text(encoding="utf-8")
    marker = "if not rt_response:"
    idx = src.index(marker)
    snippet = src[idx : idx + 500]
    assert "else:" not in snippet.split("Post-execution suggestion")[0]


def test_jarvis_headless_run_calls_stop_in_finally() -> None:
    src = (REPO_ROOT / "jarvis.py").read_text(encoding="utf-8")
    run_idx = src.index("if args.run:")
    block = src[run_idx : run_idx + 600]
    assert "finally:" in block
    assert "_jarvis.stop()" in block
    assert "sys.exit(0)" in block
    assert block.index("_jarvis.stop()") < block.index("sys.exit(0)")
