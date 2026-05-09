import logging
import time
import re
import difflib
import pyautogui
import pyperclip
import psutil
import subprocess
import win32gui
import win32process
import win32con

class WhatsAppMessenger:
    """Sends WhatsApp messages via WhatsApp Web using coordinate-based automation."""

    WHATSAPP_URL = "https://web.whatsapp.com"
    T_PAGE_LOAD    = 10
    T_SEARCH_LOAD  = 3.0
    T_CHAT_OPEN    = 3.5
    T_AFTER_CLICK  = 0.5
    T_PASTE_SETTLE = 0.4
    T_SEND_CONFIRM = 1.5

    @staticmethod
    def _fuzzy_match(a: str, b: str) -> float:
        return difflib.SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()

    @staticmethod
    def _get_chat_header() -> str:
        try:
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
        try:
            result = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    if "WhatsApp" in title and "Chrome" not in title:
                        rect = win32gui.GetWindowRect(hwnd)
                        result.append(rect)
            win32gui.EnumWindows(cb, None)
            if result:
                l, t, r, b = result[0]
                return (l, t, r - l, b - t)
        except Exception as e:
            logging.debug(f"WhatsApp rect failed: {e}")
        return None

    @staticmethod
    def _click_message_box() -> bool:
        sw, sh = pyautogui.size()
        rect = WhatsAppMessenger._get_chrome_wa_rect()
        if rect:
            win_left, win_top, win_w, win_h = rect
            click_x = win_left + int(win_w * 0.70)
            click_y = win_top  + int(win_h * 0.92)
        else:
            click_x = int(sw * 0.70)
            click_y = int(sh * 0.92)
        MARGIN = 10
        click_x = max(MARGIN, min(click_x, sw - MARGIN))
        click_y = max(MARGIN, min(click_y, sh - MARGIN))
        pyautogui.click(click_x, click_y)
        time.sleep(WhatsAppMessenger.T_AFTER_CLICK)
        return True

    @staticmethod
    def send(target: str, message: str, say_fn=None) -> tuple:
        pyautogui.FAILSAFE = False
        pyautogui.PAUSE = 0.04
        
        if say_fn: say_fn(f"Opening WhatsApp Web for {target.title()}...", "CYAN")

        def _get_chrome_hwnd():
            found = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
                    try:
                        _, pid = win32process.GetWindowThreadProcessId(hwnd)
                        name = psutil.Process(pid).name().lower()
                        if "chrome" in name:
                            found.append(hwnd)
                    except: pass
            win32gui.EnumWindows(cb, None)
            return found[0] if found else None

        def _chrome_title(hwnd) -> str:
            try: return win32gui.GetWindowText(hwnd)
            except: return ""

        def _focus_hwnd(hwnd):
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                win32gui.SetForegroundWindow(hwnd)
            except: pass

        chrome_hwnd = _get_chrome_hwnd()
        if chrome_hwnd:
            _focus_hwnd(chrome_hwnd)
            time.sleep(0.8)
            if "WhatsApp" not in _chrome_title(chrome_hwnd):
                MAX_TABS = 25
                found_wa = False
                for i in range(MAX_TABS):
                    pyautogui.hotkey("ctrl", "tab")
                    time.sleep(0.35)
                    if "WhatsApp" in _chrome_title(chrome_hwnd):
                        found_wa = True
                        break
                if not found_wa:
                    pyautogui.hotkey("ctrl", "t")
                    time.sleep(0.4)
                    pyperclip.copy(WhatsAppMessenger.WHATSAPP_URL)
                    pyautogui.hotkey("ctrl", "l")
                    time.sleep(0.2)
                    pyautogui.hotkey("ctrl", "v")
                    pyautogui.press("enter")
                    time.sleep(WhatsAppMessenger.T_PAGE_LOAD)
        else:
            # Fallback to web browser open
            import webbrowser
            webbrowser.open(WhatsAppMessenger.WHATSAPP_URL)
            time.sleep(WhatsAppMessenger.T_PAGE_LOAD)

        pyautogui.press("escape")
        time.sleep(0.3)
        pyautogui.press("escape")
        pyautogui.hotkey("ctrl", "alt", "/")
        time.sleep(0.8)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("delete")
        pyperclip.copy(target)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(WhatsAppMessenger.T_SEARCH_LOAD)
        pyautogui.press("down")
        time.sleep(0.5)
        pyautogui.press("enter")
        time.sleep(WhatsAppMessenger.T_CHAT_OPEN)

        header = WhatsAppMessenger._get_chat_header()
        if header and WhatsAppMessenger._fuzzy_match(target, header) < 0.55:
            return False, f"Contact mismatch -- opened '{header}' instead of '{target}'."

        WhatsAppMessenger._click_message_box()
        pyperclip.copy(message)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(WhatsAppMessenger.T_PASTE_SETTLE)
        pyautogui.press("enter")
        time.sleep(WhatsAppMessenger.T_SEND_CONFIRM)
        
        return True, f"Message sent to {target.title()}."
