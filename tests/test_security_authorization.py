"""Regression tests for Task 0.1: tiered sandbox authorization & FRIDAY config root."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.sandbox import SecureExecutionSandbox as Sandbox

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("verb", ["mute", "unmute", "volume_up", "volume_down", "set_volume"])
def test_low_risk_audio_verbs_do_not_require_approval(verb: str) -> None:
    params = {"action": verb, "level": 40} if verb == "set_volume" else {"action": verb}
    assert Sandbox.requires_approval("system_action", params) is False


@pytest.mark.parametrize("verb", ["lock", "sleep", "shutdown"])
def test_high_risk_system_verbs_require_approval(verb: str) -> None:
    assert Sandbox.requires_approval("system_action", {"action": verb}) is True


def test_close_app_and_unknown_actions_require_approval() -> None:
    assert Sandbox.requires_approval("close_app", {"app": "notepad"}) is True
    assert Sandbox.requires_approval("unknown_future_action", {}) is True


@pytest.mark.parametrize("action", ["open_app", "open_url", "play_song", "screenshot"])
def test_non_privileged_actions_do_not_require_approval(action: str) -> None:
    assert Sandbox.requires_approval(action, {}) is False


def test_privileged_action_fails_closed_without_handler_or_token() -> None:
    Sandbox.set_approval_handler(None)
    with patch("subprocess.Popen") as mock_popen:
        assert Sandbox.execute_action("system_action", {"action": "lock"}) is False
        mock_popen.assert_not_called()


def test_privileged_action_fails_closed_when_handler_denies() -> None:
    Sandbox.set_approval_handler(lambda act, p: False)
    try:
        with patch("subprocess.Popen") as mock_popen:
            assert Sandbox.execute_action("system_action", {"action": "lock"}) is False
            mock_popen.assert_not_called()
    finally:
        Sandbox.set_approval_handler(None)


def test_single_use_approval_token_allows_once_and_rejects_replay() -> None:
    Sandbox.set_approval_handler(lambda act, p: False)
    params = {"action": "lock"}
    token = Sandbox.issue_approval_token("system_action", params)
    try:
        with patch("subprocess.Popen") as mock_popen:
            assert Sandbox.execute_action("system_action", params, approval_token=token) is True
            assert mock_popen.call_count == 1
            # Replaying the exact same token must be rejected.
            assert Sandbox.execute_action("system_action", params, approval_token=token) is False
            assert mock_popen.call_count == 1
    finally:
        Sandbox.set_approval_handler(None)


def test_approval_token_rejects_mismatched_action_or_params() -> None:
    Sandbox.set_approval_handler(lambda act, p: False)
    token = Sandbox.issue_approval_token("system_action", {"action": "lock"})
    try:
        with patch("subprocess.Popen") as mock_popen:
            assert Sandbox.execute_action("system_action", {"action": "sleep"}, approval_token=token) is False
            mock_popen.assert_not_called()
    finally:
        Sandbox.set_approval_handler(None)


def test_approval_token_rejects_expired_token() -> None:
    Sandbox.set_approval_handler(lambda act, p: False)
    token = Sandbox.issue_approval_token("system_action", {"action": "lock"}, ttl=-1.0)
    try:
        with patch("subprocess.Popen") as mock_popen:
            assert Sandbox.execute_action("system_action", {"action": "lock"}, approval_token=token) is False
            mock_popen.assert_not_called()
    finally:
        Sandbox.set_approval_handler(None)


def test_low_risk_audio_verb_executes_without_handler() -> None:
    Sandbox.set_approval_handler(None)
    fake = MagicMock()
    fake.mute_volume.return_value = True
    with patch("execution.system_actions.SystemActions", fake):
        assert Sandbox.execute_action("system_action", {"action": "mute"}) is True
    fake.mute_volume.assert_called_once()


def test_jarvis_has_no_unconditional_true_approval_callback() -> None:
    src = (REPO_ROOT / "jarvis.py").read_text(encoding="utf-8")
    assert "def _approval_callback" not in src
    assert "SecureExecutionSandbox.set_approval_handler(lambda act, p: False)" in src
    assert "SecureExecutionSandbox.issue_approval_token" in src


def test_friday_config_resolves_repo_root() -> None:
    cfg_path = REPO_ROOT / "FRIDAY" / "friday_core" / "config.py"
    spec = importlib.util.spec_from_file_location("friday_config_check", cfg_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._root_dir == REPO_ROOT
    assert mod.Config.LOG_DIR == REPO_ROOT / "logs"
