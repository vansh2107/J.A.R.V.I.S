"""Regression tests for Phase 2 Batch 7: sandbox & launcher decoupling."""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import MagicMock

from core.sandbox import SecureExecutionSandbox

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_batch7_migrated_modules_no_longer_import_jarvis() -> None:
    for rel in ("core/sandbox.py", "modules/launcher.py"):
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "jarvis", f"{rel} still imports from jarvis"
            elif isinstance(node, ast.Import):
                assert all(a.name != "jarvis" for a in node.names), f"{rel} still imports jarvis"


def test_sandbox_screenshot_uses_injected_handler() -> None:
    mock_shot = MagicMock()
    old = SecureExecutionSandbox._screenshot_handler
    try:
        SecureExecutionSandbox.set_screenshot_handler(mock_shot)
        assert SecureExecutionSandbox.execute_action("screenshot", {}) is True
        mock_shot.assert_called_once()
    finally:
        SecureExecutionSandbox.set_screenshot_handler(old)


def test_sandbox_screenshot_returns_false_without_handler() -> None:
    old = SecureExecutionSandbox._screenshot_handler
    try:
        SecureExecutionSandbox.set_screenshot_handler(None)
        assert SecureExecutionSandbox.execute_action("screenshot", {}) is False
    finally:
        SecureExecutionSandbox.set_screenshot_handler(old)
