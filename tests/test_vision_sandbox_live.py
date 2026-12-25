"""Regression tests for the sandbox-integrated, live-mode vision system.

Covers:
  • ActionExecutor gated actions (fail-closed approval) and sandbox routing
  • Coordinate clamping in _resolve_coords
  • VisionAgent.parse_instruction_update mid-task corrections
  • handle_command routing (stop / live / analysis / task)
  • Live-mode listen loop with mid-task override and stop phrase
  • run_task early stop via the stop event
  • Module-boundary AST checks (no jarvis imports; plain `import logging`)
  • vision.config.Config.validate provider checks
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Optional

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------- #
#  Fakes                                                                      #
# --------------------------------------------------------------------------- #


class FakeMonitor:
    def __init__(self):
        self.started = False
        self.stopped = False
        self.cleared = False
        self.closed = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def clear_latest(self):
        self.cleared = True

    def close(self):
        self.closed = True

    def wait_for_first_capture(self, timeout=3):
        return True

    def capture_fresh(self) -> Optional[str]:
        return "ZmFrZQ=="

    def get_latest(self) -> Optional[str]:
        return "ZmFrZQ=="

    def get_latest_with_grid(self):
        return "ZmFrZQ==", 1920, 1080


class FakeBrain:
    def __init__(self):
        self.planned = []

    def plan_next_action(self, task, screenshot_b64, step_number, previous_actions):
        self.planned.append(task)
        return {
            "observation": "fake",
            "reasoning": "fake",
            "action": "done",
            "params": {"message": "ok"},
        }

    def find_element(self, screenshot_b64, description):
        return {"found": True, "x": 500, "y": 400, "description": description}

    def analyze_screen(self, screenshot_b64, question):
        return "A desktop with a browser window."


def make_agent(listen_fn=None, speak_fn=None, approver=None):
    from vision.agent import VisionAgent

    return VisionAgent(
        verbose=False,
        voice_enabled=False,
        hud=None,
        monitor=FakeMonitor(),
        brain=FakeBrain(),
        listen_fn=listen_fn,
        speak_fn=speak_fn if speak_fn is not None else (lambda text, blocking=True: None),
        approver=approver,
    )


# --------------------------------------------------------------------------- #
#  ActionExecutor — gated actions and sandbox routing                         #
# --------------------------------------------------------------------------- #


def test_gated_action_denied_without_approver(monkeypatch):
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)
    calls = []
    monkeypatch.setattr(
        ActionExecutor,
        "_sandbox_execute",
        staticmethod(lambda a, p, approval_token=None: calls.append((a, p)) or (True, "")),
    )
    result = ex.execute("close_app", {"name": "brave"})
    assert result.startswith("FAILED:")
    assert "approval" in result
    assert calls == []  # sandbox never reached when the gate denies


def test_gated_action_allowed_with_approver(monkeypatch):
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=lambda act, p: True)
    calls = []

    def fake_sandbox(a, p, approval_token=None):
        calls.append((a, p, approval_token))
        return True, ""

    monkeypatch.setattr(ActionExecutor, "_sandbox_execute", staticmethod(fake_sandbox))
    monkeypatch.setattr(ActionExecutor, "_issue_token", staticmethod(lambda a, p: "TOK-1"))
    result = ex.execute("close_app", {"name": "brave"})
    assert result == "Closed brave"
    assert calls == [("close_app", {"app": "brave"}, "TOK-1")]


def test_grant_approval_consumed_once(monkeypatch):
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)
    monkeypatch.setattr(
        ActionExecutor,
        "_sandbox_execute",
        staticmethod(lambda a, p, approval_token=None: (True, "")),
    )
    params = {"name": "notepad"}
    ex.grant_approval("close_app", params)
    assert ex.execute("close_app", params) == "Closed notepad"
    # The grant was single-use; a second call with no approver is denied again
    assert ex.execute("close_app", params).startswith("FAILED:")


def test_minimize_window_gated(monkeypatch):
    from vision import actions as va

    hotkeys = []
    monkeypatch.setattr(va.pyautogui, "hotkey", lambda *k: hotkeys.append(k))
    monkeypatch.setattr(va.time, "sleep", lambda s: None)

    ex = va.ActionExecutor(approver=None)
    assert ex.execute("minimize_window", {}).startswith("FAILED:")
    assert hotkeys == []

    ex.set_approver(lambda act, p: True)
    assert ex.execute("minimize_window", {}) == "Minimised active window (Win+Down x2)"
    assert hotkeys == [("win", "down"), ("win", "down")]


def test_open_app_routes_website_through_sandbox(monkeypatch):
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)
    seen = []

    def fake_sandbox(a, p, approval_token=None):
        seen.append((a, p))
        return True, ""

    monkeypatch.setattr(ActionExecutor, "_sandbox_execute", staticmethod(fake_sandbox))
    monkeypatch.setattr(ActionExecutor, "_launch_url_in_brave", lambda self, url, label: f"DIRECT:{label}")
    monkeypatch.setattr("vision.actions.time.sleep", lambda s: None)

    result = ex.execute("open_app", {"name": "youtube"})
    assert result == "Opened youtube in brave"
    assert seen == [("open_url", {"url": "https://www.youtube.com", "browser": "brave"})]


def test_open_app_native_routes_to_sandbox_open_app(monkeypatch):
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)
    seen = []

    def fake_sandbox(a, p, approval_token=None):
        seen.append((a, p))
        return True, ""

    monkeypatch.setattr(ActionExecutor, "_sandbox_execute", staticmethod(fake_sandbox))
    monkeypatch.setattr("vision.actions.time.sleep", lambda s: None)

    assert ex.execute("open_app", {"name": "spotify"}) == "Opened spotify"
    assert seen == [("open_app", {"app": "spotify"})]


def test_open_url_sandbox_error_surfaces_as_failure(monkeypatch):
    from core.sandbox import SecureExecutionSandbox
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)

    # Raise from the inner sandbox call so the real _sandbox_execute's
    # try/except converts it into a (False, error) tuple.
    monkeypatch.setattr(
        SecureExecutionSandbox,
        "execute_action",
        classmethod(
            lambda cls, a, p, approval_token=None: (_ for _ in ()).throw(
                ValueError("url contains dangerous characters")
            )
        ),
    )
    result = ex.execute("open_url", {"url": "https://example.com", "browser": "brave"})
    assert result.startswith("FAILED: open_url blocked by sandbox")
    assert "dangerous characters" in result


def test_resolve_coords_clamps_ratio_and_physical():
    from vision.actions import ActionExecutor

    ex = ActionExecutor.__new__(ActionExecutor)
    ex.screen_width, ex.screen_height = 100, 100
    ex._dpi_scale = 1.0

    assert ex._resolve_coords(1.0, 1.0) == (99, 99)  # upper clamp
    assert ex._resolve_coords(0.5, 0.5) == (50, 50)
    assert ex._resolve_coords(0.01, 0.01) == (1, 1)  # lower clamp
    ex._dpi_scale = 2.0
    assert ex._resolve_coords(400, 200) == (99, 99)  # physical clamped


# --------------------------------------------------------------------------- #
#  VisionAgent — parse_instruction_update                                     #
# --------------------------------------------------------------------------- #


def test_parse_instruction_update_vs_code_example():
    from vision.agent import VisionAgent

    kind, payload = VisionAgent.parse_instruction_update(
        "click on vs code okay wait do not click it just minimize this screen and open brave"
    )
    assert kind == "replace"
    assert payload == "minimize this screen and open brave"


def test_parse_instruction_update_stop_and_no_cue():
    from vision.agent import VisionAgent

    assert VisionAgent.parse_instruction_update("stop vision")[0] == "stop"
    assert VisionAgent.parse_instruction_update("click on ok")[0] == "none"
    # A cue with nothing after it is not an update
    assert VisionAgent.parse_instruction_update("wait")[0] == "none"
    # "actually" cue with replacement text
    kind, payload = VisionAgent.parse_instruction_update("open spotify actually open chrome")
    assert (kind, payload) == ("replace", "open chrome")


# --------------------------------------------------------------------------- #
#  VisionAgent — handle_command routing                                       #
# --------------------------------------------------------------------------- #


def test_handle_command_stop_and_live(monkeypatch):
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)

    said = []
    agent = make_agent(speak_fn=lambda text, blocking=True: said.append(text))

    # "live open brave" → live mode with an initial task
    result = agent.handle_command("live open brave")
    assert "Live vision mode active" in result
    assert agent.monitor.started
    agent._live_thread = None  # avoid leftover thread interference

    # Stop phrase → stops the agent
    result = agent.handle_command("stop vision")
    assert result == "Vision stopped."
    assert agent.monitor.stopped
    assert agent._stop_event.is_set()


def test_handle_command_analysis_trigger(monkeypatch):
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    agent = make_agent()
    result = agent.handle_command("what's on screen")
    assert result == "A desktop with a browser window."


def test_handle_command_plain_task(monkeypatch):
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    agent = make_agent()
    result = agent.handle_command("open brave")
    assert result == "Done: ok"
    assert agent.brain.planned  # brain was consulted


# --------------------------------------------------------------------------- #
#  VisionAgent — live loop with mid-task correction                           #
# --------------------------------------------------------------------------- #


def test_live_loop_mid_task_correction_then_stop(monkeypatch):
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_tts_busy", staticmethod(lambda: False))

    utterances = iter(
        [
            "okay wait do not click it just minimize this screen and open brave",
            "stop vision",
        ]
    )
    said = []
    agent = make_agent(
        listen_fn=lambda: next(utterances),
        speak_fn=lambda text, blocking=True: said.append(text),
    )
    agent._task_running = True  # simulate a task in flight

    agent._live_loop()  # runs synchronously

    assert agent._task_override == "minimize this screen and open brave"
    assert "Updating course." in said
    # Second utterance stopped the session
    assert agent.monitor.stopped
    assert agent._stop_event.is_set()


def test_run_task_stops_on_stop_event(monkeypatch):
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    agent = make_agent()
    agent._stop_event.set()
    result = agent.run_task("open brave")
    assert result == "Stopped: Task stopped by user."
    # Brain never consulted — the stop check happens before planning
    assert agent.brain.planned == []


# --------------------------------------------------------------------------- #
#  Module-boundary AST checks                                                 #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "module_file",
    ["vision/agent.py", "vision/actions.py", "vision/monitor.py", "vision/ai_brain.py"],
)
def test_vision_modules_do_not_import_jarvis(module_file):
    tree = ast.parse((REPO_ROOT / module_file).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        assert not any(n.split(".")[0] == "jarvis" for n in names), f"{module_file} must not import jarvis"


def test_actions_module_has_plain_logging_import():
    tree = ast.parse((REPO_ROOT / "vision" / "actions.py").read_text(encoding="utf-8"))
    plain = {a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    assert "logging" in plain


# --------------------------------------------------------------------------- #
#  Config validation                                                          #
# --------------------------------------------------------------------------- #


def test_config_validate_requires_provider_key(monkeypatch):
    from vision.config import Config

    monkeypatch.setattr(Config, "NVIDIA_API_KEY", "")
    monkeypatch.setattr(Config, "GROQ_API_KEY", "")
    monkeypatch.setattr(Config, "FREAI_API_KEY", "")
    monkeypatch.setattr(Config, "TTS_ENGINE", "pyttsx3")
    with pytest.raises(ValueError):
        Config.validate()

    monkeypatch.setattr(Config, "GROQ_API_KEY", "test-groq-key")
    assert Config.validate() is True


def test_config_validate_elevenlabs_needs_key(monkeypatch):
    from vision.config import Config

    monkeypatch.setattr(Config, "NVIDIA_API_KEY", "test-nv-key")
    monkeypatch.setattr(Config, "TTS_ENGINE", "elevenlabs")
    monkeypatch.setattr(Config, "ELEVENLABS_API_KEY", "")
    with pytest.raises(ValueError):
        Config.validate()
