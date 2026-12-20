"""Tests for the command-coverage gaps closed in this change:

1. Browser tab control: "open 2nd tab", "new tab", "next tab", "close tab"
   are tab actions, not attempts to launch an app named "2nd tab".
2. Window management: "minimize window", "maximize window", "show desktop".
3. Keyboard primitives: "type ...", "press enter", "scroll down".
4. Local file lookup: "find my file X" searches the disk, never Google.
"""

from __future__ import annotations

from unittest.mock import patch

import config  # noqa: F401  (pin before cv2/pyscreeze can shadow it)

from cognition.command_intent import classify_command
from cognition.command_parser import CommandParser


# ── 1. Tab parsing ───────────────────────────────────────────────────────────

def test_parse_open_tab_variants():
    assert CommandParser.parse_open("open 2nd tab")["tab_action"] == "switch"
    assert CommandParser.parse_open("open 2nd tab")["tab_count"] == 2
    assert CommandParser.parse_open("open new tab")["tab_action"] == "new"
    assert CommandParser.parse_open("open next tab")["tab_action"] == "next"
    # A normal target is not a tab request.
    assert CommandParser.parse_open("open brave")["tab_action"] is None


def test_classify_tab_commands():
    assert classify_command("open 2nd tab")["entities"] == {"action": "switch", "count": 2}
    assert classify_command("next tab")["entities"]["action"] == "next"
    assert classify_command("close this tab")["entities"]["action"] == "close"
    assert classify_command("go to 3rd tab")["entities"]["count"] == 3


# ── 2. Window management ────────────────────────────────────────────────────

def test_classify_window_commands():
    assert classify_command("minimize all windows")["entities"]["action"] == "minimize"
    assert classify_command("maximize window")["entities"]["action"] == "maximize"
    assert classify_command("show desktop")["entities"]["action"] == "show_desktop"
    assert classify_command("restore window")["entities"]["action"] == "restore"


# ── 3. Keyboard primitives ──────────────────────────────────────────────────

def test_classify_keyboard_commands():
    assert classify_command("type hello world")["entities"] == {"text": "hello world"}
    assert classify_command("press enter")["entities"] == {"key": "enter"}
    assert classify_command("scroll down")["entities"] == {"direction": "down"}


# ── 4. File lookup is local, not a web search ───────────────────────────────

def test_find_file_is_not_a_web_search():
    result = classify_command("find my file report.pdf")
    assert result["intent"] == "find_file"
    assert result["entities"] == {"query": "report.pdf"}


def test_site_search_still_navigates():
    # The file-lookup rule must not steal genuine site searches.
    assert classify_command("search youtube for lofi")["intent"] == "open_url"
    assert classify_command("search crex")["intent"] == "open_url"


# ── 5. Execution primitives send the right keys ─────────────────────────────

def test_control_browser_sends_expected_shortcuts():
    from execution.system_actions import SystemActions

    with patch.object(SystemActions, "_browser_windows", return_value=[12345]), \
         patch("execution.system_actions.pyautogui") as gui, \
         patch("execution.system_actions.win32gui"), \
         patch("execution.system_actions.time"):
        assert SystemActions.control_browser("new")[0] is True
        gui.hotkey.assert_called_with("ctrl", "t")
        assert SystemActions.control_browser("switch", 3)[0] is True
        gui.hotkey.assert_called_with("ctrl", "3")
        assert SystemActions.control_browser("close")[0] is True
        gui.hotkey.assert_called_with("ctrl", "w")


def test_control_browser_refuses_without_a_browser():
    from execution.system_actions import SystemActions

    with patch.object(SystemActions, "_browser_windows", return_value=[]):
        ok, msg = SystemActions.control_browser("close")
    assert ok is False
    assert "browser" in msg.lower()


def test_find_file_delegates_to_file_opener():
    from execution.system_actions import SystemActions

    with patch("execution.system_actions.FileOpener.find",
               return_value=(r"C:\Users\me\report.pdf", 1)):
        ok, msg = SystemActions.find_file("my file report.pdf")
    assert ok is True
    assert "report.pdf" in msg
