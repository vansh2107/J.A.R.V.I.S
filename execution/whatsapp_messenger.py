import os
import json
import time
import re
import sys
import logging
import requests
import urllib.parse
import subprocess
import threading
import datetime
from datetime import datetime, timedelta
import psutil
import pygetwindow as gw
import pyautogui
import pyperclip
import win32gui
from typing import Optional, Dict, Any, List, Tuple
import itertools
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction
from utilities.logger import JarvisLogger
import difflib
from execution.system_actions import SystemActions

class WhatsAppMessenger:
    """Sends WhatsApp messages via WhatsApp Web using coordinate-based automation.

    Why coordinates:
      WhatsApp Web's message box is a contenteditable div. Keyboard shortcuts
      (Ctrl+Shift+M, Tab) are unreliable because Chrome's focus model does not
      guarantee the div receives keyboard events. A direct pyautogui.click() on
      the message box area is the only method that reliably activates it.

    Architecture:
      1. Open / focus WA Web in Chrome
      2. Reset UI state (Escape x2)
      3. Open search (Ctrl+Alt+/)
      4. Paste contact name, wait for results
      5. Down + Enter to open chat, wait for render
      6. Verify chat header (window title fuzzy match)
      7. Click message box at computed screen coordinates
      8. Paste message via clipboard
      9. Press Enter to send
     10. Log result

    Failure policy: abort and report -- never send to wrong contact.
    """

    WHATSAPP_URL = "https://web.whatsapp.com"

    # Timing (seconds) -- increase on slow connections / machines
    T_PAGE_LOAD    = 10   # fresh WA Web load
    T_SEARCH_LOAD  = 3.0  # search results populate
    T_CHAT_OPEN    = 3.5  # chat panel renders
    T_AFTER_CLICK  = 0.5  # settle after clicking message box
    T_PASTE_SETTLE = 0.4  # settle after Ctrl+V
    T_SEND_CONFIRM = 1.5  # settle after Enter

    @staticmethod
    def _fuzzy_match(a: str, b: str) -> float:
        return difflib.SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()

    @staticmethod
    def _get_chat_header() -> str:
        """Read contact name from Chrome window title ("<contact> - WhatsApp")."""
        try:
            import subprocess
            ps = (
                "Get-Process | Where-Object {$_.MainWindowTitle -like '*WhatsApp*'} "
                "| Select-Object -ExpandProperty MainWindowTitle"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, text=True,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=5
            )
            for line in result.stdout.strip().splitlines():
                line = line.strip()
                if " - WhatsApp" in line:
                    return line.replace(" - WhatsApp", "").strip()
        except Exception as e:
            logging.debug(f"WhatsApp header read failed: {e}")
        return ""

    @staticmethod
    def _get_chrome_wa_rect() -> tuple:
        """Return (left, top, width, height) of the Chrome window showing WA Web.
        Returns None if not found.
        """
        try:
            import win32gui
            result = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    if "WhatsApp" in title and "Chrome" not in title:
                        # Chrome sets title to "<contact> - WhatsApp" or "WhatsApp"
                        rect = win32gui.GetWindowRect(hwnd)
                        result.append(rect)  # (left, top, right, bottom)
            win32gui.EnumWindows(cb, None)
            if result:
                l, t, r, b = result[0]
                return (l, t, r - l, b - t)
        except Exception as e:
            logging.debug(f"WhatsApp rect failed: {e}")
        return None

    @staticmethod
    def _click_message_box() -> bool:
        """Click the WA Web message input box using screen coordinates.

        WA Web layout (approximate, works across common screen sizes):
          - Message box is at the BOTTOM of the chat panel
          - Horizontally: right 60% of the screen (chat panel side)
          - Vertically: bottom 8-10% of the window height

        We compute the click point relative to the Chrome window rect so it
        works regardless of window size or position.
        Coordinates are clamped away from screen corners to prevent
        pyautogui fail-safe from triggering.
        Returns True if click was attempted.
        """
        sw, sh = pyautogui.size()

        rect = WhatsAppMessenger._get_chrome_wa_rect()

        if rect:
            win_left, win_top, win_w, win_h = rect
            # Message box: horizontally centered in right 60% of window,
            # vertically at ~92% of window height (near bottom)
            click_x = win_left + int(win_w * 0.70)
            click_y = win_top  + int(win_h * 0.92)
        else:
            # Fallback: use screen center-right, near bottom
            click_x = int(sw * 0.70)
            click_y = int(sh * 0.92)

        # Clamp coordinates: keep at least 10px away from every edge/corner
        # so pyautogui fail-safe never triggers
        MARGIN = 10
        click_x = max(MARGIN, min(click_x, sw - MARGIN))
        click_y = max(MARGIN, min(click_y, sh - MARGIN))

        logging.debug(f"WhatsApp: clicking message box at ({click_x}, {click_y})")
        pyautogui.click(click_x, click_y)
        time.sleep(WhatsAppMessenger.T_AFTER_CLICK)
        return True

    @staticmethod
    def send(target: str, message: str) -> tuple:
        """Send a WhatsApp message to target contact.

        Returns:
            (success: bool, feedback: str)
        """

        # Disable fail-safe — coordinates are clamped in _click_message_box()
        # so the mouse never reaches a screen corner accidentally.
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.04

        # -- Step 1: Open / focus WhatsApp Web in Chrome ----------------------
        # Strategy:
        #   1. Find the Chrome window via win32gui + psutil (process name check)
        #   2. Bring it to foreground
        #   3. Cycle through tabs with Ctrl+Tab, reading the window title after
        #      each switch — stop when title contains "WhatsApp"
        #   4. If WhatsApp tab not found after cycling all tabs → open new tab
        #   5. If Chrome not open at all → launch it fresh
        import jarvis
        jarvis.jarvis_say(f"Opening WhatsApp Web for {target.title()}, Boss.", Colors.CYAN)

        def _get_chrome_hwnd():
            """Return hwnd of the first visible Chrome window, or None."""
            try:
                import win32gui, win32con, win32process
                found = []
                def cb(hwnd, _):
                    if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
                        try:
                            _, pid = win32process.GetWindowThreadProcessId(hwnd)
                            name = psutil.Process(pid).name().lower()
                            if "chrome" in name:
                                found.append(hwnd)
                        except Exception:
                            pass
                win32gui.EnumWindows(cb, None)
                return found[0] if found else None
            except Exception as e:
                logging.debug(f"Chrome hwnd lookup failed: {e}")
            return None

        def _chrome_title(hwnd) -> str:
            try:
                return win32gui.GetWindowText(hwnd)
            except Exception:
                return ""

        def _focus_hwnd(hwnd):
            try:
                import win32con
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                win32gui.SetForegroundWindow(hwnd)
            except Exception as e:
                logging.debug(f"SetForegroundWindow failed: {e}")

        chrome_hwnd = _get_chrome_hwnd()

        if chrome_hwnd:
            _focus_hwnd(chrome_hwnd)
            time.sleep(0.8)

            # Check if the currently active tab is already WhatsApp
            if "WhatsApp" in _chrome_title(chrome_hwnd):
                logging.debug("WhatsApp tab already active.")
                time.sleep(0.5)
            else:
                # Cycle through tabs until we find WhatsApp or exhaust all tabs
                # Chrome shows up to ~20 tabs; we try up to 25 Ctrl+Tab presses
                MAX_TABS = 25
                found_wa = False
                for i in range(MAX_TABS):
                    pyautogui.hotkey("ctrl", "tab")
                    time.sleep(0.35)   # wait for title to update
                    title = _chrome_title(chrome_hwnd)
                    logging.debug(f"Tab {i+1}: {title!r}")
                    if "WhatsApp" in title:
                        found_wa = True
                        logging.debug("WhatsApp tab found and activated.")
                        break

                if not found_wa:
                    # WhatsApp not open in any tab — open new tab
                    logging.debug("WhatsApp tab not found — opening new tab.")
                    pyautogui.hotkey("ctrl", "t")
                    time.sleep(0.4)
                    pyperclip.copy(WhatsAppMessenger.WHATSAPP_URL)
                    pyautogui.hotkey("ctrl", "l")
                    time.sleep(0.2)
                    pyautogui.hotkey("ctrl", "v")
                    time.sleep(0.2)
                    pyautogui.press("enter")
                    import jarvis
                    jarvis.jarvis_say("Loading WhatsApp Web...", Colors.YELLOW)
                    time.sleep(WhatsAppMessenger.T_PAGE_LOAD)
                else:
                    time.sleep(1.0)  # let the tab settle after switching
        else:
            # Chrome not open at all — launch fresh
            SystemActions.open_url(WhatsAppMessenger.WHATSAPP_URL, browser_name="chrome")
            import jarvis
            jarvis.jarvis_say("Waiting for WhatsApp Web to load...", Colors.YELLOW)
            time.sleep(WhatsAppMessenger.T_PAGE_LOAD)

        # -- Step 2: Reset UI state -------------------------------------------
        pyautogui.press("escape")
        time.sleep(0.3)
        pyautogui.press("escape")
        time.sleep(0.2)

        # -- Step 3: Open search (Ctrl+Alt+/) ---------------------------------
        pyautogui.hotkey("ctrl", "alt", "/")
        time.sleep(0.8)
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.15)
        pyautogui.press("delete")
        time.sleep(0.15)

        # -- Step 4: Paste contact name ---------------------------------------
        pyperclip.copy(target)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(WhatsAppMessenger.T_SEARCH_LOAD)

        # -- Step 5: Open first result ----------------------------------------
        pyautogui.press("down")
        time.sleep(0.5)
        pyautogui.press("enter")
        time.sleep(WhatsAppMessenger.T_CHAT_OPEN)

        # -- Step 6: Verify chat header ---------------------------------------
        header = WhatsAppMessenger._get_chat_header()
        logging.debug(f"WhatsApp header: '{header}' | target: '{target}'")

        if header:
            similarity = WhatsAppMessenger._fuzzy_match(target, header)
            logging.debug(f"WhatsApp similarity: {similarity:.2f}")
            if similarity < 0.55:
                import jarvis
                jarvis.jarvis_say(
                    f"Chat opened is '{header}', not '{target}'. Aborting to avoid misfire, Boss.",
                    Colors.RED
                )
                JarvisLogger.log_action({
                    "intent": "whatsapp_send",
                    "target": target,
                    "success": False,
                    "error": f"header_mismatch: expected={target}, got={header}"
                })
                return False, f"Contact mismatch -- opened '{header}' instead of '{target}'."
        else:
            logging.debug("WhatsApp: could not read chat header, proceeding cautiously")

        # -- Step 7: Click the message input box (coordinate-based) ----------
        # This is the ONLY reliable way to focus a contenteditable div in Chrome.
        # Keyboard shortcuts (Ctrl+Shift+M, Tab) do not guarantee DOM focus.
        WhatsAppMessenger._click_message_box()

        # -- Step 8: Paste message --------------------------------------------
        pyperclip.copy(message)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(WhatsAppMessenger.T_PASTE_SETTLE)

        # Sanity check: if clipboard was overwritten by WA Web, retry
        try:
            if pyperclip.paste() != message:
                pyautogui.hotkey("ctrl", "a")
                time.sleep(0.1)
                pyautogui.press("delete")
                time.sleep(0.1)
                pyperclip.copy(message)
                pyautogui.hotkey("ctrl", "v")
                time.sleep(0.4)
        except Exception:
            pass

        # -- Step 9: Send -----------------------------------------------------
        pyautogui.press("enter")
        time.sleep(WhatsAppMessenger.T_SEND_CONFIRM)

        # -- Step 10: Confirm -------------------------------------------------
        import jarvis
        jarvis.jarvis_say(f"Message sent to {target.title()}, Boss.", Colors.GREEN)
        JarvisLogger.log_action({
            "intent": "whatsapp_send",
            "target": target,
            "message_length": len(message),
            "header_verified": bool(header),
            "success": True
        })
        return True, f"Message sent to {target.title()}."
