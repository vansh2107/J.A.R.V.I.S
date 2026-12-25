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


# --------------------------------------------------------------------------- #
#  Regression tests — vision execution capability fixes                       #
# --------------------------------------------------------------------------- #


def test_minimize_window_named_target_routes_to_system_actions(monkeypatch):
    """minimize_window(name="chrome") should call SystemActions.manage_windows."""
    from vision import actions as va

    ex = va.ActionExecutor(approver=lambda act, p: True)
    calls = []

    class FakeSystemActions:
        @staticmethod
        def manage_windows(action, target):
            calls.append((action, target))
            return True, "Minimized the window"

    monkeypatch.setitem(
        __import__("sys").modules,
        "execution.system_actions",
        type("mod", (), {"SystemActions": FakeSystemActions})(),
    )
    # Patch the import inside _minimize_window
    import types

    fake_mod = types.ModuleType("execution.system_actions")
    fake_mod.SystemActions = FakeSystemActions
    monkeypatch.setitem(__import__("sys").modules, "execution.system_actions", fake_mod)

    result = ex.execute("minimize_window", {"name": "chrome"})
    assert result == "Minimised chrome"
    assert calls == [("minimize", "chrome")]


def test_minimize_window_named_target_failure_message(monkeypatch):
    """When SystemActions returns ok=False, surface the error."""
    import types

    from vision import actions as va

    ex = va.ActionExecutor(approver=lambda act, p: True)

    class FakeSystemActions:
        @staticmethod
        def manage_windows(action, target):
            return False, "No window found for 'nonexistent'"

    fake_mod = types.ModuleType("execution.system_actions")
    fake_mod.SystemActions = FakeSystemActions
    monkeypatch.setitem(__import__("sys").modules, "execution.system_actions", fake_mod)

    result = ex.execute("minimize_window", {"name": "nonexistent"})
    assert "FAILED" in result
    assert "No window found" in result


def test_open_app_native_search_launches_taskbar(monkeypatch):
    """claude is in _NATIVE_SEARCH_APPS → taskbar search attempted first."""
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)
    launched = []

    def fake_launch(self, name):
        launched.append(name)
        return f"Opened {name} via taskbar search"

    monkeypatch.setattr(ActionExecutor, "_launch_via_taskbar_search", fake_launch)
    monkeypatch.setattr("vision.actions.time.sleep", lambda s: None)

    result = ex.execute("open_app", {"name": "claude"})
    assert result == "Opened claude via taskbar search"
    assert launched == ["claude"]


def test_open_app_url_map_not_affected_by_native_search(monkeypatch):
    """youtube is a url_map entry, not native-search — sandbox open_url path."""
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


def test_type_unicode_uses_clipboard(monkeypatch):
    """Non-ASCII text should use pyperclip clipboard paste."""
    from vision import actions as va

    ex = va.ActionExecutor(approver=None)
    typed = []
    copied = []
    hotkeys = []

    monkeypatch.setattr(va.pyautogui, "typewrite", lambda *a, **kw: typed.append(a))
    monkeypatch.setattr(va.pyautogui, "hotkey", lambda *k: hotkeys.append(k))
    monkeypatch.setattr(va.time, "sleep", lambda s: None)

    import types

    fake_pyperclip = types.ModuleType("pyperclip")
    fake_pyperclip.copy = lambda text: copied.append(text)
    monkeypatch.setitem(__import__("sys").modules, "pyperclip", fake_pyperclip)

    result = ex.execute("type", {"text": "café"})
    assert "Typed: café" in result
    assert copied == ["café"]
    assert hotkeys == [("ctrl", "v")]
    assert typed == []  # typewrite NOT called for unicode


def test_type_ascii_uses_typewrite(monkeypatch):
    """ASCII text should use pyautogui.typewrite directly."""
    from vision import actions as va

    ex = va.ActionExecutor(approver=None)
    typed = []
    monkeypatch.setattr(va.pyautogui, "typewrite", lambda text, **kw: typed.append(text))

    result = ex.execute("type", {"text": "hello"})
    assert "Typed: hello" in result
    assert typed == ["hello"]


def test_detect_dpi_scale_returns_float():
    """_detect_dpi_scale must always return a float >= 1.0."""
    from vision.actions import ActionExecutor

    scale = ActionExecutor._detect_dpi_scale()
    assert isinstance(scale, float)
    assert scale >= 1.0


def test_click_element_placeholder_returns_find_and_click():
    """click_element action returns FIND_AND_CLICK: prefix for agent routing."""
    from vision.actions import ActionExecutor

    ex = ActionExecutor(approver=None)
    result = ex.execute("click_element", {"description": "the OK button"})
    assert result == "FIND_AND_CLICK:the OK button"


def test_agent_run_task_routes_find_and_click(monkeypatch):
    """VisionAgent.run_task should route FIND_AND_CLICK: through _two_pass_click."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)

    clicks = []

    class ClickBrain(FakeBrain):
        def plan_next_action(self, task, screenshot_b64, step_number, previous_actions):
            if step_number == 1:
                return {
                    "observation": "need to click",
                    "reasoning": "click it",
                    "action": "click_element",
                    "params": {"description": "the button"},
                }
            return {"action": "done", "params": {"message": "ok"}}

    agent = make_agent()
    agent.brain = ClickBrain()
    monkeypatch.setattr(agent, "_two_pass_click", lambda params: clicks.append(params) or "Clicked")
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)

    result = agent.run_task("click the button")
    assert clicks == [{"description": "the button"}]
    assert "Done: ok" in result


def test_agent_not_found_recovery_hint(monkeypatch):
    """After 2 consecutive 'Element not found' results, inject a strategy hint."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)

    call_count = [0]
    logged_hints = []

    class NotFoundBrain(FakeBrain):
        def plan_next_action(self, task, screenshot_b64, step_number, previous_actions):
            call_count[0] += 1
            # Check if the recovery hint was injected into previous_actions
            if any("[SYSTEM]" in str(a) for a in previous_actions):
                logged_hints.append(True)
            if call_count[0] <= 2:
                return {"action": "click_element", "params": {"description": "missing thing"}}
            return {"action": "done", "params": {"message": "gave up"}}

    agent = make_agent()
    agent.brain = NotFoundBrain()
    monkeypatch.setattr(agent, "_two_pass_click", lambda params: "Element not found: missing thing")
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)

    result = agent.run_task("click missing thing")
    # After 2 consecutive misses, the hint should have been fed back to the planner
    assert logged_hints, "Recovery hint was not injected into task_actions after 2 misses"
    assert "Done: gave up" in result


def test_planner_prompt_contains_taskbar_search_guidance():
    """The planner system prompt must mention taskbar search for native apps."""
    from vision.ai_brain import PLANNER_SYSTEM_PROMPT

    assert "taskbar" in PLANNER_SYSTEM_PROMPT.lower() or "start" in PLANNER_SYSTEM_PROMPT.lower()
    assert "open_app" in PLANNER_SYSTEM_PROMPT


def test_planner_prompt_contains_named_minimize():
    """The planner system prompt must map 'minimize chrome' → minimize_window(name=...)."""
    from vision.ai_brain import PLANNER_SYSTEM_PROMPT

    assert "minimize_window" in PLANNER_SYSTEM_PROMPT
    assert "name=" in PLANNER_SYSTEM_PROMPT or '"chrome"' in PLANNER_SYSTEM_PROMPT


def test_planner_prompt_contains_recovery_block():
    """The planner system prompt must include recovery guidance for failed locates."""
    from vision.ai_brain import PLANNER_SYSTEM_PROMPT

    assert "RECOVERY" in PLANNER_SYSTEM_PROMPT or "recovery" in PLANNER_SYSTEM_PROMPT.lower()
    assert "VERIFICATION" in PLANNER_SYSTEM_PROMPT or "verification" in PLANNER_SYSTEM_PROMPT.lower()


def test_planner_prompt_contains_focus_app():
    """The planner system prompt must include focus_app for switching windows."""
    from vision.ai_brain import PLANNER_SYSTEM_PROMPT

    assert "focus_app" in PLANNER_SYSTEM_PROMPT
    assert "bring" in PLANNER_SYSTEM_PROMPT.lower() or "foreground" in PLANNER_SYSTEM_PROMPT.lower()


def test_focus_app_action_registered():
    """ActionExecutor must have a focus_app handler registered."""
    from vision.actions import ActionExecutor

    actions = ActionExecutor(approver=lambda a, p: True)
    result = actions.execute("focus_app", {"name": ""})
    # Empty name should fail gracefully, not raise
    assert "FAILED" in result


def test_focus_app_action_no_name_returns_error():
    """focus_app without a name parameter must return an error string."""
    from vision.actions import ActionExecutor

    actions = ActionExecutor(approver=lambda a, p: True)
    result = actions.execute("focus_app", {})
    assert "FAILED" in result
    assert "requires" in result.lower() or "not found" in result.lower()


# --------------------------------------------------------------------------- #
#  Regression tests — deterministic search/play pre-router (Bug 1 & 2)       #
# --------------------------------------------------------------------------- #


def test_search_youtube_routes_to_direct_url(monkeypatch):
    """'search youtube for lofi' opens the YT search URL, no LLM involved."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return f"Opened {params.get('url', '')}"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    result = agent.run_task("search youtube for lofi")
    assert result.startswith("Done:")
    assert executed == [
        ("open_url", {"url": "https://www.youtube.com/results?search_query=lofi", "browser": "brave"})
    ]
    assert agent.brain.planned == []


def test_search_compound_switch_and_search(monkeypatch):
    """'switch to brave and search youtube' opens YouTube directly, not a search bar."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return "ok"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    agent.run_task("switch to brave and search youtube")
    url_calls = [e for e in executed if e[0] == "open_url"]
    assert url_calls == [("open_url", {"url": "https://www.youtube.com", "browser": "brave"})]


def test_play_opens_youtube_search_not_minimize(monkeypatch):
    """'play vailiyaan de sardaar' opens YT search results and never minimizes."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return "ok"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    result = agent.run_task("play vailiyaan de sardaar")
    assert result.startswith("Done:")
    assert [e for e in executed if e[0] == "minimize_window"] == []
    url_calls = [e for e in executed if e[0] == "open_url"]
    assert url_calls == [
        (
            "open_url",
            {"url": "https://www.youtube.com/results?search_query=vailiyaan+de+sardaar", "browser": "brave"},
        )
    ]
    assert agent.brain.planned
    assert "vailiyaan de sardaar" in agent.brain.planned[0]


def test_planner_prompt_contains_search_play_guardrails():
    """Planner prompt has search/play mappings and the minimize guardrail."""
    from vision.ai_brain import PLANNER_SYSTEM_PROMPT

    lower = PLANNER_SYSTEM_PROMPT.lower()
    assert "search youtube" in lower
    assert "play <song>" in lower
    assert "never use minimize_window" in lower
    assert "youtube.com/results?search_query=" in PLANNER_SYSTEM_PROMPT


def test_compound_switch_then_search_focus_ordering(monkeypatch):
    """'switch to brave and search youtube' focuses brave before opening URL."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return "ok"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    result = agent.run_task("switch to brave and search youtube")
    assert result.startswith("Done:")
    # focus_app must come before open_url; no "done" action because both
    # clauses are handled deterministically without entering the LLM loop.
    actions = [e[0] for e in executed]
    assert actions == ["focus_app", "open_url"]
    assert executed[0] == ("focus_app", {"name": "brave"})
    assert executed[1] == (
        "open_url",
        {"url": "https://www.youtube.com", "browser": "brave"},
    )


def test_play_with_and_in_title_not_split(monkeypatch):
    """'play rock and roll' stays as one play intent, not split on 'and'."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return "ok"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    result = agent.run_task("play rock and roll")
    assert result.startswith("Done:")
    url_calls = [e for e in executed if e[0] == "open_url"]
    assert len(url_calls) == 1
    assert "rock+and+roll" in url_calls[0][1]["url"]


def test_play_and_search_compound_splits_correctly(monkeypatch):
    """'play vailiyaan de sardaar and search youtube' splits into two intents."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return "ok"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    result = agent.run_task("play vailiyaan de sardaar and search youtube")
    assert "Done:" in result
    url_calls = [e for e in executed if e[0] == "open_url"]
    assert len(url_calls) == 2
    urls = [c[1]["url"] for c in url_calls]
    assert any("vailiyaan+de+sardaar" in u for u in urls)
    assert any("youtube.com" in u and "search_query" not in u for u in urls)


def test_search_for_on_syntax(monkeypatch):
    """'search for lofi on youtube' routes to the correct YT search URL."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return f"Opened {params.get('url', '')}"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    result = agent.run_task("search for lofi on youtube")
    assert result.startswith("Done:")
    assert executed == [
        (
            "open_url",
            {"url": "https://www.youtube.com/results?search_query=lofi", "browser": "brave"},
        )
    ]


def test_focus_unknown_app_falls_through_to_planner(monkeypatch):
    """'focus on my email' is not a known app alias, so it goes to the LLM."""
    from vision.agent import VisionAgent

    monkeypatch.setattr(VisionAgent, "_vision_ready", lambda self: True)
    monkeypatch.setattr(VisionAgent, "_minimize_terminal", lambda self: None)
    monkeypatch.setattr("vision.agent.time.sleep", lambda s: None)
    agent = make_agent()
    executed = []

    def fake_execute(action, params):
        executed.append((action, params))
        if action == "done":
            return f"DONE:{params.get('message', 'ok')}"
        return "ok"

    monkeypatch.setattr(agent.executor, "execute", fake_execute)

    agent.run_task("focus on my email")
    # Should NOT have called focus_app deterministically
    focus_calls = [e for e in executed if e[0] == "focus_app"]
    assert focus_calls == []
    # Should have gone through the planner
    assert agent.brain.planned


def test_split_command_clauses_edge_cases():
    """_split_command_clauses handles various compound structures correctly."""
    from vision.agent import _split_command_clauses

    # Simple compound with action verb after connector
    assert _split_command_clauses("switch to brave and search youtube") == [
        "switch to brave",
        "search youtube",
    ]

    # Title containing "and" without an action verb following
    assert _split_command_clauses("play rock and roll") == [
        "play rock and roll",
    ]

    # "then" connector with action verb
    assert _split_command_clauses("open youtube then search for cats") == [
        "open youtube",
        "search for cats",
    ]

    # No connector at all
    assert _split_command_clauses("search youtube for lofi") == [
        "search youtube for lofi",
    ]

    # Multiple connectors
    clauses = _split_command_clauses("switch to brave and search youtube and then play lofi")
    assert len(clauses) == 3
    assert clauses[0] == "switch to brave"
    assert clauses[1] == "search youtube"
    assert clauses[2] == "play lofi"
