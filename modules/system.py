import logging
import os
import shutil
import subprocess
import webbrowser
import psutil
import win32gui
from datetime import datetime
import requests
from typing import Tuple, Optional, List

class SystemActions:
    """Enhanced system commands with robust local detection."""
    
    BROWSERS = {"chrome": "chrome.exe", "brave": "brave.exe", "edge": "msedge.exe"}
    _app_cache = {}

    @staticmethod
    def is_url(text: str) -> bool:
        text = text.lower().strip()
        if text.startswith(("http://", "https://", "www.", "c:\\", "d:\\")):
            return True
        if any(ext in text for ext in [".com", ".org", ".net", ".io", ".edu", ".py", ".exe", ".docx", ".pdf"]):
            return True
        return False

    @staticmethod
    def find_media_window() -> Tuple[bool, Optional[int], str]:
        result = [False, None, ""]
        def callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd): return
            title = win32gui.GetWindowText(hwnd).lower()
            if "youtube" in title and not result[0]:
                result[0], result[1], result[2] = True, hwnd, "youtube"
            elif "spotify" in title and not result[0]:
                result[0], result[1], result[2] = True, hwnd, "spotify"
            elif "vlc" in title and not result[0]:
                result[0], result[1], result[2] = True, hwnd, "vlc"
            elif "netflix" in title and not result[0]:
                result[0], result[1], result[2] = True, hwnd, "netflix"
            elif any(m in title for m in ["music", "video", "playing"]) and not result[0]:
                result[0], result[1], result[2] = True, hwnd, "general"
        win32gui.EnumWindows(callback, None)
        return tuple(result)

    @staticmethod
    def open_url(url: str, browser_name: str = None, force_new: bool = False):
        # Sandbox parity with execution/system_actions.py: never open an
        # unvalidated URL even from this legacy module.
        from core.sandbox import SecureExecutionSandbox
        if not SecureExecutionSandbox.is_safe_path(url, SecureExecutionSandbox.URL_EXECUTION_POLICY):
            import logging
            logging.error(f"modules.system.open_url: blocked unsafe URL {url!r}")
            return
        if browser_name and browser_name in SystemActions.BROWSERS:
            path = SystemActions._find_local_path(SystemActions.BROWSERS[browser_name])
            if path:
                cmd = [path, "--autoplay-policy=no-user-gesture-required", url]
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                return
        webbrowser.open(url, new=2 if force_new else 0)

    @staticmethod
    def _find_local_path(executable: str) -> Optional[str]:
        exec_lower = executable.lower()
        if exec_lower in SystemActions._app_cache:
            return SystemActions._app_cache[exec_lower]
        
        user_home = os.environ.get("USERPROFILE", "")
        priority_paths = [
            os.path.join(user_home, r"AppData\Local\Programs\Microsoft VS Code\Code.exe"),
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        ]
        for p in priority_paths:
            if exec_lower in p.lower() and os.path.exists(p):
                SystemActions._app_cache[exec_lower] = p
                return p
        
        path = shutil.which(executable)
        if path:
            SystemActions._app_cache[exec_lower] = path
            return path
        
        return None

    @staticmethod
    def get_startup_greeting() -> str:
        hour = datetime.now().hour
        if 5 <= hour < 12: return "Good Morning, Boss. Welcome back."
        elif 12 <= hour < 17: return "Good Afternoon, Boss. Welcome back."
        else: return "Good Evening, Boss. Welcome back."

    @staticmethod
    def get_time_info(info_type: str = "all") -> str:
        now = datetime.now()
        if "time" in info_type.lower(): return f"The current time is {now.strftime('%I:%M %p')} IST."
        elif "date" in info_type.lower(): return f"Today is {now.strftime('%A, %B %d, %Y')}."
        return f"It is currently {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."
