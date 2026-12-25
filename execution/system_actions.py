from memory.persistent_memory import JarvisMemory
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
import webbrowser
import shutil
import win32process
from execution.file_opener import FileOpener
from memory.app_cache import LocalAppCache

class SystemActions:
    """Enhanced system commands with robust local detection."""
    
    BROWSERS = {"chrome": "chrome.exe", "brave": "brave.exe", "edge": "msedge.exe"}
    _app_cache = {} # NEW: Cache to remember app locations

    @staticmethod
    def find_media_window() -> Tuple[bool, Optional[int], str]:
        """Scans open windows for active media sources.
        
        Returns: (found, hwnd, media_type)
        media_type: "youtube", "spotify", "vlc", "netflix", "general"
        """
        result = [False, None, ""] # found, hwnd, type
        
        def callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd): 
                return
            title = win32gui.GetWindowText(hwnd).lower()
            
            # Priority order: YouTube > Spotify > VLC > Netflix > General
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
    def is_media_active() -> bool:
        """Detects if any media-related window is active or app is running."""
        # Check for media windows
        found, _, _ = SystemActions.find_media_window()
        if found: 
            return True
        
        # Check for Spotify process (often runs in tray)
        try:
            for proc in psutil.process_iter(['name']):
                if 'spotify' in proc.info['name'].lower():
                    return True
        except: 
            pass
        
        return False

    @staticmethod
    def open_url(url: str, browser_name: str = None, force_new: bool = False):
        """# UPDATED: Opens URL with optional new tab enforcement."""
        from core.sandbox import SecureExecutionSandbox
        from jarvis import jarvis_say, Colors
        
        # 1. Validate the URL under URL_EXECUTION_POLICY
        if not SecureExecutionSandbox.is_safe_path(url, SecureExecutionSandbox.URL_EXECUTION_POLICY):
            logging.error(f"open_url: blocked unsafe URL navigation {url!r}")
            jarvis_say("Access denied, Boss. The target URL is classified as unsafe or contains command injection patterns.", Colors.RED)
            return

        if browser_name and browser_name in SystemActions.BROWSERS:
            path = SystemActions._find_local_path(SystemActions.BROWSERS[browser_name])
            if path:
                # 2. Validate browser path under OPEN_APP_POLICY
                if not SecureExecutionSandbox.is_safe_path(path, SecureExecutionSandbox.OPEN_APP_POLICY):
                    logging.error(f"open_url: blocked unsafe browser path {path!r}")
                    jarvis_say("Access denied, Boss. The browser path is outside whitelisted boundaries.", Colors.RED)
                    return False
                # Chromium based browsers usually open in new tab by default if already running.
                cmd = [path, "--autoplay-policy=no-user-gesture-required", url]
                try:
                    proc = subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                except OSError as exc:
                    # Launch failure (missing exe, blocked by policy): report it
                    # instead of failing silently — callers announce this action.
                    logging.error(f"open_url: failed to launch {browser_name}: {exc}")
                    return False
                # Brief settle check: a browser that dies instantly (profile
                # lock, corrupt install) must not be reported as opened.
                try:
                    proc.wait(timeout=0.4)
                    if proc.returncode not in (0, None):
                        logging.warning(
                            f"open_url: {browser_name} exited immediately "
                            f"(code {proc.returncode}) — tab may not have opened"
                        )
                        return False
                except subprocess.TimeoutExpired:
                    pass  # still running: normal for a browser
                return True
            logging.warning(f"open_url: browser '{browser_name}' executable not found")

        # Fallback to webbrowser. Return the verified result: new=2 always
        # spawns a request, so the return value reflects whether the OS
        # accepted it — never claim a navigation that was not dispatched.
        # new=2: open in new tab if possible. new=0: same window if possible.
        try:
            return bool(webbrowser.open(url, new=2 if force_new else 0))
        except Exception as exc:
            logging.error(f"open_url: webbrowser fallback failed for {url!r}: {exc}")
            return False

    @staticmethod
    def _find_local_path(executable: str) -> Optional[str]:
        """# UPDATED: Smart Search - Priority -> Cache -> PATH -> Targeted Scan."""
        exec_lower = executable.lower()
        
        # 1. Check Cache (Instant)
        if exec_lower in SystemActions._app_cache:
            return SystemActions._app_cache[exec_lower]

        # 2. Check Priority Paths
        user_home = os.environ.get("USERPROFILE", "")
        priority_paths = [
            os.path.join(user_home, r"AppData\Local\Programs\Microsoft VS Code\Code.exe"),
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        ]
        for p in priority_paths:
            if exec_lower in p.lower() and os.path.exists(p):
                SystemActions._app_cache[exec_lower] = p
                return p

        # 3. Check PATH
        path = shutil.which(executable)
        if path:
            SystemActions._app_cache[exec_lower] = path
            return path

        # 4. Targeted Scan (Smarter & Faster than os.walk)
        common_dirs = [
            os.environ.get("ProgramFiles", "C:\\Program Files"),
            os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"),
            os.path.join(os.environ.get("LocalAppData", ""), "Programs")
        ]
        
        for base in common_dirs:
            if not os.path.exists(base): continue
            try:
                # Look into each app's main folder
                for item in os.listdir(base):
                    item_path = os.path.join(base, item)
                    if os.path.isdir(item_path):
                        # Check root of app folder and common subfolders
                        for sub in ["", "bin", "Application", "browser"]:
                            search_dir = os.path.join(item_path, sub)
                            if not os.path.exists(search_dir): continue
                            
                            # Check for the exe in this specific directory
                            potential_path = os.path.join(search_dir, executable)
                            if os.path.exists(potential_path):
                                SystemActions._app_cache[exec_lower] = potential_path
                                return potential_path
            except: continue
            
        return None

    @staticmethod
    def get_startup_greeting() -> str:
        """# NEW: Returns a time-aware greeting for initialization."""
        hour = datetime.now().hour
        if 5 <= hour < 12:
            greet = "Good Morning"
        elif 12 <= hour < 17:
            greet = "Good Afternoon"
        else:
            greet = "Good Evening"
        return f"{greet}, Boss. Welcome back."

    @staticmethod
    def get_time_info(info_type: str = "all") -> str:
        """# NEW: Returns accurate local system time or date."""
        now = datetime.now()
        if "time" in info_type.lower():
            return f"The current time is {now.strftime('%I:%M %p')} IST."
        elif "date" in info_type.lower():
            return f"Today is {now.strftime('%A, %B %d, %Y')}."
        else:
            return f"It is currently {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."

    @staticmethod
    def get_weather_info(location: Any = "") -> str:
        """# NEW: Fetches live weather info for a location."""
        if not location:
            location = os.getenv("DEFAULT_CITY", "")
        if not location:
            return "Please specify a location, Boss. Example: weather in Mumbai."
        
        if isinstance(location, list):
            location_str = " ".join(str(loc) for loc in location)
        else:
            location_str = str(location)

        try:
            # Using wttr.in (Free, no-key weather service)
            # format=%C+%t -> Condition + Temperature
            from core.http_service import CentralHTTPService
            response = CentralHTTPService.get_session().get(f"https://wttr.in/{location_str}?format=%C+%t", timeout=5)
            if response.status_code == 200:
                weather_data = response.text
                return f"The current weather in {location_str.capitalize()} is {weather_data}."
        except Exception as e:
            logging.debug(f"Weather fetch failed: {e}")
        return f"I'm sorry, Boss. I couldn't fetch the weather for {location_str} right now."

    @staticmethod
    def _get_volume_control():
        """Return the pycaw IAudioEndpointVolume interface, or None on failure."""
        try:
            from pycaw.pycaw import AudioUtilities
            speakers = AudioUtilities.GetSpeakers()
            return speakers.EndpointVolume
        except Exception as e:
            logging.warning(f"_get_volume_control: pycaw unavailable: {e}")
            return None

    @staticmethod
    def get_current_volume() -> int:
        """Get current system volume level (0-100). Returns -1 if unavailable."""
        vol = SystemActions._get_volume_control()
        if vol is None:
            return -1
        try:
            return round(vol.GetMasterVolumeLevelScalar() * 100)
        except Exception as e:
            logging.warning(f"get_current_volume failed: {e}")
            return -1

    @staticmethod
    def set_volume(level: int) -> bool:
        """Set system volume to exact level (0-100)."""
        vol = SystemActions._get_volume_control()
        if vol is None:
            return False
        try:
            level = max(0, min(100, int(level)))
            vol.SetMasterVolumeLevelScalar(level / 100.0, None)
            logging.debug(f"Volume set to {level}%")
            return True
        except Exception as e:
            logging.error(f"set_volume failed: {e}")
            return False

    @staticmethod
    def increase_volume(percent: int = 10) -> tuple:
        """Increase system volume by percent. Returns (success, new_level, message)."""
        vol = SystemActions._get_volume_control()
        if vol is None:
            return False, 0, "Audio control unavailable"
        try:
            current = vol.GetMasterVolumeLevelScalar()
            new_level = min(1.0, current + percent / 100.0)
            vol.SetMasterVolumeLevelScalar(new_level, None)
            new_pct = round(new_level * 100)
            logging.debug(f"Volume increased by {percent}% → {new_pct}%")
            return True, new_pct, f"Volume increased to {new_pct}%"
        except Exception as e:
            logging.error(f"increase_volume failed: {e}")
            return False, 0, str(e)

    @staticmethod
    def decrease_volume(percent: int = 10) -> tuple:
        """Decrease system volume by percent. Returns (success, new_level, message)."""
        vol = SystemActions._get_volume_control()
        if vol is None:
            return False, 0, "Audio control unavailable"
        try:
            current = vol.GetMasterVolumeLevelScalar()
            new_level = max(0.0, current - percent / 100.0)
            vol.SetMasterVolumeLevelScalar(new_level, None)
            new_pct = round(new_level * 100)
            logging.debug(f"Volume decreased by {percent}% → {new_pct}%")
            return True, new_pct, f"Volume decreased to {new_pct}%"
        except Exception as e:
            logging.error(f"decrease_volume failed: {e}")
            return False, 0, str(e)

    @staticmethod
    def mute_volume() -> bool:
        """Mute system audio. Returns True on success."""
        vol = SystemActions._get_volume_control()
        if vol is None:
            return False
        try:
            vol.SetMute(1, None)
            logging.debug("Volume muted")
            return True
        except Exception as e:
            logging.error(f"mute_volume failed: {e}")
            return False

    @staticmethod
    def unmute_volume() -> bool:
        """Unmute system audio. Returns True on success."""
        vol = SystemActions._get_volume_control()
        if vol is None:
            return False
        try:
            vol.SetMute(0, None)
            logging.debug("Volume unmuted")
            return True
        except Exception as e:
            logging.error(f"unmute_volume failed: {e}")
            return False

    @staticmethod
    def _window_matches(target: str, title: str, proc_name: str) -> bool:
        """True when a window belongs to `target`.

        Matches the title or process name, plus the installed-app name from
        WINDOWS_APPS: Windows 11 Explorer windows are titled "Downloads" or
        "Documents", so "file explorer" would otherwise match nothing.
        """
        if target == "code":
            # A bare "code" means the editor; a plain substring match would
            # also hit "Claude Code".
            return proc_name == "code.exe" or (
                "visual studio code" in title and "claude" not in title)
        if target in title or target in proc_name:
            return True
        # Browser windows are titled per page ("Article - Google Chrome"),
        # so a bare browser name must also match the owning process.
        _browser_procs = {"chrome": "chrome.exe", "brave": "brave.exe",
                          "edge": "msedge.exe", "msedge": "msedge.exe",
                          "firefox": "firefox.exe"}
        if target in _browser_procs and proc_name == _browser_procs[target]:
            return True
        exe = SystemActions.WINDOWS_APPS.get(target, "")
        exe_base = exe.rsplit("\\", 1)[-1].replace(".exe", "").lower()
        if exe_base and exe_base == proc_name.replace(".exe", ""):
            return True
        # Explorer windows are titled by folder name, not by the app.
        if target in ("file explorer", "explorer") and proc_name == "explorer.exe":
            return True
        return False

    @staticmethod
    def _find_window(target: str) -> Optional[int]:
        """First visible window handle matching `target`, else None."""
        target = SystemActions.resolve_target(target).lower().strip()
        found = []

        def callback(hwnd, _):
            if found or not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).lower()
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc_name = psutil.Process(pid).name().lower()
            except Exception:
                proc_name = ""
            if SystemActions._window_matches(target, title, proc_name):
                found.append(hwnd)

        win32gui.EnumWindows(callback, None)
        return found[0] if found else None

    @staticmethod
    def focus_app(target: str) -> bool:
        """# UPDATED: Robust window focusing using Title and Process Name."""
        # "switch to claude" arrives as "cloud" from speech recognition.
        target = SystemActions.resolve_target(target).lower().strip()
        found = False

        def callback(hwnd, extra):
            nonlocal found
            if not win32gui.IsWindowVisible(hwnd): return
            title = win32gui.GetWindowText(hwnd).lower()

            # Check Process Name as well
            proc_name = ""
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc_name = psutil.Process(pid).name().lower()
            except: pass

            if SystemActions._window_matches(target, title, proc_name):
                try:
                    # Windows Focus Stealing Bypass
                    pyautogui.press('alt')
                    win32gui.ShowWindow(hwnd, 9) # RESTORE
                    win32gui.SetForegroundWindow(hwnd)
                    logging.debug(f"Switched to window: {win32gui.GetWindowText(hwnd)}")
                    found = True
                except: pass

        win32gui.EnumWindows(callback, None)
        return found

    # App-name tokens SpeechRecognition commonly returns for an editor name.
    _APP_TOKEN_ALIASES = {
        "code": "vs code", "vscode": "vs code", "claude": "claude",
    }

    @staticmethod
    def resolve_target(target: str) -> str:
        """Canonical app/site name for a spoken target.

        Speech recognition is phonetically sloppy: "claude" arrives as
        "cloud", "claude code" as "cloud code". Without this, "switch to
        claude" focused nothing and "open Cloud desktop" opened a
        nonexistent app. Only exact known names are rewritten: unknown
        targets are returned untouched so real apps called "Cloud" survive.
        """
        t = (target or "").lower().strip()
        if not t:
            return t
        known = set(SystemActions.WEB_APPS) | set(SystemActions.WINDOWS_APPS)
        if t in known:
            return t
        # "claude code" / "cloud code" → claude, "vs code" stays vs code.
        if t.endswith(" code") and t not in ("vs code", "visual studio code"):
            head = t[:-5].strip()
            if head in ("claude", "cloud", "clawed", "clod"):
                return "claude"
        # "Cloud desktop" / "claude desktop" → claude (no app is named
        # "... desktop"; the desktop app is still the claude target).
        if t.endswith(" desktop") and t[:-8].strip() in ("claude", "cloud", "clawed", "clod"):
            return "claude"
        homophones = {"cloud": "claude", "clawed": "claude", "clod": "claude"}
        if t in homophones and homophones[t] in known:
            return homophones[t]
        return t

    @staticmethod
    def find_file(query: str) -> Tuple[bool, str]:
        """Search the local disk for a file/folder and report where it is.

        "find my file report.pdf" is a LOCAL lookup: it must never be turned
        into a web search. Returns (found, speakable message).
        """
        query = (query or "").strip()
        if not query:
            return False, "What should I look for, Boss?"
        # Strip filler so "my file report.pdf" searches for "report.pdf".
        clean = re.sub(r"\b(my|the|a|an|file|files|folder|document|documents)\b", " ", query.lower()).strip()
        clean = re.sub(r"\s+", " ", clean) or query.lower()
        try:
            result = FileOpener.find(clean)
        except Exception as e:
            logging.warning(f"find_file: FileOpener failed: {e}")
            return False, f"I couldn't search your files right now, Boss: {e}"
        if result:
            path, count = result
            extra = f" ({count} matches, showing the most recent)" if count > 1 else ""
            return True, f"Found it, Boss: {path}{extra}"
        return False, f"I couldn't find '{clean}' on your PC, Boss."

    @staticmethod
    def write_file(file_path: str, code: str) -> Tuple[bool, str]:
        """# NEW: Write code to a file on the local system.

        Safely validates the file path under the sandbox execution policy,
        then writes the provided code string to disk.

        Args:
            file_path: Absolute path where the code should be saved.
            code: The code content to write to the file.

        Returns:
            (success: bool, message: str) - tuple indicating success and a
            human-readable message.
        """
        try:
            from core.sandbox import SecureExecutionSandbox
            if not SecureExecutionSandbox.is_safe_path(file_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"write_file: blocked unsafe file path {file_path!r}")
                return False, f"Access denied, Boss. The target path {file_path} is outside whitelisted boundaries."

            # Ensure parent directory exists
            parent_dir = os.path.dirname(file_path)
            if parent_dir and not os.path.exists(parent_dir):
                os.makedirs(parent_dir, exist_ok=True)

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(code)

            logging.info(f"write_file: successfully wrote to {file_path!r}")
            return True, f"Successfully saved code to {file_path}, Boss."
        except Exception as e:
            logging.error(f"write_file: failed to write {file_path!r}: {e}")
            return False, f"Failed to save code: {e}, Boss."

    @staticmethod
    def move_file(source_path: str, dest_path: str) -> Tuple[bool, str]:
        """# NEW: Move a file from one location to another.

        Safely validates both paths under the sandbox execution policy,
        then moves the file from source to destination.

        Args:
            source_path: Current location of the file.
            dest_path: Destination where the file should be moved to.

        Returns:
            (success: bool, message: str) - tuple indicating success and a
            human-readable message.
        """
        try:
            from core.sandbox import SecureExecutionSandbox
            if not SecureExecutionSandbox.is_safe_path(source_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"move_file: blocked unsafe source path {source_path!r}")
                return False, f"Access denied, Boss. The source path {source_path} is outside whitelisted boundaries."
            if not SecureExecutionSandbox.is_safe_path(dest_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"move_file: blocked unsafe destination path {dest_path!r}")
                return False, f"Access denied, Boss. The destination path {dest_path} is outside whitelisted boundaries."

            # Ensure destination directory exists
            dest_dir = os.path.dirname(dest_path)
            if dest_dir and not os.path.exists(dest_dir):
                os.makedirs(dest_dir, exist_ok=True)

            shutil.move(source_path, dest_path)
            logging.info(f"move_file: successfully moved {source_path!r} to {dest_path!r}")
            return True, f"Successfully moved file to {dest_path}, Boss."
        except Exception as e:
            logging.error(f"move_file: failed to move {source_path!r} to {dest_path!r}: {e}")
            return False, f"Failed to move file: {e}, Boss."

    @staticmethod
    def rename_file(old_path: str, new_path: str) -> Tuple[bool, str]:
        """# NEW: Rename a file from old name to new name.

        Safely validates both paths under the sandbox execution policy,
        then renames the file.

        Args:
            old_path: Current file path.
            new_path: New file path (including new name).

        Returns:
            (success: bool, message: str) - tuple indicating success and a
            human-readable message.
        """
        try:
            from core.sandbox import SecureExecutionSandbox
            if not SecureExecutionSandbox.is_safe_path(old_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"rename_file: blocked unsafe old path {old_path!r}")
                return False, f"Access denied, Boss. The original path {old_path} is outside whitelisted boundaries."
            if not SecureExecutionSandbox.is_safe_path(new_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"rename_file: blocked unsafe new path {new_path!r}")
                return False, f"Access denied, Boss. The new path {new_path} is outside whitelisted boundaries."

            # Ensure destination directory exists
            new_dir = os.path.dirname(new_path)
            if new_dir and not os.path.exists(new_dir):
                os.makedirs(new_dir, exist_ok=True)

            os.rename(old_path, new_path)
            logging.info(f"rename_file: successfully renamed {old_path!r} to {new_path!r}")
            return True, f"Successfully renamed file to {new_path}, Boss."
        except Exception as e:
            logging.error(f"rename_file: failed to rename {old_path!r} to {new_path!r}: {e}")
            return False, f"Failed to rename file: {e}, Boss."

    @staticmethod
    def delete_file(file_path: str) -> Tuple[bool, str]:
        """# NEW: Delete a file from the local system.

        Safely validates the file path under the sandbox execution policy,
        then deletes the file.

        Args:
            file_path: Path of the file to delete.

        Returns:
            (success: bool, message: str) - tuple indicating success and a
            human-readable message.
        """
        try:
            from core.sandbox import SecureExecutionSandbox
            if not SecureExecutionSandbox.is_safe_path(file_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"delete_file: blocked unsafe file path {file_path!r}")
                return False, f"Access denied, Boss. The file path {file_path} is outside whitelisted boundaries."

            if not os.path.exists(file_path):
                return False, f"File not found, Boss. The file {file_path} does not exist."

            os.remove(file_path)
            logging.info(f"delete_file: successfully deleted {file_path!r}")
            return True, f"Successfully deleted {file_path}, Boss."
        except Exception as e:
            logging.error(f"delete_file: failed to delete {file_path!r}: {e}")
            return False, f"Failed to delete file: {e}, Boss."

    @staticmethod
    def copy_file(source_path: str, dest_path: str) -> Tuple[bool, str]:
        """# NEW: Copy a file from one location to another.

        Safely validates both paths under the sandbox execution policy,
        then copies the file from source to destination.

        Args:
            source_path: Current location of the file.
            dest_path: Destination where the file should be copied to.

        Returns:
            (success: bool, message: str) - tuple indicating success and a
            human-readable message.
        """
        try:
            from core.sandbox import SecureExecutionSandbox
            if not SecureExecutionSandbox.is_safe_path(source_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"copy_file: blocked unsafe source path {source_path!r}")
                return False, f"Access denied, Boss. The source path {source_path} is outside whitelisted boundaries."
            if not SecureExecutionSandbox.is_safe_path(dest_path, SecureExecutionSandbox.OPEN_APP_POLICY):
                logging.error(f"copy_file: blocked unsafe destination path {dest_path!r}")
                return False, f"Access denied, Boss. The destination path {dest_path} is outside whitelisted boundaries."

            # Ensure destination directory exists
            dest_dir = os.path.dirname(dest_path)
            if dest_dir and not os.path.exists(dest_dir):
                os.makedirs(dest_dir, exist_ok=True)

            shutil.copy2(source_path, dest_path)
            logging.info(f"copy_file: successfully copied {source_path!r} to {dest_path!r}")
            return True, f"Successfully copied file to {dest_path}, Boss."
        except Exception as e:
            logging.error(f"copy_file: failed to copy {source_path!r} to {dest_path!r}: {e}")
            return False, f"Failed to copy file: {e}, Boss."

    @staticmethod
    def _browser_windows() -> list:
        """Visible browser windows as [hwnd], most recently focused first.

        Tab commands (Ctrl+T/Ctrl+Tab/Ctrl+W) act on whatever browser window
        has focus, so the caller must focus the right one first instead of
        sending keys to whatever app happens to be in front.
        """
        found = []

        def callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return
            if not win32gui.GetWindowText(hwnd):
                return
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc = psutil.Process(pid).name().lower()
            except Exception:
                return
            if any(b in proc for b in ("chrome", "brave", "msedge", "firefox", "opera")):
                found.append((hwnd, win32gui.GetWindowText(hwnd)))

        win32gui.EnumWindows(callback, None)
        if not found:
            return []
        # EnumWindows is z-order: topmost window first, which is the one the
        # user is actually looking at.
        return [hwnd for hwnd, _title in found]

    @staticmethod
    def control_browser(action: str, count: int = 1, browser_name: str = None) -> Tuple[bool, str]:
        """Tab-level browser control: new / next / prev / switch N / close.

        Only sends keyboard shortcuts to a real browser window so Ctrl+W can
        never close an unrelated app (e.g. a document editor).
        """
        windows = SystemActions._browser_windows()
        if not windows:
            return False, "No browser window is open"

        # Always act on the browser the user is looking at (topmost window).
        # Tab commands address tabs inside it, not other windows.
        target_hwnd = windows[0]

        try:
            pyautogui.press('alt')  # focus-stealing bypass, same as focus_app
            win32gui.ShowWindow(target_hwnd, 9)
            win32gui.SetForegroundWindow(target_hwnd)
            time.sleep(0.4)
        except Exception as e:
            return False, f"Could not focus the browser window: {e}"

        if action == "new":
            pyautogui.hotkey('ctrl', 't')
            return True, "Opened a new tab"
        if action == "next":
            pyautogui.hotkey('ctrl', 'tab')
            return True, "Switched to the next tab"
        if action == "prev":
            pyautogui.hotkey('ctrl', 'shift', 'tab')
            return True, "Switched to the previous tab"
        if action == "close":
            pyautogui.hotkey('ctrl', 'w')
            return True, "Closed the tab"
        if action == "switch":
            # Chromium supports Ctrl+N to jump to the Nth tab (1-8).
            if 1 <= count <= 8:
                pyautogui.hotkey('ctrl', str(count))
                return True, f"Switched to tab {count}"
            # Beyond 8: step forward from the current tab.
            for _ in range(max(1, count - 1)):
                pyautogui.hotkey('ctrl', 'tab')
                time.sleep(0.1)
            return True, f"Moved {count - 1} tabs forward"
        return False, f"Unknown tab action '{action}'"

    @staticmethod
    def manage_windows(action: str, target: str = None) -> Tuple[bool, str]:
        """Window management: minimize / maximize / restore / show desktop.

        Without a target it works on the foreground window so "minimize this"
        matches what the user is looking at; with one ("minimize brave") it
        resolves that window first. "show desktop" toggles everything.
        """
        hwnd = win32gui.GetForegroundWindow()
        if target == "*":
            if action != "minimize":
                return False, f"'all windows' is only supported for minimize"
            count = [0]

            def callback(h, _):
                if (win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h)
                        and not win32gui.IsIconic(h)):
                    win32gui.ShowWindow(h, 6)  # SW_MINIMIZE
                    count[0] += 1

            win32gui.EnumWindows(callback, None)
            return True, f"Minimized {count[0]} window(s)"
        if target:
            hwnd = SystemActions._find_window(target)
            if not hwnd:
                return False, f"No window found for '{target}'"
        elif not hwnd and action != "show_desktop":
            return False, "No active window"

        if action == "minimize":
            win32gui.ShowWindow(hwnd, 6)  # SW_MINIMIZE
            return True, "Minimized the window"
        if action == "maximize":
            win32gui.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            return True, "Maximized the window"
        if action == "restore":
            win32gui.ShowWindow(hwnd, 9)  # SW_RESTORE
            return True, "Restored the window"
        if action == "show_desktop":
            # Win+D is the toggle Windows itself implements; ShowWindow over
            # every window cannot restore a minimized desktop afterwards.
            pyautogui.hotkey('win', 'd')
            return True, "Toggled the desktop"
        return False, f"Unknown window action '{action}'"

    @staticmethod
    def send_keys(text: str) -> Tuple[bool, str]:
        """Type literal text into the foreground window.

        Used by "type hello world". The text is sent as keystrokes, not
        executed, so it can never run as a command.
        """
        if not text:
            return False, "Nothing to type"
        pyautogui.typewrite(text, interval=0.02)
        return True, f"Typed: {text[:60]}"

    # # NEW: Known web app URL map — checked before domain guessing or Google search
    WEB_APPS = {
        # AI tools
        "chatgpt":      "https://chat.openai.com",
        "claude":       "https://claude.ai",
        "gemini":       "https://gemini.google.com",
        "perplexity":   "https://www.perplexity.ai",
        "copilot":      "https://copilot.microsoft.com",
        "grok":         "https://grok.x.ai",
        # Social / messaging
        "instagram":    "https://www.instagram.com",
        "twitter":      "https://twitter.com",
        "x":            "https://x.com",
        "facebook":     "https://www.facebook.com",
        "whatsapp":     "https://web.whatsapp.com",
        "telegram":     "https://web.telegram.org",
        "linkedin":     "https://www.linkedin.com",
        "reddit":       "https://www.reddit.com",
        "discord":      "https://discord.com/app",
        "snapchat":     "https://web.snapchat.com",
        # Google services
        "gmail":        "https://mail.google.com",
        "google drive": "https://drive.google.com",
        "drive":        "https://drive.google.com",
        "google docs":  "https://docs.google.com",
        "docs":         "https://docs.google.com",
        "google sheets":"https://sheets.google.com",
        "sheets":       "https://sheets.google.com",
        "google meet":  "https://meet.google.com",
        "meet":         "https://meet.google.com",
        "google maps":  "https://maps.google.com",
        "maps":         "https://maps.google.com",
        "google photos":"https://photos.google.com",
        "photos":       "https://photos.google.com",
        "google calendar": "https://calendar.google.com",
        "calendar":     "https://calendar.google.com",
        # Media / entertainment
        "youtube":      "https://www.youtube.com",
        "crex":         "https://crex.live",
        "crex live":    "https://crex.live",
        "netflix":      "https://www.netflix.com",
        "prime video":  "https://www.primevideo.com",
        "hotstar":      "https://www.hotstar.com",
        "spotify":      "https://open.spotify.com",
        "soundcloud":   "https://soundcloud.com",
        "twitch":       "https://www.twitch.tv",
        # Dev / productivity
        "github":       "https://github.com",
        "gitlab":       "https://gitlab.com",
        "stackoverflow":"https://stackoverflow.com",
        "stack overflow":"https://stackoverflow.com",
        "notion":       "https://www.notion.so",
        "figma":        "https://www.figma.com",
        "trello":       "https://trello.com",
        "jira":         "https://www.atlassian.com/software/jira",
        "vercel":       "https://vercel.com",
        "netlify":      "https://netlify.com",
        "replit":       "https://replit.com",
        "codepen":      "https://codepen.io",
        # Shopping / finance
        "amazon":       "https://www.amazon.in",
        "flipkart":     "https://www.flipkart.com",
        "paytm":        "https://paytm.com",
        "zerodha":      "https://kite.zerodha.com",
        # Misc
        "wikipedia":    "https://www.wikipedia.org",
        "translate":    "https://translate.google.com",
        "canva":        "https://www.canva.com",
        "zoom":         "https://zoom.us",
        "teams":        "https://teams.microsoft.com",
        "outlook":      "https://outlook.live.com",
    }

    @staticmethod
    def is_url(text: str) -> bool:
        """# NEW: Returns True if text looks like a direct URL rather than an app name.

        Accepts:
          - https://github.com/user/repo
          - http://example.com
          - www.instagram.com
          - github.com/user          (dot present, no spaces in domain, has a TLD)

        Rejects:
          - vscode  (no dot)
          - file.txt / setup.exe / doc.pdf  (known file extensions)
          - open brave  (spaces before the dot)
        """
        text = text.strip().lower()

        # Explicit scheme — always a URL
        if text.startswith(("http://", "https://", "www.")):
            return True

        # Must contain a dot to be a URL
        if "." not in text:
            return False

        # Reject known non-URL file extensions
        non_url_exts = (".exe", ".txt", ".pdf", ".docx", ".xlsx", ".zip",
                        ".png", ".jpg", ".jpeg", ".gif", ".mp3", ".mp4",
                        ".py", ".js", ".html", ".css", ".json", ".log")
        if text.endswith(non_url_exts):
            return False

        # Domain part (before any path) must have no spaces
        domain_part = text.split("/")[0]
        if " " in domain_part:
            return False

        # Domain must contain a recognised TLD-like suffix after the dot
        # e.g. "github.com", "google.co.in", "example.org"
        tld = domain_part.rsplit(".", 1)[-1]
        if len(tld) < 2 or not tld.isalpha():
            return False

        return True

    @staticmethod
    def normalize_url(url: str) -> str:
        """# NEW: Ensures a URL has a scheme. Prepends https:// if missing."""
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        return url

    # Windows URI schemes + UWP shell IDs + built-in exe shortcuts
    WINDOWS_APPS = {
        # UWP / Store apps — launched via shell:AppsFolder
        "whatsapp":     "shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
        "telegram":     "shell:AppsFolder\\TelegramMessengerLLP.TelegramDesktop_t4vj0pshhgkwm!Telegram",
        "spotify":      "shell:AppsFolder\\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify",
        "netflix":      "shell:AppsFolder\\4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix",
        "prime video":  "shell:AppsFolder\\AmazonVideo.PrimeVideo_pwbj9vvecjh7j!App",
        "disney":       "shell:AppsFolder\\Disney.37853FC22B2CE_6rarf9sa4v8jt!App",
        "xbox":         "shell:AppsFolder\\Microsoft.XboxApp_8wekyb3d8bbwe!Microsoft.XboxApp",
        "photos":       "shell:AppsFolder\\Microsoft.Windows.Photos_8wekyb3d8bbwe!App",
        "store":        "shell:AppsFolder\\Microsoft.WindowsStore_8wekyb3d8bbwe!App",
        "mail":         "shell:AppsFolder\\microsoft.windowscommunicationsapps_8wekyb3d8bbwe!microsoft.windowslive.mail",
        "calculator":   "shell:AppsFolder\\Microsoft.WindowsCalculator_8wekyb3d8bbwe!App",
        # Windows URI schemes
        "clock":        "ms-clock:",
        "alarm":        "ms-clock:",
        "alarms":       "ms-clock:",
        "settings":     "ms-settings:",
        "camera":       "microsoft.windows.camera:",
        "maps":         "bingmaps:",
        "snip":         "ms-screenclip:",
        "snipping tool":"ms-screenclip:",
        # Built-in executables
        "calc":         "calc.exe",
        "paint":        "mspaint.exe",
        "notepad":      "notepad.exe",
        "task manager": "taskmgr.exe",
        "control panel":"control.exe",
        "file explorer":"explorer.exe",
        "explorer":     "explorer.exe",
    }

    @staticmethod
    def open_app(
        target: str,
        force_browser: bool = False,
        browser_name: str = None,
        skip_files: bool = False,
        want_app: bool = False,
        announce: bool = True,
    ):
        """
        Unified open handler.

        Routing rules (in order):
          1. Follow-up / vague reference ("open it", "open that")
             → resolve from dialogue_state / memory, re-open last entity
          2. Direct URL or known web-app name
             → always open in browser (skip local entirely)
          3. force_browser=True (user said "in browser / on chrome")
             → skip local, go straight to browser
          4. want_app=True  OR  explicit ".exe" / app keyword
             → LocalAppCache → WINDOWS_APPS → legacy exe scan → browser fallback
          5. Target has a file extension (e.g. "jarvis.docx", "notes.txt")
             → FileOpener only — never fall through to browser
          6. Generic "open <name>" (no extension, no app/browser keyword)
             → FileOpener first, then LocalAppCache/WINDOWS_APPS, then browser
        """
        target = target.strip()
        target_lower = target.lower()
        from jarvis import jarvis_say

        # Callers that surface the returned (ok, msg) tuple themselves pass
        # announce=False so the user hears one result, not a "Opening..."
        # line followed by an "Opened..." line.
        if not announce:
            def jarvis_say(*_args, **_kwargs):
                return None

        # ── helpers ───────────────────────────────────────────────────────────
        def _launch_exe(path: str) -> bool:
            try:
                from core.sandbox import SecureExecutionSandbox
                # Bare names like "calc.exe" are PATH lookups, not files in the
                # workspace. Resolve them first so sandbox validation checks the
                # real executable instead of a non-existent workspace path.
                resolved = path
                if not os.path.isabs(path) and not any(sep in path for sep in ("\\", "/")):
                    found = shutil.which(path)
                    if found:
                        resolved = found
                if not SecureExecutionSandbox.is_safe_path(resolved, SecureExecutionSandbox.OPEN_APP_POLICY):
                    logging.error(f"open_app: blocked unsafe executable launch {resolved!r}")
                    jarvis_say("Access denied, Boss. The target executable is outside whitelisted boundaries.", Colors.RED)
                    return False
                os.startfile(resolved)
                return True
            except Exception as e:
                logging.warning(f"open_app: launch failed for {path!r}: {e}")
                return False

        def _open_file(path: str) -> bool:
            try:
                from core.sandbox import SecureExecutionSandbox
                if not SecureExecutionSandbox.is_safe_path(path):
                    logging.error(f"open_app: blocked unsafe file path {path!r}")
                    jarvis_say("Access denied, Boss. The target file is outside whitelisted boundaries.", Colors.RED)
                    return False
                os.startfile(path)
                return True
            except Exception as e:
                logging.error(f"open_app: os.startfile failed for {path!r}: {e}")
                jarvis_say(f"Could not open file: {e}", Colors.RED)
                return False

        def _display(path: str) -> str:
            try:
                return path.replace(os.path.expandvars(r"%USERPROFILE%"), "~")
            except Exception:
                return path

        # ── STEP 1: Follow-up / vague reference ──────────────────────────────
        # "open it", "open that", "open the last one", etc.
        FOLLOWUP_TRIGGERS = {
            "it", "that", "it again", "that again", "the last one",
            "the previous one", "same", "same thing", "same file",
        }
        if target_lower in FOLLOWUP_TRIGGERS or not target_lower:
            # Try dialogue_state first (most recent entity)
            last_file = None
            last_app_name = None
            try:
                from core.dialogue_state import dialogue_state as _ds
                last_file = _ds.resolved_entities.get("last_file")
                last_app_name = _ds.resolved_entities.get("last_app")
            except Exception:
                pass

            # Fall back to JarvisMemory
            if not last_file and not last_app_name:
                try:
                    # memory is a module-level global in jarvis.py
                    import jarvis as _j
                    last_app_name = getattr(_j.memory, "last_app", None)
                except Exception:
                    pass

            if last_file and os.path.exists(last_file):
                name = os.path.basename(last_file)
                jarvis_say(f"Reopening {name}, Boss.", Colors.CYAN)
                _ok = _open_file(last_file)
                return _ok, f"Reopened {name}, Boss." if _ok else f"Could not open {name}, Boss."
            if last_app_name:
                jarvis_say(f"Reopening {last_app_name.capitalize()}, Boss.", Colors.CYAN)
                return SystemActions.open_app(last_app_name, force_browser=force_browser,
                                              browser_name=browser_name, want_app=True)
            jarvis_say("I don't have anything to reopen, Boss.", Colors.YELLOW)
            return False, "I don't have anything to reopen, Boss."

        # ── STEP 1.5: Canonicalize the target ─────────────────────────────────
        # Speech recognition returns "cloud" for "claude" and "cloud code"
        # for "claude code"; without this they search for a nonexistent app.
        _canonical = SystemActions.resolve_target(target_lower)
        if _canonical != target_lower:
            logging.debug(f"open_app: {target_lower!r} canonicalized → {_canonical!r}")
            target = _canonical
            target_lower = _canonical

        # ── STEP 2: Direct URL ────────────────────────────────────────────────
        if SystemActions.is_url(target_lower):
            url = SystemActions.normalize_url(target)
            logging.debug(f"open_app: direct URL → {url}")
            jarvis_say(f"Opening {target_lower}, Boss.", Colors.CYAN)
            _ok = bool(SystemActions.open_url(url, browser_name))
            return _ok, f"Opened {target_lower}, Boss." if _ok else f"Could not open {target_lower}, Boss."

        # ── STEP 3: Known web-app name ────────────────────────────────────────
        # Only route to browser if user did NOT explicitly ask for a local app.
        if target_lower in SystemActions.WEB_APPS and not want_app:
            url = SystemActions.WEB_APPS[target_lower]
            logging.debug(f"open_app: web-app map → {url}")
            jarvis_say(f"Opening {target_lower.capitalize()}, Boss.", Colors.CYAN)
            _ok = bool(SystemActions.open_url(url, browser_name))
            return _ok, f"Opened {target_lower.capitalize()}, Boss." if _ok else f"Could not open {target_lower.capitalize()}, Boss."

        # ── STEP 4: force_browser — skip local entirely ───────────────────────
        if force_browser:
            # Try web-app map first
            if target_lower in SystemActions.WEB_APPS:
                url = SystemActions.WEB_APPS[target_lower]
            elif SystemActions.is_url(target_lower):
                url = SystemActions.normalize_url(target)
            else:
                url = f"https://www.google.com/search?q={target_lower.replace(' ', '+')}"
            logging.debug(f"open_app: force_browser → {url}")
            jarvis_say(f"Opening {target_lower.capitalize()} in browser, Boss.", Colors.CYAN)
            _ok = bool(SystemActions.open_url(url, browser_name))
            return _ok, f"Opened {target_lower.capitalize()} in browser, Boss." if _ok else f"Could not open {target_lower.capitalize()} in browser, Boss."

        # ── Detect whether target has a file extension ────────────────────────
        FILE_EXTS = (
            ".py", ".js", ".ts", ".txt", ".pdf", ".docx", ".doc",
            ".xlsx", ".xls", ".pptx", ".ppt", ".csv", ".json", ".md",
            ".html", ".css", ".xml", ".yaml", ".yml", ".ini", ".cfg",
            ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg",
            ".mp4", ".mp3", ".wav", ".avi", ".mkv",
            ".zip", ".rar", ".7z", ".tar", ".gz",
        )
        has_file_ext = any(target_lower.endswith(ext) for ext in FILE_EXTS)

        # ── STEP 5: want_app=True — app-first path ────────────────────────────
        if want_app or skip_files:
            # 5a. LocalAppCache
            local_path = LocalAppCache.find(target_lower)
            if local_path:
                logging.debug(f"open_app: LocalAppCache (app-first) → {local_path}")
                jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
                _ok = _launch_exe(local_path)
                return _ok, f"Opened {target.capitalize()}, Boss." if _ok else f"Could not open {target.capitalize()}, Boss."

            # 5b. WINDOWS_APPS
            if target_lower in SystemActions.WINDOWS_APPS:
                win_cmd = SystemActions.WINDOWS_APPS[target_lower]
                logging.debug(f"open_app: WINDOWS_APPS → {win_cmd}")
                jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
                _ok = _launch_exe(win_cmd)
                return _ok, f"Opened {target.capitalize()}, Boss." if _ok else f"Could not open {target.capitalize()}, Boss."

            # 5c. Legacy exe scan
            _aliases = {
                "vs code": "Code.exe", "vscode": "Code.exe",
                "spotify": "Spotify.exe", "brave": "brave.exe",
                "chrome": "chrome.exe", "edge": "msedge.exe",
            }
            exec_name = _aliases.get(
                target_lower,
                target_lower if target_lower.endswith(".exe") else f"{target_lower}.exe",
            )
            legacy_path = SystemActions._find_local_path(exec_name)
            if legacy_path:
                logging.debug(f"open_app: legacy exe → {legacy_path}")
                jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
                _ok = _launch_exe(legacy_path)
                return _ok, f"Opened {target.capitalize()}, Boss." if _ok else f"Could not open {target.capitalize()}, Boss."

            # 5d. Web-app map fallback (e.g. "open instagram app")
            if target_lower in SystemActions.WEB_APPS:
                url = SystemActions.WEB_APPS[target_lower]
                jarvis_say(f"No local install found. Opening {target.capitalize()} in browser, Boss.", Colors.CYAN)
                _ok = bool(SystemActions.open_url(url, browser_name))
                return _ok, f"Opened {target.capitalize()} in browser, Boss." if _ok else f"Could not open {target.capitalize()} in browser, Boss."

            jarvis_say(f"Couldn't find '{target}' installed, Boss.", Colors.YELLOW)
            return False, f"Couldn't find '{target}' installed, Boss."

        # ── STEP 6: Target has a file extension — file-only path ─────────────
        if has_file_ext:
            file_result = FileOpener.find(target_lower)
            if file_result:
                file_path, match_count = file_result
                if os.path.exists(file_path):
                    disp = _display(file_path)
                    if match_count > 1:
                        jarvis_say(
                            f"Found {match_count} matches. Opening the most recent: "
                            f"{os.path.basename(file_path)}, Boss.",
                            Colors.CYAN,
                        )
                    else:
                        jarvis_say(
                            f"Opening {os.path.basename(file_path)} "
                            f"from {os.path.dirname(disp)}, Boss.",
                            Colors.GREEN,
                        )
                    # Record in dialogue_state for follow-up
                    try:
                        from core.dialogue_state import dialogue_state as _ds
                        _ds.resolved_entities["last_file"] = file_path
                    except Exception:
                        pass
                    _ok = _open_file(file_path)
                    return _ok, f"Opened {os.path.basename(file_path)}, Boss." if _ok else f"Could not open {os.path.basename(file_path)}, Boss."
            # File with extension not found — do NOT fall through to browser
            jarvis_say(
                f"I couldn't find '{target}' on your PC, Boss. "
                f"Make sure the file exists and JARVIS has finished indexing.",
                Colors.YELLOW,
            )
            return False, f"I couldn't find '{target}' on your PC, Boss."

        # ── STEP 7: Generic "open <name>" — file-first, then app, no browser ──
        # 7a. FileOpener (most recent match wins)
        file_result = FileOpener.find(target_lower)
        if file_result:
            file_path, match_count = file_result
            if os.path.exists(file_path):
                disp = _display(file_path)
                if os.path.isdir(file_path):
                    jarvis_say(f"Opening folder '{os.path.basename(file_path)}', Boss.", Colors.GREEN)
                elif match_count > 1:
                    jarvis_say(
                        f"Found {match_count} matches. Opening the most recent: "
                        f"{os.path.basename(file_path)}, Boss.",
                        Colors.CYAN,
                    )
                else:
                    jarvis_say(
                        f"Opening {os.path.basename(file_path)} "
                        f"from {os.path.dirname(disp)}, Boss.",
                        Colors.GREEN,
                    )
                try:
                    from core.dialogue_state import dialogue_state as _ds
                    _ds.resolved_entities["last_file"] = file_path
                except Exception:
                    pass
                _ok = _open_file(file_path)
                return _ok, f"Opened {os.path.basename(file_path)}, Boss." if _ok else f"Could not open {os.path.basename(file_path)}, Boss."

        # 7b. LocalAppCache
        local_path = LocalAppCache.find(target_lower)
        if local_path:
            logging.debug(f"open_app: LocalAppCache (generic) → {local_path}")
            jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
            _ok = _launch_exe(local_path)
            return _ok, f"Opened {target.capitalize()}, Boss." if _ok else f"Could not open {target.capitalize()}, Boss."

        # 7c. WINDOWS_APPS
        if target_lower in SystemActions.WINDOWS_APPS:
            win_cmd = SystemActions.WINDOWS_APPS[target_lower]
            logging.debug(f"open_app: WINDOWS_APPS (generic) → {win_cmd}")
            jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
            _ok = _launch_exe(win_cmd)
            return _ok, f"Opened {target.capitalize()}, Boss." if _ok else f"Could not open {target.capitalize()}, Boss."

        # 7d. Legacy exe scan
        _aliases = {
            "vs code": "Code.exe", "vscode": "Code.exe",
            "spotify": "Spotify.exe", "brave": "brave.exe",
            "chrome": "chrome.exe", "edge": "msedge.exe",
        }
        exec_name = _aliases.get(
            target_lower,
            target_lower if target_lower.endswith(".exe") else f"{target_lower}.exe",
        )
        legacy_path = SystemActions._find_local_path(exec_name)
        if legacy_path:
            logging.debug(f"open_app: legacy exe (generic) → {legacy_path}")
            jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
            _ok = _launch_exe(legacy_path)
            return _ok, f"Opened {target.capitalize()}, Boss." if _ok else f"Could not open {target.capitalize()}, Boss."

        # 7e. Nothing found locally — do NOT auto-search browser for generic names
        jarvis_say(
            f"I couldn't find '{target}' on your PC, Boss. "
            f"Say 'open {target} in browser' if you want to search online.",
            Colors.YELLOW,
        )
        return False, f"I couldn't find '{target}' on your PC, Boss."

    # # NEW: Safe application termination
    PROTECTED_PROCESSES = {"explorer.exe", "system", "winlogon.exe", "csrss.exe", "smss.exe", "wininit.exe", "lsass.exe", "services.exe"}

    @staticmethod
    @staticmethod
    def close_app(target: str = None) -> Tuple[bool, str]:
        """# PRODUCTION: Intent-aware close system mirroring open_app intelligence.
        
        Intent Detection:
          - "close chrome" / "close browser" → Full app termination
          - "close this tab" / "close youtube tab" → Tab-level only
          - "close youtube" → Smart (app if exists, else tab)
          - "close whatsapp web" → Force browser tab
        
        Priority Chain (after intent detection):
          1. Close focused window (if target is None/"this")
          2. Special handling (File Explorer - windows only)
          3. App-level: Terminate process
          4. Window-level: Close UWP apps
          5. Tab-level: Close browser tab
        
        Args:
            target: App/tab name or None/'this' for focused window
        Returns:
            (success: bool, message: str)
        """
        # ======================================================================
        # STEP 0: INTENT DETECTION
        # ======================================================================
        from jarvis import SUPPORTED_BROWSERS

        # -- Handle "close this / current" -------------------------------------
        if not target or target.strip().lower() in ("this", "this app", "current", "current app", "it"):
            try:
                hwnd = win32gui.GetForegroundWindow()
                if not hwnd:
                    return False, "No foreground window found."
                
                win_title = win32gui.GetWindowText(hwnd) or "Unknown"
                pyautogui.hotkey("alt", "f4")
                time.sleep(0.2)
                
                logging.debug(f"Closed focused window: {win_title}")
                return True, win_title
            except Exception as e:
                logging.error(f"close_app (focused) error: {e}")
                return False, str(e)

        target_lower = target.lower().strip()
        
        # -- Intent Keywords ---------------------------------------------------
        # TAB-LEVEL: User explicitly wants tab closed
        is_tab_intent = any(kw in target_lower for kw in ["tab", "this tab", "current tab"])
        
        # BROWSER-LEVEL: User explicitly wants browser/app closed
        is_app_intent = any(kw in target_lower for kw in ["browser", "app", "application"])
        
        # WEB-LEVEL: User wants web version (force tab)
        is_web_intent = "web" in target_lower
        
        # Clean target (remove intent keywords)
        target_clean = target_lower
        for kw in ["tab", "this tab", "current tab", "browser", "app", "application", "web"]:
            target_clean = target_clean.replace(kw, "")
        target_clean = target_clean.strip()
        
        # -- Alias Map ---------------------------------------------------------
        ALIASES = {
            # Browsers
            "chrome": "chrome",
            "brave": "brave",
            "edge": "msedge",
            "firefox": "firefox",
            # Microsoft Office
            "word": "winword",
            "excel": "excel",
            "powerpoint": "powerpnt",
            "outlook": "outlook",
            # Communication
            "whatsapp": "whatsapp",
            "telegram": "telegram",
            "discord": "discord",
            "slack": "slack",
            "zoom": "zoom",
            "teams": "teams",
            # Media
            "spotify": "spotify",
            "vlc": "vlc",
            # Dev tools
            "vscode": "code",
            "vs code": "code",
            # System
            "file explorer": "explorer",
            "explorer": "explorer",
            "this pc": "explorer",
            "folder": "explorer",
            "notepad": "notepad",
            "calculator": "calculator",
            "calc": "calculator",
            "paint": "mspaint",
        }
        
        search_name = ALIASES.get(target_clean, target_clean)
        
        # -- Browser Detection -------------------------------------------------
        BROWSERS = SUPPORTED_BROWSERS
        is_browser = search_name in BROWSERS
        
        # ======================================================================
        # INTENT ROUTING
        # ======================================================================
        
        # CASE 1: TAB-LEVEL INTENT (explicit "tab" keyword)
        if is_tab_intent:
            return SystemActions._close_tab_only(target_clean)
        
        # CASE 2: APP-LEVEL INTENT (explicit "browser"/"app" keyword)
        if is_app_intent:
            return SystemActions._close_app_only(search_name, target_clean)

        # CASE 2b: A bare browser name ("close brave") means the current TAB.
        # The user is looking at a page, not asking to kill the whole browser;
        # "close brave browser" (app keyword) still closes the app.
        if is_browser:
            ok, msg = SystemActions._close_tab_only(target_clean)
            if ok:
                return ok, msg
            # No matching tab by title: close whatever tab is focused.
            try:
                hwnd = win32gui.GetForegroundWindow()
                if hwnd:
                    pyautogui.hotkey('ctrl', 'w')
                    time.sleep(0.2)
                    return True, f"{target_clean} (focused tab)"
            except Exception as e:
                logging.debug(f"close_app focused-tab fallback failed: {e}")
            return False, f"No {target_clean} tab found"
        
        # CASE 3: WEB-LEVEL INTENT (explicit "web" keyword)
        if is_web_intent:
            return SystemActions._close_tab_only(target_clean)
        
        # CASE 4: SMART DEFAULT (try app first, fallback to tab)
        return SystemActions._close_smart(search_name, target_clean)

    @staticmethod
    def _close_app_only(search_name: str, target_clean: str) -> Tuple[bool, str]:
        """Close entire application (all processes/windows). No tab fallback."""
        
        # -- Special: File Explorer (close windows, not process) ---------------
        if search_name == "explorer":
            closed = 0

            def callback_explorer(hwnd, _):
                nonlocal closed
                if not win32gui.IsWindowVisible(hwnd):
                    return
                # Match by owning process: Windows 11 Explorer windows are
                # titled "Downloads" / "Documents", so title text ("file
                # explorer", "this pc", a backslash) missed most of them.
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if psutil.Process(pid).name().lower() != "explorer.exe":
                        return
                except Exception:
                    return
                # The desktop itself is an Explorer window; never close it.
                if win32gui.GetClassName(hwnd) in ("Progman", "WorkerW"):
                    return
                try:
                    win32gui.ShowWindow(hwnd, 9)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.3)
                    pyautogui.hotkey("alt", "f4")
                    closed += 1
                    time.sleep(0.2)
                except Exception:
                    pass

            win32gui.EnumWindows(callback_explorer, None)

            if closed:
                return True, f"Closed {closed} File Explorer window(s)"
            return False, "No File Explorer windows found"
        
        # -- Protected Process Check -------------------------------------------
        if f"{search_name}.exe".lower() in SystemActions.PROTECTED_PROCESSES:
            return False, f"Refusing to close protected process: {search_name}"
        
        # -- Terminate Process -------------------------------------------------
        matched = []
        for proc in psutil.process_iter(['name', 'pid']):
            try:
                proc_name = proc.info['name'].lower()
                if search_name in proc_name:
                    matched.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if matched:
            success_count = 0
            for proc in matched:
                try:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except psutil.TimeoutExpired:
                        proc.kill()
                    success_count += 1
                    logging.debug(f"Terminated process: {search_name} (PID {proc.pid})")
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            if success_count > 0:
                return True, f"{target_clean} (app)"
        
        # -- Window-Level Fallback (UWP apps ONLY - not browsers) ------------
        closed_window = False
        
        def callback_window(hwnd, _):
            nonlocal closed_window
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).lower()
            if target_clean in title:
                try:
                    # Check if it's a browser window - if so, skip it
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    proc_name = psutil.Process(pid).name().lower()
                    
                    # Skip browser windows (they should be handled by tab-level close)
                    if any(b in proc_name for b in ["chrome", "brave", "msedge", "firefox", "opera"]):
                        return
                    
                    # Close non-browser windows (UWP apps like WhatsApp, Calculator, etc.)
                    win32gui.ShowWindow(hwnd, 9)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.3)
                    pyautogui.hotkey("alt", "f4")
                    closed_window = True
                except:
                    pass
        
        win32gui.EnumWindows(callback_window, None)
        
        if closed_window:
            return True, f"{target_clean} (window)"
        
        return False, f"No running app or window found for '{target_clean}'"

    @staticmethod
    def _close_tab_only(target_clean: str) -> Tuple[bool, str]:
        """Close browser tab only. No app termination."""
        
        closed_tab = False
        
        def callback_tab(hwnd, _):
            nonlocal closed_tab
            if not win32gui.IsWindowVisible(hwnd):
                return
            
            title = win32gui.GetWindowText(hwnd)
            if not title:  # Skip windows with no title
                return
                
            title_lower = title.lower()
            
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc_name = psutil.Process(pid).name().lower()
                
                # Only check browser windows
                if any(b in proc_name for b in ["chrome", "brave", "msedge", "firefox", "opera"]):
                    # Check if target is in title (case-insensitive)
                    if target_clean in title_lower:
                        win32gui.ShowWindow(hwnd, 9)
                        win32gui.SetForegroundWindow(hwnd)
                        time.sleep(0.5)
                        
                        # Close the tab
                        pyautogui.hotkey('ctrl', 'w')
                        time.sleep(0.1)
                        
                        closed_tab = True
                        logging.debug(f"Closed browser tab: {target_clean} in {title}")
            except Exception as e:
                logging.debug(f"Error checking window: {e}")
        
        win32gui.EnumWindows(callback_tab, None)
        
        if closed_tab:
            return True, f"{target_clean} (tab)"
        
        return False, f"No browser tab found for '{target_clean}'"

    @staticmethod
    def _close_smart(search_name: str, target_clean: str) -> Tuple[bool, str]:
        """Smart close: Try app first, fallback to tab if app not found."""
        
        # Try app-level close first
        success, message = SystemActions._close_app_only(search_name, target_clean)
        
        if success:
            return success, message
        
        # Fallback to tab-level close
        return SystemActions._close_tab_only(target_clean)

    @staticmethod
    def close_web_tab(target: str) -> bool:
        """# NEW: Close a browser tab by finding window with target in title.
        
        Args:
            target: Website name or URL fragment (e.g., 'chatgpt', 'youtube', 'github.com')
        Returns:
            True if tab was found and closed, False otherwise
        """
        # Clean target: remove common URL prefixes
        target_clean = target.lower().strip()
        for prefix in ["https://", "http://", "www."]:
            target_clean = target_clean.replace(prefix, "")
        
        # Remove trailing slashes
        target_clean = target_clean.rstrip("/")
        
        found = False
        
        def callback(hwnd, _):
            nonlocal found
            
            # Skip invisible windows
            if not win32gui.IsWindowVisible(hwnd):
                return
            
            # Get window title
            title = win32gui.GetWindowText(hwnd).lower()
            
            # Check if target is in title (fuzzy match)
            if target_clean in title:
                try:
                    # Check if it's a browser window
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    proc_name = psutil.Process(pid).name().lower()
                    
                    # Only close tabs in browser windows
                    if any(browser in proc_name for browser in ["chrome", "brave", "msedge", "firefox", "opera"]):
                        # Focus the window
                        win32gui.ShowWindow(hwnd, 9)  # SW_RESTORE
                        win32gui.SetForegroundWindow(hwnd)
                        
                        # Small delay for window to stabilize
                        time.sleep(0.3)
                        
                        # Close the tab
                        pyautogui.hotkey('ctrl', 'w')
                        
                        found = True
                        logging.debug(f"Closed browser tab: {target_clean} (window: {title[:50]})")
                except Exception as e:
                    logging.debug(f"Error closing tab for {target_clean}: {e}")
        
        # Enumerate all windows
        win32gui.EnumWindows(callback, None)
        
        return found
