"""
Action executor module.
Translates AI decisions into actual mouse/keyboard actions on Windows.
"""

import logging
import os
import subprocess
import time
from typing import Any, Optional

import pyautogui

# Safety: pyautogui will pause between actions to avoid runaway automation
pyautogui.PAUSE = 0.5
# Move to corner to abort if something goes wrong
pyautogui.FAILSAFE = True


class ActionExecutor:
    # Actions that mutate/close windows and therefore require user approval
    # before execution. Fail-closed: without an approver they are denied.
    _GATED_ACTIONS = {"close_app", "close_window", "minimize_window"}

    def __init__(self, approver=None):
        self.screen_width, self.screen_height = pyautogui.size()
        self._dpi_scale = self._detect_dpi_scale()
        # approver: Callable[[str, dict], bool] consulted for gated actions.
        # None means fail-closed (deny) — never default-allow.
        self._approver = approver
        # Pre-approved (action, params) pairs recorded via grant_approval().
        self._granted: list[tuple[str, dict]] = []

    def set_approver(self, approver):
        """Inject the approval callback used for gated actions."""
        self._approver = approver

    def grant_approval(self, action: str, params: dict) -> None:
        """Record a user-approved gated action so the next execute() proceeds."""
        self._granted.append((action.lower().strip(), dict(params)))

    def _approved(self, action: str, params: dict) -> bool:
        """Fail-closed approval check for gated actions.

        Checks pre-granted approvals first, then the injected approver.
        Denies when no approver is configured or the approver errors.
        """
        for i, (a, p) in enumerate(self._granted):
            if a == action and p == params:
                del self._granted[i]
                return True
        if self._approver is None:
            logging.warning(
                f"Vision action '{action}' denied: no approval handler configured (fail-closed)."
            )
            return False
        try:
            return bool(self._approver(action, params))
        except Exception as exc:
            logging.warning(f"Vision approval handler for '{action}' errored: {exc}")
            return False

    @staticmethod
    def _detect_dpi_scale() -> float:
        """Detect effective DPI scale for pyautogui coordinates.

        pyautogui (via pyscreeze/mouseinfo) calls SetProcessDPIAware() at
        import time, making the process system-DPI-aware.  In that mode
        pyautogui.size(), moveTo(), click(), and mss screenshots all use
        *physical* pixels directly.  Dividing by the raw DPI ratio would
        shrink coordinates to ~80 % of their intended position (e.g.
        taskbar y=1050 → 840), missing targets entirely.

        Returns 1.0 when the process is DPI-aware (the normal case after
        importing pyautogui).  Falls back to the raw DPI ratio only when
        the process is genuinely unaware.
        """
        try:
            import ctypes

            aware = False
            shcore = getattr(ctypes.windll, "shcore", None)
            if shcore is not None:
                val = ctypes.c_int(0)
                try:
                    shcore.GetProcessDpiAwareness(None, ctypes.byref(val))
                    aware = val.value != 0  # 0 = unaware
                except Exception:
                    pass
            if not aware:
                try:
                    aware = bool(ctypes.windll.user32.IsProcessDPIAware())
                except Exception:
                    pass
            if aware:
                return 1.0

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
            "focus_app": self._focus_app,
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

        # Gate privileged/mutating actions behind user approval (fail-closed).
        if action in self._GATED_ACTIONS and not self._approved(action, params):
            return f"FAILED: '{action}' was blocked — user approval was not granted"

        return handlers[action](params)

    # ------------------------------------------------------------------
    # Sandbox integration — OS-level actions route through SecureExecutionSandbox
    # ------------------------------------------------------------------

    @staticmethod
    def _sandbox_execute(action_type: str, params: dict, approval_token=None) -> tuple[bool, str]:
        """Run an action through the shared sandbox. Returns (ok, error_message)."""
        try:
            from core.sandbox import SecureExecutionSandbox
            ok = SecureExecutionSandbox.execute_action(
                action_type, params, approval_token=approval_token
            )
            return (bool(ok), "")
        except Exception as exc:
            return (False, str(exc))

    @staticmethod
    def _issue_token(action_type: str, params: dict) -> Optional[str]:
        """Issue a single-use approval token for a sandbox action."""
        try:
            from core.sandbox import SecureExecutionSandbox
            return SecureExecutionSandbox.issue_approval_token(action_type, params)
        except Exception:
            return None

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
            lx = max(1, min(int(x * self.screen_width), self.screen_width - 1))
            ly = max(1, min(int(y * self.screen_height), self.screen_height - 1))
            return lx, ly
        # Physical → logical
        lx = max(1, min(int(x / self._dpi_scale), self.screen_width - 1))
        ly = max(1, min(int(y / self._dpi_scale), self.screen_height - 1))
        return lx, ly

    def _type(self, params: dict) -> str:
        text = params.get("text", "")
        if not text:
            return "Typed nothing (empty text)"
        # typewrite only supports ASCII; use clipboard paste for anything else
        try:
            text.encode("ascii")
            pyautogui.typewrite(text, interval=0.05)
        except UnicodeEncodeError:
            try:
                import pyperclip
                pyperclip.copy(text)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.1)
            except Exception as exc:
                logging.warning(f"Unicode type failed, falling back to typewrite: {exc}")
                pyautogui.typewrite(text.encode("ascii", "ignore").decode(), interval=0.05)
        label = text[:50] + ("..." if len(text) > 50 else "")
        return f"Typed: {label}"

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

        # Apps to launch via taskbar / Start-menu search (mouse-driven)
        _NATIVE_SEARCH_APPS = {"claude", "vscode", "notepad", "word", "excel"}

        # Direct URL mappings — open in Brave by default (websites only, not native apps)
        url_map = {
            "youtube":  "https://www.youtube.com",
            "chatgpt":  "https://chatgpt.com",
            "gemini":   "https://gemini.google.com",
            "github":   "https://github.com",
            "gmail":    "https://mail.google.com",
            "google":   "https://www.google.com",
        }

        # If it's a known website, open it through the sandbox
        if name in url_map:
            return self._open_url_via_sandbox(url_map[name], "brave", name)

        # If it's a raw URL
        if name.startswith("http://") or name.startswith("https://"):
            return self._open_url_via_sandbox(name, "brave", name)

        # Native app — try mouse-driven taskbar/Start search first for known apps
        if name in _NATIVE_SEARCH_APPS:
            result = self._launch_via_taskbar_search(name)
            if result:
                return result

        # Route through the sandbox (validates + dispatches via SystemActions)
        ok, err = self._sandbox_execute("open_app", {"app": name})
        if ok:
            time.sleep(2)
            return f"Opened {name}"
        if err:
            logging.warning(f"Vision open_app sandbox refused '{name}': {err}")

        # Fallback: keyboard-only Windows search
        pyautogui.hotkey("win")
        time.sleep(0.8)
        pyautogui.typewrite(name, interval=0.05)
        time.sleep(1)
        pyautogui.press("enter")
        time.sleep(2)
        return f"Searched and opened: {name}"

    def _launch_via_taskbar_search(self, name: str) -> str:
        """Click the taskbar Search button, type the app name, press Enter.

        Uses UIAutomation to locate the SearchButton reliably.  Returns an
        empty string when UIA is unavailable so callers can fall through.
        """
        try:
            import uiautomation as auto
        except ImportError:
            logging.debug("uiautomation not installed; skipping taskbar search launcher")
            return ""

        try:
            btn = auto.ButtonControl(AutomationId="SearchButton", searchDepth=12)
            if not btn.Exists(maxSearchSeconds=2):
                logging.debug("Taskbar SearchButton not found")
                return ""
            rect = btn.BoundingRectangle
            cx = int((rect.left + rect.right) / 2)
            cy = int((rect.top + rect.bottom) / 2)
            pyautogui.moveTo(cx, cy, duration=0.3)
            time.sleep(0.15)
            pyautogui.click(cx, cy)
            time.sleep(0.8)
            # Type the app name (ASCII-safe for common app names)
            try:
                name.encode("ascii")
                pyautogui.typewrite(name, interval=0.05)
            except UnicodeEncodeError:
                self._type({"text": name})
            time.sleep(1.2)
            pyautogui.press("enter")
            time.sleep(2.5)
            return f"Opened {name} via taskbar search"
        except Exception as exc:
            logging.warning(f"Taskbar search launch failed for '{name}': {exc}")
            return ""

    def _open_url_via_sandbox(self, url: str, browser: str, label: str) -> str:
        """Open a URL through the sandbox; fall back to a direct Brave launch."""
        ok, err = self._sandbox_execute("open_url", {"url": url, "browser": browser})
        if ok:
            time.sleep(4)
            return f"Opened {label} in {browser}"
        if err:
            # SecurityPolicyError — validation failed; do not bypass the sandbox.
            return f"FAILED: open_url blocked by sandbox safety checks ({err})"
        # Validation passed but launch failed — direct Brave launch fallback.
        return self._launch_url_in_brave(url, label)

    def _launch_url_in_brave(self, url: str, label: str) -> str:
        """Open a URL directly in Brave browser (fallback path)."""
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
        """Explicit open_url action for the AI to use — routed through the sandbox."""
        url = params.get("url", "")
        browser = params.get("browser", "brave").lower()
        return self._open_url_via_sandbox(url, browser, url)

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
        Close an application by name through the sandbox (privileged action —
        requires the gated approval flow checked in execute(), plus a
        single-use approval token consumed by SecureExecutionSandbox).
        Falls back to Alt+F4 when the app name is unknown to the sandbox.
        """
        name = params.get("name", "").lower().strip()
        if not name:
            name = "this"

        token = self._issue_token("close_app", {"app": name})
        ok, err = self._sandbox_execute("close_app", {"app": name}, approval_token=token)
        if ok:
            return f"Closed {name}"
        if err:
            return f"FAILED: close_app '{name}' blocked by sandbox ({err})"
        # Validation passed but the kill failed — Alt+F4 on the active window.
        pyautogui.hotkey("alt", "f4")
        time.sleep(0.5)
        return f"Sent Alt+F4 to close active window (app: {name})"

    def _close_window(self, params: dict) -> str:
        """Close the currently focused window with Alt+F4."""
        pyautogui.hotkey("alt", "f4")
        time.sleep(0.5)
        return "Closed active window (Alt+F4)"

    def _minimize_window(self, params: dict) -> str:
        """
        Minimise a window.  When *name* / *target* / *app* is given in params,
        find that specific window via SystemActions.manage_windows.  Otherwise
        minimise the currently focused window with Win+Down ×2.
        """
        target = (
            params.get("name") or params.get("target") or params.get("app") or ""
        ).strip()
        if target:
            try:
                from execution.system_actions import SystemActions

                ok, msg = SystemActions.manage_windows("minimize", target)
                if ok:
                    return f"Minimised {target}"
                return f"FAILED: could not minimise '{target}' — {msg}"
            except Exception as exc:
                logging.warning(f"Named minimize failed for '{target}': {exc}")
                return f"FAILED: could not minimise '{target}' — {exc}"

        pyautogui.hotkey("win", "down")
        time.sleep(0.25)
        pyautogui.hotkey("win", "down")
        time.sleep(0.3)
        return "Minimised active window (Win+Down x2)"

    def _focus_app(self, params: dict) -> str:
        """Bring an already-running application window to the foreground."""
        target = (
            params.get("name") or params.get("target") or params.get("app") or ""
        ).strip()
        if not target:
            return "FAILED: focus_app requires a 'name' parameter"
        try:
            from execution.system_actions import SystemActions

            ok = SystemActions.focus_app(target)
            if ok:
                return f"Focused {target}"
            return f"FAILED: could not focus '{target}' — window not found"
        except Exception as exc:
            logging.warning(f"focus_app failed for '{target}': {exc}")
            return f"FAILED: could not focus '{target}' — {exc}"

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
