"""Tests for the speech-routing and echo fixes:

1. "switch to claude" spoken as "cloud" resolves to a real target
   (SystemActions.resolve_target), and "open Cloud desktop" no longer
   searches for a nonexistent app.
2. "close file explorer" routes through the intent-aware closer instead of a
   raw `taskkill file explorer.exe`, and a bare browser name closes a tab.
3. Spoken input from the HUD mic reaches the dashboard conversation bus
   because handle_command itself mirrors it (with de-duplication so the chat
   endpoint's own publish is not echoed twice).
"""

from __future__ import annotations

import config  # noqa: F401  (pin before cv2/pyscreeze can shadow it)
from core.conversation_bus import ConversationBus

# ── 1. Target resolution ────────────────────────────────────────────────────


def test_claude_homophones_resolve():
    from execution.system_actions import SystemActions

    assert SystemActions.resolve_target("cloud") == "claude"
    assert SystemActions.resolve_target("claude code") == "claude"
    assert SystemActions.resolve_target("cloud code") == "claude"
    assert SystemActions.resolve_target("clawed") == "claude"


def test_unknown_targets_are_left_alone():
    from execution.system_actions import SystemActions

    assert SystemActions.resolve_target("brave") == "brave"
    assert SystemActions.resolve_target("vs code") == "vs code"
    assert SystemActions.resolve_target("my notes folder") == "my notes folder"


# ── 2. Close routing ────────────────────────────────────────────────────────


def test_sandbox_close_app_delegates_to_intent_aware_closer(monkeypatch):
    from core.sandbox import SecureExecutionSandbox
    from execution.system_actions import SystemActions

    calls = {}

    def fake_close(target):
        calls["target"] = target
        return True, "explorer (window)"

    monkeypatch.setattr(SystemActions, "close_app", staticmethod(fake_close))
    # close_app is privileged: the app registers an approval handler at
    # runtime (jarvis.py), so the test must provide one too.
    monkeypatch.setattr(SecureExecutionSandbox, "_approval_callback", staticmethod(lambda act, p: True))

    assert SecureExecutionSandbox.execute_action("close_app", {"app": "file explorer"}) is True
    assert calls["target"] == "file explorer"


def test_close_browser_name_closes_tab_not_app(monkeypatch):
    from execution.system_actions import SystemActions

    closed = {}
    monkeypatch.setattr(
        SystemActions,
        "_close_tab_only",
        staticmethod(lambda t: (closed.setdefault("tab", t), (True, "brave (tab)"))[1]),
    )
    monkeypatch.setattr(
        SystemActions,
        "_close_app_only",
        staticmethod(lambda s, t: (closed.setdefault("app", t), (True, "app"))[1]),
    )

    assert SystemActions.close_app("brave")[0] is True
    assert closed.get("tab") == "brave"
    assert "app" not in closed


def test_close_file_explorer_matches_windows_by_process(monkeypatch):
    """Explorer windows are titled by folder ("Downloads"), so title-text
    matching missed them; they must be found by process instead."""
    from execution.system_actions import SystemActions

    class FakeProc:
        def name(self):
            return "explorer.exe"

    class FakePsutil:
        class Process:
            def __init__(self, _pid):
                pass

            def name(self):
                return "explorer.exe"

    monkeypatch.setattr("execution.system_actions.psutil", FakePsutil, raising=False)
    monkeypatch.setattr(
        "execution.system_actions.win32process",
        type("WP", (), {"GetWindowThreadProcessId": staticmethod(lambda hwnd: (0, 1))}),
    )
    monkeypatch.setattr(
        "execution.system_actions.win32gui",
        type(
            "WG",
            (),
            {
                "EnumWindows": staticmethod(lambda cb, _: [cb(h, None) for h in (101, 102)]),
                "IsWindowVisible": staticmethod(lambda h: True),
                # Folder-name titles, like real Windows 11 Explorer windows.
                "GetWindowText": staticmethod(lambda h: {101: "Downloads", 102: "Documents"}[h]),
                "GetClassName": staticmethod(lambda h: "CabinetWClass"),
                "ShowWindow": staticmethod(lambda h, c: None),
                "SetForegroundWindow": staticmethod(lambda h: None),
            },
        ),
    )
    monkeypatch.setattr(
        "execution.system_actions.pyautogui", type("G", (), {"hotkey": staticmethod(lambda *keys: None)})
    )
    monkeypatch.setattr(
        "execution.system_actions.time", type("T", (), {"sleep": staticmethod(lambda s: None)})
    )

    ok, msg = SystemActions._close_app_only("explorer", "file explorer")
    assert ok is True
    assert "2" in msg  # both windows closed


def test_minimize_named_window_is_classified():
    from cognition.command_intent import classify_command

    r = classify_command("minimize brave")
    assert r["intent"] == "window_manage"
    assert r["entities"] == {"action": "minimize", "target": "brave"}
    # "all" targets every window, not just the focused one.
    assert classify_command("minimize all windows")["entities"] == {"action": "minimize", "target": "*"}
    assert classify_command("minimize window")["entities"] == {"action": "minimize"}


# ── 3. Spoken input echo ────────────────────────────────────────────────────


def test_conversation_bus_dedupes_double_echo():
    bus = ConversationBus(max_history=10)
    bus.publish_user("open brave")
    bus.publish_user("open brave")  # call site + handle_command mirror
    assert [t["text"] for t in bus.recent() if t["role"] == "user"] == ["open brave"]


def test_conversation_bus_keeps_repeated_input_after_the_window():
    bus = ConversationBus(max_history=10)
    bus.publish_user("yes")
    bus._last_user["ts"] -= bus._DEDUPE_WINDOW + 1  # simulate time passing
    bus.publish_user("yes")
    assert len([t for t in bus.recent() if t["role"] == "user"]) == 2
