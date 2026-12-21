"""
Action executor module.
Translates AI decisions into actual mouse/keyboard actions on Windows.
"""

import logging
import os
import subprocess
import time
from typing import Any

import pyautogui

# Safety: pyautogui will pause between actions to avoid runaway automation
pyautogui.PAUSE = 0.5
# Move to corner to abort if something goes wrong
pyautogui.FAILSAFE = True


class ActionExecutor:
    def __init__(self):
        self.screen_width, self.screen_height = pyautogui.size()
        self._dpi_scale = self._detect_dpi_scale()

    @staticmethod
    def _detect_dpi_scale() -> float:
        """Detect Windows DPI scaling factor (96 DPI = 1.0, 120 DPI = 1.25, etc.)"""
        try:
            import ctypes
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
            ctypes.windll.user32.ReleaseDC(0, hdc)
            return dpi / 96.0
        except Exception:
            return 1.0

    def execute(self, action: str, params: dict[str, Any]) -> str:
        """
        Execute an action with given parameters.

        Args:
            action: Action name (click, type, press, etc.)
            params: Action parameters

        Returns:
            String describing what was done
        """
        action = action.lower().strip()

        handlers = {
            "click": self._click,
            "right_click": self._right_click,
            "double_click": self._double_click,
            "type": self._type,
            "press": self._press,
            "move": self._move,
            "scroll": self._scroll,
            "open_app": self._open_app,
            "open_url": self._open_url,
            "close_tab": self._close_tab,
            "close_app": self._close_app,
            "close_window": self._close_window,
            "minimize_window": self._minimize_window,
            "select_all": self._select_all,
            "delete_selection": self._delete_selection,
            "switch_tab": self._switch_tab,
            "click_element": self._click_element_placeholder,
            "wait": self._wait,
            "screenshot": self._screenshot,
            "done": self._done,
            "failed": self._failed,
        }

        if action not in handlers:
            return f"Unknown action: {action}"

        return handlers[action](params)

    def _click(self, params: dict) -> str:
        x = params.get("x", 0)
        y = params.get("y", 0)
        x = float(x)
        y = float(y)
        if 0 < x <= 1 and 0 < y <= 1:
            x = int(x * self.screen_width)
            y = int(y * self.screen_height)
        else:
            # AI gives physical pixels — convert to logical for pyautogui
            x = int(x / self._dpi_scale)
            y = int(y / self._dpi_scale)
        x = max(1, min(x, self.screen_width - 1))
        y = max(1, min(y, self.screen_height - 1))
        pyautogui.moveTo(x, y, duration=0.3)
        time.sleep(0.1)
        pyautogui.click(x, y)
        return f"Clicked at ({x}, {y})"

    def _right_click(self, params: dict) -> str:
        x = params.get("x", 0)
        y = params.get("y", 0)
        x, y = self._resolve_coords(x, y)
        pyautogui.moveTo(x, y, duration=0.3)
        time.sleep(0.1)
        pyautogui.rightClick(x, y)
        return f"Right-clicked at ({x}, {y})"

    def _double_click(self, params: dict) -> str:
        x = params.get("x", 0)
        y = params.get("y", 0)
        x, y = self._resolve_coords(x, y)
        pyautogui.moveTo(x, y, duration=0.3)
        time.sleep(0.1)
        pyautogui.doubleClick(x, y)
        return f"Double-clicked at ({x}, {y})"

    def _resolve_coords(self, x, y) -> tuple[int, int]:
        """Convert ratio coords (0-1) or physical pixel coords to logical integers."""
        x, y = float(x), float(y)
        if 0 < x <= 1 and 0 < y <= 1:
            return int(x * self.screen_width), int(y * self.screen_height)
        # Physical → logical
        lx = max(1, min(int(x / self._dpi_scale), self.screen_width - 1))
        ly = max(1, min(int(y / self._dpi_scale), self.screen_height - 1))
        return lx, ly

    def _type(self, params: dict) -> str:
        text = params.get("text", "")
        # Small interval between keystrokes for reliability
        pyautogui.typewrite(text, interval=0.05)
        return f"Typed: {text[:50]}{'...' if len(text) > 50 else ''}"

    def _press(self, params: dict) -> str:
        key = params.get("key", "")
        # Handle combos like 'ctrl+c', 'ctrl+shift+t'
        if "+" in key:
            keys = key.split("+")
            pyautogui.hotkey(*keys)
        else:
            pyautogui.press(key)
        return f"Pressed: {key}"

    def _move(self, params: dict) -> str:
        x = params.get("x", 0)
        y = params.get("y", 0)
        x, y = self._resolve_coords(x, y)
        pyautogui.moveTo(x, y, duration=0.3)
        return f"Moved mouse to ({x}, {y})"

    def _scroll(self, params: dict) -> str:
        x = params.get("x", self.screen_width // 2)
        y = params.get("y", self.screen_height // 2)
        x, y = self._resolve_coords(x, y)
        direction = params.get("direction", "down")
        amount = int(params.get("amount", 3))
        pyautogui.moveTo(x, y)
        clicks = amount if direction == "up" else -amount
        pyautogui.scroll(clicks)
        return f"Scrolled {direction} {amount} times at ({x}, {y})"

    def _open_app(self, params: dict) -> str:
        name = params.get("name", "").lower().strip()

        # Direct URL mappings — open in Brave by default
        url_map = {
            "youtube":  "https://www.youtube.com",
            "claude":   "https://claude.ai",
            "chatgpt":  "https://chatgpt.com",
            "gemini":   "https://gemini.google.com",
            "github":   "https://github.com",
            "gmail":    "https://mail.google.com",
            "google":   "https://www.google.com",
        }

        # Native app commands
        app_commands = {
            "chrome":        "chrome.exe",
            "google chrome": "chrome.exe",
            "brave":         "brave.exe",
            "brave browser": "brave.exe",
            "firefox":       "firefox.exe",
            "notepad":       "notepad.exe",
            "terminal":      "cmd.exe",
            "cmd":           "cmd.exe",
            "powershell":    "powershell.exe",
            "explorer":      "explorer.exe",
            "vscode":        "code",
            "vs code":       "code",
            "spotify":       "spotify",
            "calculator":    "calc.exe",
            "word":          "winword.exe",
            "microsoft word":"winword.exe",
            "excel":         "excel.exe",
            "powerpoint":    "powerpnt.exe",
            "paint":         "mspaint.exe",
            "task manager":  "taskmgr.exe",
        }

        # If it's a known website, open it in Brave
        if name in url_map:
            url = url_map[name]
            return self._launch_url_in_brave(url, name)

        # If it's a raw URL
        if name.startswith("http://") or name.startswith("https://"):
            return self._launch_url_in_brave(name, name)

        # Native app
        exe = app_commands.get(name)
        if exe:
            try:
                if exe == "code":
                    subprocess.Popen(["cmd.exe", "/c", "code"], shell=False)
                else:
                    os.startfile(exe)
                time.sleep(2)
                return f"Opened {name}"
            except Exception as e:
                logging.warning(f"Vision open_app native launch failed: {e}")

        # Fallback: Windows search
        pyautogui.hotkey("win")
        time.sleep(0.8)
        pyautogui.typewrite(name, interval=0.05)
        time.sleep(1)
        pyautogui.press("enter")
        time.sleep(2)
        return f"Searched and opened: {name}"

    def _launch_url_in_brave(self, url: str, label: str) -> str:
        """Open a URL directly in Brave browser."""
        import shutil

        # Common Brave executable paths on Windows
        brave_paths = [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe",
        ]

        brave_exe = None
        for path in brave_paths:
            expanded = os.path.expandvars(path)
            if os.path.exists(expanded):
                brave_exe = expanded
                break

        if brave_exe:
            subprocess.Popen([brave_exe, url])
        else:
            # Brave not found at known paths — try via native webbrowser
            import webbrowser
            webbrowser.open(url)

        time.sleep(4)  # Give browser time to load the page
        return f"Opened {label} in Brave"

    def _open_url(self, params: dict) -> str:
        """Explicit open_url action for the AI to use."""
        url = params.get("url", "")
        browser = params.get("browser", "brave").lower()
        if browser == "brave":
            return self._launch_url_in_brave(url, url)
        # Execute safely using list format and shell=False
        try:
            subprocess.Popen([browser, url], shell=False)
        except Exception:
            import webbrowser
            webbrowser.open(url)
        time.sleep(4)
        return f"Opened {url} in {browser}"

    def _close_tab(self, params: dict) -> str:
        """
        Close a browser tab.
        If tab_name given: find and click that tab first, then close it.
        Otherwise closes the currently active tab.
        """
        tab_name = params.get("tab_name", "").strip()

        if tab_name:
            # Find the tab by name using two-pass click (handled in agent)
            # Here we just do Ctrl+W on the active tab after agent locates it
            return f"FIND_AND_CLOSE_TAB:{tab_name}"

        # Close active tab
        pyautogui.hotkey("ctrl", "w")
        time.sleep(0.5)
        return "Closed active browser tab (Ctrl+W)"

    def _close_app(self, params: dict) -> str:
        """
        Close an application by name using taskkill — reliable, no UI needed.
        """
        name = params.get("name", "").lower().strip()

        # Map friendly names to process names
        process_map = {
            "chrome":         "chrome.exe",
            "google chrome":  "chrome.exe",
            "brave":          "brave.exe",
            "brave browser":  "brave.exe",
            "firefox":        "firefox.exe",
            "spotify":        "Spotify.exe",
            "word":           "WINWORD.EXE",
            "microsoft word": "WINWORD.EXE",
            "excel":          "EXCEL.EXE",
            "powerpoint":     "POWERPNT.EXE",
            "notepad":        "notepad.exe",
            "vscode":         "Code.exe",
            "vs code":        "Code.exe",
            "kiro":           "kiro.exe",
            "paint":          "mspaint.exe",
            "cmd":            "cmd.exe",
            "powershell":     "powershell.exe",
            "task manager":   "Taskmgr.exe",
        }

        proc = process_map.get(name)
        if proc:
            result = subprocess.run(
                ["taskkill", "/F", "/IM", proc],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                return f"Closed {name} (killed {proc})"
            else:
                return f"Could not close {name}: {result.stderr.strip()}"
        else:
            # Try Alt+F4 on the active window as fallback
            pyautogui.hotkey("alt", "f4")
            time.sleep(0.5)
            return f"Sent Alt+F4 to close active window (unknown app: {name})"

    def _close_window(self, params: dict) -> str:
        """Close the currently focused window with Alt+F4."""
        pyautogui.hotkey("alt", "f4")
        time.sleep(0.5)
        return "Closed active window (Alt+F4)"

    def _minimize_window(self, params: dict) -> str:
        """
        Minimise the currently focused window.
        Win+Down minimises a normal (non-maximised) window; on a maximised
        window the first Win+Down restores it, so we send it twice to be sure.
        Falls back to Super+D (show desktop) is intentionally NOT used because
        that minimises EVERY window — too destructive for 'minimize this'.
        """
        pyautogui.hotkey("win", "down")
        time.sleep(0.25)
        pyautogui.hotkey("win", "down")
        time.sleep(0.3)
        return "Minimised active window (Win+Down x2)"

    def _select_all(self, params: dict) -> str:
        """Select all content in the focused field/document (Ctrl+A)."""
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.2)
        return "Selected all (Ctrl+A)"

    def _delete_selection(self, params: dict) -> str:
        """Delete the current selection / clear the field (Delete, then Backspace)."""
        pyautogui.press("delete")
        time.sleep(0.15)
        pyautogui.press("backspace")
        time.sleep(0.15)
        return "Cleared selection (Delete + Backspace)"

    def _switch_tab(self, params: dict) -> str:
        """Switch to a browser tab by index (1-based) or direction."""
        index = params.get("index")
        direction = params.get("direction", "").lower()

        if index is not None:
            # Ctrl+1 through Ctrl+8, Ctrl+9 = last tab
            idx = min(int(index), 9)
            pyautogui.hotkey("ctrl", str(idx))
            time.sleep(0.3)
            return f"Switched to tab {idx}"
        elif direction == "next":
            pyautogui.hotkey("ctrl", "tab")
            time.sleep(0.3)
            return "Switched to next tab"
        elif direction == "prev":
            pyautogui.hotkey("ctrl", "shift", "tab")
            time.sleep(0.3)
            return "Switched to previous tab"
        return "No tab switch performed"

    def _wait(self, params: dict) -> str:
        seconds = float(params.get("seconds", 1))
        seconds = min(seconds, 10)  # Cap at 10 seconds for safety
        time.sleep(seconds)
        return f"Waited {seconds} seconds"

    def _screenshot(self, params: dict) -> str:
        # Signal to the agent loop to take a new screenshot
        return "TAKE_SCREENSHOT"

    def _click_element_placeholder(self, params: dict) -> str:
        # Handled directly in agent.py with two-pass locate logic
        # This should never be called directly
        description = params.get("description", "element")
        return f"FIND_AND_CLICK:{description}"

    def _done(self, params: dict) -> str:
        message = params.get("message", "Task completed.")
        return f"DONE:{message}"

    def _failed(self, params: dict) -> str:
        reason = params.get("reason", "Unknown error")
        return f"FAILED:{reason}"
