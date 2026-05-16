import win32gui
import win32process
import pygetwindow as gw
import psutil
import pyautogui
import pyperclip
import time
import logging
import os
import re
import urllib.parse
import webbrowser
import threading
import difflib
import shutil
import subprocess
import requests
import json
import msvcrt
import random
import sys
import warnings

# Force UTF-8 output so Unicode text (Chinese, Japanese, Hindi, etc.)
# prints correctly in Windows CMD / PowerShell.
# reconfigure() is Python 3.7+ — safe on all supported versions.
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except AttributeError:
    # Fallback for environments where reconfigure is unavailable
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
from collections import Counter
from modules import context_engine
from modules import persistent_memory
from modules import proactive_intelligence
from modules.action_context import action_ctx, ActionType, PendingAction
from core import self_healing
from datetime import datetime
from typing import Optional, Tuple, Dict, List
from dotenv import load_dotenv

from jarvis_hud import JarvisHUD
shared_hud = JarvisHUD()

# Suppress all Python warnings
warnings.filterwarnings("ignore")

# Load environment variables
load_dotenv()

# Set Windows CMD codepage to UTF-8 (65001) so Unicode characters render
# correctly. Runs silently — no visible output, no error if it fails.
try:
    subprocess.run(
        ["chcp", "65001"],
        shell=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
except Exception:
    pass

# ==============================================================================
# MODULE-LEVEL CONSTANTS
# ==============================================================================

# Supported browsers and platforms (single source of truth)
SUPPORTED_BROWSERS  = ["chrome", "brave", "edge", "msedge", "firefox"]
SUPPORTED_PLATFORMS = ["youtube", "spotify"]

WEB_APPS = {
    "snapchat": "snapchat.com",
    "whatsapp": "web.whatsapp.com",
    "instagram": "instagram.com"
}

# Browser process names that support tab cycling
_BROWSER_PROCS = ["chrome.exe", "brave.exe", "msedge.exe", "firefox.exe"]

def _get_browser_window():
    """Return the first visible Chrome/Brave/Edge/Firefox window, or None."""
    for proc_name in _BROWSER_PROCS:
        title_fragment = {
            "chrome.exe": "Chrome",
            "brave.exe":  "Brave",
            "msedge.exe": "Edge",
            "firefox.exe":"Firefox",
        }[proc_name]
        wins = gw.getWindowsWithTitle(title_fragment)
        if wins:
            return wins[0]
    return None

def close_web_app(app_name: str) -> bool:
    """Close a browser tab for Instagram, Snapchat, WhatsApp, or any web app.

    Strategy:
      1. Focus the browser window.
      2. Cycle through up to 20 tabs using Ctrl+Tab.
      3. After each move, read the active window title.
      4. If app_name appears in the title → press Ctrl+W to close that tab.
      5. Return True on success, False if tab not found.
    """
    target = app_name.lower().strip()

    # Focus browser
    win = _get_browser_window()
    if not win:
        return False

    try:
        win.activate()
    except Exception:
        pass
    time.sleep(0.6)

    MAX_TABS = 20
    for _ in range(MAX_TABS):
        active = gw.getActiveWindow()
        if active:
            title = active.title.lower()
            logging.debug(f"[TAB SCAN] {title}")
            if target in title:
                pyautogui.hotkey("ctrl", "w")
                time.sleep(0.3)
                return True

        # Move to next tab
        pyautogui.hotkey("ctrl", "tab")
        time.sleep(0.25)

    return False

# Volume control: each key press changes volume by ~2%
_VOLUME_PRESS_PCT = 2

# ==============================================================================
# MODULE-LEVEL HELPERS
# ==============================================================================

def _extract_percent(text: str, default: int = 10) -> int:
    """Extract a numeric percentage from text. Returns default if not found."""
    m = re.search(r'(\d+)\s*%?', text)
    return int(m.group(1)) if m else default

def _press_volume_key(key: str, count: int, delay: float = 0.02) -> None:
    """Press a volume key `count` times with `delay` seconds between presses."""
    for _ in range(count):
        pyautogui.press(key)
        time.sleep(delay)

def _encode_query(text: str) -> str:
    """URL-encode a search query string."""
    return urllib.parse.quote_plus(text)

# ANSI Colors for Terminal — JARVIS theme
from utilities.colors import Colors

# Setup logging
logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s | JARVIS: %(message)s',
    datefmt='%H:%M:%S'
)

# Silence noisy third-party loggers that pollute the terminal
for _noisy_logger in (
    "comtypes", "comtypes.client", "comtypes.server",
    "urllib3", "urllib3.connectionpool",
    "requests", "requests.packages.urllib3",
    "httpx", "httpcore",
    "charset_normalizer"
):
    logging.getLogger(_noisy_logger).setLevel(logging.CRITICAL)

# Disable urllib3 warnings (InsecureRequestWarning, etc.)
try:
    import urllib3
    urllib3.disable_warnings()
except:
    pass

# # NEW: Voice Output System
# Single-worker speech queue — guarantees strict sequential playback.
# Every speak() call enqueues text. One dedicated daemon thread drains
# the queue, speaking each item fully before taking the next.
# mute_voice() kills the active process AND drains the queue instantly.

_tts_state = {"enabled": True}
_speech_queue = None          # queue.Queue — initialised below after import
_active_speech_process = None # tracked for instant kill on mute

# Startup resume suggestion — set by StartupOrchestrator._deliver_resume_context()
# so JarvisEngine can seed conversation history with it.
_startup_resume_suggestion: str = ""

import queue as _queue_module
_speech_queue = _queue_module.Queue()


def _speech_worker():
    """Single daemon thread that drains _speech_queue one item at a time."""
    global _active_speech_process
    while True:
        text = _speech_queue.get()          # blocks until something arrives
        try:
            if not _tts_state["enabled"] or text is None:
                continue

            safe = text.replace('"', "'").replace('\n', ' ').replace('\r', '')
            ps_cmd = (
                'Add-Type -AssemblyName System.Speech; '
                '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
                '$s.Rate = 4; '
                f'$s.Speak("{safe}");'
            )

            _active_speech_process = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            _active_speech_process.wait()   # wait for this sentence to finish
            _active_speech_process = None
            time.sleep(0.3)                 # brief gap between sentences
        except Exception as e:
            logging.debug(f"_speech_worker error: {e}")
            _active_speech_process = None
        finally:
            _speech_queue.task_done()


# Start the single worker thread once at module load
threading.Thread(target=_speech_worker, daemon=True, name="SpeechWorker").start()


def speak(text: str):
    """Enqueue text for sequential speech via Windows SAPI (PowerShell).

    Returns immediately — speech plays in the background worker thread.
    Sentences are spoken one at a time, in the order they were enqueued.
    """
    if not _tts_state["enabled"]:
        return

    clean = re.sub(r'\x1b\[[0-9;]*m', '', text).strip()
    if not clean:
        return

    if len(clean) > 1500:
        clean = clean[:1500] + "..."

    _speech_queue.put(clean)


def mute_voice():
    """Instantly mute all speech and clear the pending queue."""
    global _active_speech_process

    _tts_state["enabled"] = False

    # Kill whatever is currently speaking
    if _active_speech_process:
        try:
            _active_speech_process.terminate()
            _active_speech_process.wait(timeout=1)
        except Exception:
            try:
                _active_speech_process.kill()
            except Exception:
                pass
        _active_speech_process = None

    # Drain the queue so queued sentences don't play after unmute
    while not _speech_queue.empty():
        try:
            _speech_queue.get_nowait()
            _speech_queue.task_done()
        except Exception:
            break


def unmute_voice():
    """Restore speech output."""
    _tts_state["enabled"] = True


def jarvis_say(text: str, color: str = ""):
    """Single entry-point for all JARVIS user-facing responses.
    Prints the coloured line to the terminal AND speaks the plain text.
    Unicode text (Chinese, Japanese, Hindi, etc.) is preserved as-is;
    any character the terminal truly cannot render is replaced with '?'
    rather than raising an exception.
    """
    # Normalise to str — guard against accidental non-str input
    safe_text = str(text)
    print(f"JARVIS: {color}{safe_text}{Colors.END if color else ''}")
    speak(safe_text)


def _wait_for_tts_drain(timeout: float = 90.0) -> None:
    """Block the calling thread until the speech queue is empty and TTS is idle."""
    deadline = time.time() + timeout
    # Wait for queue to empty
    while not _speech_queue.empty() and time.time() < deadline:
        time.sleep(0.05)
    # Wait for active process to finish
    while _active_speech_process is not None and time.time() < deadline:
        time.sleep(0.05)
    # Small buffer for OS audio to fully finish
    time.sleep(0.15)


def jarvis_say_sync(text: str, color: str = "") -> None:
    """Like jarvis_say() but BLOCKS until TTS finishes before returning.

    Use this during the boot sequence to ensure strict speech ordering —
    each line is fully spoken before the next one starts.
    """
    safe_text = str(text)
    print(f"JARVIS: {color}{safe_text}{Colors.END if color else ''}")
    speak(safe_text)
    _wait_for_tts_drain()


# # NEW: Loading Animation System
class LoadingAnimation:
    """Handles the 'Thinking...' display and ensures clean termination."""
    def __init__(self, message="Thinking"):
        self.message = message
        self.thinking_active = True # NEW: Flag to control animation
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._animate, daemon=True)

    def _animate(self):
        chars = [".  ", ".. ", "...", "   "]
        i = 0
        while not self.stop_event.is_set() and self.thinking_active:
            sys.stdout.write(f"\rJARVIS: {self.message}{chars[i % len(chars)]}")
            sys.stdout.flush()
            time.sleep(0.4)
            i += 1
        
        # UPDATED: Overwrite with spaces AND move to a fresh line to avoid any overlap
        sys.stdout.write("\r" + " " * 100 + "\r\n")
        sys.stdout.flush()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # UPDATED: Stop thinking BEFORE printing response
        self.thinking_active = False
        self.stop_event.set()
        # NEW: Mandatory join to ensure animation fully stops and line is cleared
        self.thread.join()

# # NEW: Memory System
class JarvisMemory:
    """# NEW: Persistent memory system for context-aware commands."""
    MEMORY_FILE = "logs/memory.json"

    def __init__(self):
        self.last_command = ""
        self.last_app = ""
        self.last_song = ""
        self.last_platform = "youtube"
        self.last_browser = "chrome"
        # Usage tracking for Rate Limiting
        self.daily_requests = 0
        self.daily_tokens = 0
        self.last_reset_date = datetime.now().strftime("%Y-%m-%d")
        # NEW: Behavior tracking
        self.day_start_time = ""
        self.day_end_time = ""
        self.last_active_date = ""
        self.base_start_time = "14:00"
        self.base_sleep_time = "00:00"
        self.music_preferences = {}
        self.browser_usage = {}
        self.app_usage = {}
        self.command_frequency = {}
        # YouTube subscription tracking
        self.youtube_seen_videos: list = []   # video IDs already shown
        self.youtube_channels: list = []      # channel IDs to monitor
        self.last_youtube_check: str = ""     # ISO timestamp of last RSS check
        self.last_briefing_date: str = ""     # date briefing last ran (YYYY-MM-DD)
        # Task reminder system
        self.tasks: list = []                 # persistent daily task list
        self.load_memory()

    def load_memory(self):
        """# NEW: Loads memory from JSON file or creates default."""
        try:
            if os.path.exists(self.MEMORY_FILE):
                with open(self.MEMORY_FILE, 'r') as f:
                    data = json.load(f)
                    self.last_command = data.get("last_command", "")
                    self.last_app = data.get("last_app", "")
                    self.last_song = data.get("last_song", "")
                    self.last_platform = data.get("last_platform", "youtube")
                    self.last_browser = data.get("last_browser", "chrome")
                    self.daily_requests = data.get("daily_requests", 0)
                    self.daily_tokens = data.get("daily_tokens", 0)
                    self.last_reset_date = data.get("last_reset_date", datetime.now().strftime("%Y-%m-%d"))
                    self.is_playing = True # NEW: Track intended playback state
                    # NEW: Behavior tracking
                    self.day_start_time = data.get("day_start_time", "")
                    self.day_end_time = data.get("day_end_time", "")
                    self.last_active_date = data.get("last_active_date", "")
                    self.base_start_time = data.get("base_start_time", "14:00")
                    self.base_sleep_time = data.get("base_sleep_time", "00:00")
                    self.music_preferences = data.get("music_preferences", {})
                    self.browser_usage = data.get("browser_usage", {})
                    self.app_usage = data.get("app_usage", {})
                    self.command_frequency = data.get("command_frequency", {})
                    # YouTube subscription tracking
                    self.youtube_seen_videos = data.get("youtube_seen_videos", [])
                    self.youtube_channels    = data.get("youtube_channels", [])
                    self.last_youtube_check  = data.get("last_youtube_check", "")
                    self.last_briefing_date  = data.get("last_briefing_date", "")
                    # Task reminder system
                    self.tasks               = data.get("tasks", [])
            else:
                self.save_memory() 
        except Exception as e:
            logging.error(f"Memory load failed (Resetting): {e}")
            self.save_memory()

    def save_memory(self):
        """# NEW: Saves current memory to JSON file."""
        try:
            data = {
                "last_command": self.last_command,
                "last_app": self.last_app,
                "last_song": self.last_song,
                "last_platform": self.last_platform,
                "last_browser": self.last_browser,
                "daily_requests": self.daily_requests,
                "daily_tokens": self.daily_tokens,
                "last_reset_date": self.last_reset_date,
                # NEW: Behavior tracking
                "day_start_time": self.day_start_time,
                "day_end_time": self.day_end_time,
                "last_active_date": self.last_active_date,
                "base_start_time": self.base_start_time,
                "base_sleep_time": self.base_sleep_time,
                "music_preferences": self.music_preferences,
                "browser_usage": self.browser_usage,
                "app_usage": self.app_usage,
                "command_frequency": self.command_frequency,
                # YouTube subscription tracking
                "youtube_seen_videos":  self.youtube_seen_videos,
                "youtube_channels":     self.youtube_channels,
                "last_youtube_check":   self.last_youtube_check,
                "last_briefing_date":   self.last_briefing_date,
                # Task reminder system
                "tasks":                self.tasks,
            }
            with open(self.MEMORY_FILE, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            logging.error(f"Memory save failed: {e}")

# # NEW: Logging System
class JarvisLogger:
    """# NEW: Handles usage tracking for adaptation."""
    LOG_FILE = "logs/logs.json"

    @staticmethod
    def log_action(data: dict):
        """# NEW: Appends a log entry to logs.json."""
        try:
            logs = []
            if os.path.exists(JarvisLogger.LOG_FILE):
                with open(JarvisLogger.LOG_FILE, 'r') as f:
                    try:
                        logs = json.load(f)
                        if not isinstance(logs, list): logs = []
                    except: logs = []
            
            data["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logs.append(data)
            
            # Keep logs manageable (last 100 entries)
            if len(logs) > 100: logs = logs[-100:]
            
            with open(JarvisLogger.LOG_FILE, 'w') as f:
                json.dump(logs, f, indent=4)
        except Exception as e:
            logging.debug(f"Logging failed: {e}")

# # NEW: Basic Learning System
class JarvisLearner:
    """# NEW: Simple rule-based learning to improve JARVIS defaults."""
    
    @staticmethod
    def update_preferences_from_logs(memory: JarvisMemory):
        """# NEW: Analyzes logs to detect usage patterns and update memory preferences."""
        try:
            if not os.path.exists(JarvisLogger.LOG_FILE): return
            
            with open(JarvisLogger.LOG_FILE, 'r') as f:
                logs = json.load(f)
            
            if len(logs) < 5: return # Need some history

            # Rule 1: Consecutive Browser Usage (5+ times)
            last_browsers = [log.get("browser") for log in logs[-5:] if log.get("browser")]
            if len(last_browsers) == 5 and len(set(last_browsers)) == 1:
                new_pref = last_browsers[0]
                if memory.last_browser != new_pref:
                    jarvis_say(f"Learning: Setting preferred browser to {new_pref.capitalize()}", Colors.YELLOW)
                    memory.last_browser = new_pref
                    memory.save_memory()

            # Rule 2: Most Used Platform (Frequency based)
            platforms = [log.get("platform") for log in logs if log.get("platform")]
            if platforms:
                most_common = Counter(platforms).most_common(1)[0][0]
                if memory.last_platform != most_common:
                    jarvis_say(f"Learning: Adapting preferred platform to {most_common.capitalize()}", Colors.YELLOW)
                    memory.last_platform = most_common
                    memory.save_memory()
                    
        except Exception as e:
            logging.debug(f"Learning failed: {e}")


# # NEW: Behavior & Habit Tracking Module
class BehaviorTracker:
    """# NEW: Tracks user behavior patterns and provides contextual responses."""
    
    # Logout phrases for end-of-day detection
    LOGOUT_PHRASES = [
        "logging out for the day",
        "log out for the day",
        "goodnight jarvis",
        "good night jarvis",
        "shutting down for the day",
        "goodbye for the day",
        "see you tomorrow"
    ]
    
    # A new "logical day" starts at this hour (24h). Before this hour,
    # midnight runs (e.g. 00:07) are still considered part of the previous day.
    DAY_START_HOUR = 8

    @staticmethod
    def get_today_date() -> str:
        """Get the logical date in YYYY-MM-DD format.
        
        Days are counted from DAY_START_HOUR (08:00) onward.
        Running JARVIS at 00:07 still belongs to the previous calendar day.
        """
        now = datetime.now()
        if now.hour < BehaviorTracker.DAY_START_HOUR:
            # Before 08:00 — still the previous logical day
            from datetime import timedelta
            logical_day = (now - timedelta(days=1)).date()
            return logical_day.strftime("%Y-%m-%d")
        return now.strftime("%Y-%m-%d")
    
    @staticmethod
    def format_time_now() -> str:
        """Get current time in HH:MM format."""
        return datetime.now().strftime("%H:%M")
    
    @staticmethod
    def time_to_minutes(time_str: str) -> int:
        """Convert 'HH:MM' string to total minutes from midnight."""
        try:
            h, m = map(int, time_str.split(":"))
            return h * 60 + m
        except:
            return 0
    
    @staticmethod
    def current_time_in_minutes() -> int:
        """Get current time as minutes from midnight."""
        now = datetime.now()
        return now.hour * 60 + now.minute
    
    @staticmethod
    def is_logout_command(user_input: str) -> bool:
        """Check if user input is a logout phrase."""
        return any(phrase in user_input.lower() for phrase in BehaviorTracker.LOGOUT_PHRASES)
    
    @staticmethod
    def handle_daily_start(memory: JarvisMemory):
        """Handle first launch of the day - analyze start time and show insights."""
        today = BehaviorTracker.get_today_date()
        
        # Check if already logged today
        if memory.last_active_date == today:
            return  # Not first launch - do nothing
        
        # Capture last logout time BEFORE resetting it
        last_logout_time = memory.day_end_time  # e.g. "23:45" or ""

        # First launch of the day
        memory.day_start_time = BehaviorTracker.format_time_now()
        memory.last_active_date = today
        memory.day_end_time = ""  # Reset previous day's end time
        memory.save_memory()
        
        # Analyze start time
        BehaviorTracker.start_time_analysis(memory)
        
        # Show daily insight (pass last logout so sleep duration can be shown)
        BehaviorTracker.daily_insight(memory, last_logout_time=last_logout_time)
    
    @staticmethod
    def start_time_analysis(memory: JarvisMemory):
        """Analyze if user started early, late, or on time."""
        base = BehaviorTracker.time_to_minutes(memory.base_start_time)
        now = BehaviorTracker.current_time_in_minutes()
        diff = now - base  # positive = late, negative = early
        
        lower_bound = base - 60  # 1 hour early
        upper_bound = base + 60  # 1 hour late
        
        if now < lower_bound:
            jarvis_say("Boss, you're too early. The system wasn't expecting you yet.", Colors.YELLOW)
        elif now > upper_bound:
            jarvis_say("Boss, you're too late. Quite a delayed entrance.", Colors.YELLOW)
        elif diff < 0:
            jarvis_say(f"You are {abs(diff)} minutes early today, Boss. Punctual, almost.", Colors.CYAN)
        elif diff > 0:
            jarvis_say(f"You are {diff} minutes late today, Boss. Noted.", Colors.CYAN)
        else:
            jarvis_say("Right on time, Boss. That's new.", Colors.GREEN)
    
    @staticmethod
    def handle_daily_end(memory: JarvisMemory):
        """Handle end-of-day logout - analyze sleep time."""
        today = BehaviorTracker.get_today_date()
        
        # Prevent overwriting if already logged out today
        if memory.day_end_time and memory.last_active_date == today:
            jarvis_say("Already logged your exit for today, Boss.", Colors.YELLOW)
            return
        
        memory.day_end_time = BehaviorTracker.format_time_now()
        memory.save_memory()
        
        # Analyze sleep time
        BehaviorTracker.sleep_time_analysis(memory)
    
    @staticmethod
    def sleep_time_analysis(memory: JarvisMemory):
        """Analyze if user is logging out early, late, or on time."""
        base = BehaviorTracker.time_to_minutes(memory.base_sleep_time)
        now = BehaviorTracker.current_time_in_minutes()
        
        # Handle midnight crossover (treat times before 6 AM as "past midnight")
        if now < 360:  # before 6:00 AM
            now_adjusted = now + 1440  # treat as next-day minutes
        else:
            now_adjusted = now
        
        base_adjusted = base if base >= 360 else base + 1440
        
        diff = now_adjusted - base_adjusted  # positive = late, negative = early
        
        if now_adjusted >= base_adjusted + 30:  # 30+ minutes late
            jarvis_say(f"Boss, it is very late. You are {diff} minutes past your sleep time. You should rest now.", Colors.RED)
        elif diff > 0:
            jarvis_say(f"You are {diff} minutes late for sleep, Boss. Don't make a habit of it.", Colors.YELLOW)
        elif diff < 0:
            jarvis_say(f"You are {abs(diff)} minutes early for sleep, Boss. Unusual.", Colors.CYAN)
        else:
            jarvis_say("Right on schedule for sleep, Boss.", Colors.GREEN)

    @staticmethod
    def _increment(store: dict, key: str, memory: JarvisMemory) -> None:
        """Increment a counter in a dict and persist memory."""
        store[key] = store.get(key, 0) + 1
        memory.save_memory()

    @staticmethod
    def track_song(memory: JarvisMemory, song_name: str):
        """Track song play count."""
        BehaviorTracker._increment(memory.music_preferences, song_name, memory)

    @staticmethod
    def track_browser(memory: JarvisMemory, browser_name: str):
        """Track browser usage count."""
        BehaviorTracker._increment(memory.browser_usage, browser_name, memory)

    @staticmethod
    def track_app(memory: JarvisMemory, app_name: str):
        """Track app usage count."""
        BehaviorTracker._increment(memory.app_usage, app_name, memory)

    @staticmethod
    def track_command(memory: JarvisMemory, command: str):
        """Track command frequency."""
        BehaviorTracker._increment(memory.command_frequency, command, memory)
    
    @staticmethod
    def get_favourite_song(memory: JarvisMemory) -> Optional[str]:
        """Get most played song."""
        if not memory.music_preferences:
            return None
        return max(memory.music_preferences, key=memory.music_preferences.get)
    
    @staticmethod
    def get_preferred_browser(memory: JarvisMemory) -> Optional[str]:
        """Get most used browser."""
        if not memory.browser_usage:
            return None
        return max(memory.browser_usage, key=memory.browser_usage.get)
    
    @staticmethod
    def music_response(memory: JarvisMemory, song_name: str) -> str:
        """Generate contextual response for music playback."""
        favourite = BehaviorTracker.get_favourite_song(memory)
        if favourite and song_name.lower() == favourite.lower():
            return f"Playing your favourite, '{song_name}'. Good choice, Boss."
        return f"Playing '{song_name}', Boss."
    
    @staticmethod
    def browser_response(memory: JarvisMemory, browser: str) -> str:
        """Generate contextual response for browser opening."""
        preferred = BehaviorTracker.get_preferred_browser(memory)
        if preferred and browser.lower() == preferred.lower():
            return f"Opening {browser.capitalize()} — your preferred browser, Boss."
        return f"Opening {browser.capitalize()}, Boss."
    
    @staticmethod
    def daily_insight(memory: JarvisMemory, last_logout_time: str = ""):
        """Show daily insight on first launch."""
        favourite_song = BehaviorTracker.get_favourite_song(memory)
        preferred_browser = BehaviorTracker.get_preferred_browser(memory)
        song_count = sum(memory.music_preferences.values())
        
        insights = []
        
        if preferred_browser:
            insights.append(f"you primarily use {preferred_browser.capitalize()}")
        if song_count > 0:
            insights.append(f"you've played {song_count} songs in total")
        if favourite_song:
            insights.append(f"'{favourite_song}' is your most played track")
        
        # Calculate sleep duration: last_logout_time → current login time
        sleep_str = ""
        try:
            if last_logout_time and memory.day_start_time:
                from datetime import datetime, timedelta
                fmt = "%H:%M"
                logout_t = datetime.strptime(last_logout_time, fmt)
                login_t  = datetime.strptime(memory.day_start_time, fmt)
                # If login is earlier on the clock than logout, it crossed midnight
                if login_t <= logout_t:
                    login_t += timedelta(days=1)
                delta = login_t - logout_t
                total_mins = int(delta.total_seconds() // 60)
                slept_hrs  = total_mins // 60
                slept_mins = total_mins % 60
                if slept_hrs > 0 and slept_mins > 0:
                    sleep_str = f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''} and {slept_mins} min{'s' if slept_mins != 1 else ''}"
                elif slept_hrs > 0:
                    sleep_str = f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''}"
                elif slept_mins > 0:
                    sleep_str = f"you slept {slept_mins} min{'s' if slept_mins != 1 else ''}"
        except Exception:
            pass

        if sleep_str:
            insights.insert(0, sleep_str)

        if insights:
            summary = ", ".join(insights)
            jarvis_say(f"For context, Sir — {summary}.", Colors.CYAN)
    
    @staticmethod
    def late_night_check(memory: JarvisMemory):
        """Check if user is still active past midnight and warn them."""
        now = BehaviorTracker.current_time_in_minutes()
        
        # After 00:30 (30 mins past midnight) and before 06:00
        if 30 <= now <= 360:
            end_already_logged = bool(memory.day_end_time)
            if not end_already_logged:
                jarvis_say("Boss, it's past midnight and you're still here. You should sleep.", Colors.RED)


# Context classes removed per user request

# ==============================================================================
# TASK REMINDER SYSTEM
# ==============================================================================

class TaskReminder:
    """Persistent daily task reminder system.

    Tasks are stored directly in memory.json under the "tasks" key.
    No separate database, no duplicate persistence layer.

    Each task:
        {
            "id": int,
            "text": str,
            "date": "YYYY-MM-DD",
            "completed": bool,
            "created_at": "YYYY-MM-DD HH:MM:SS"
        }

    Rollover: incomplete tasks from past dates are automatically included
    when fetching pending tasks — no duplication, no separate rollover job.
    """

    # ── Date parsing ──────────────────────────────────────────────────────────

    @staticmethod
    def parse_date(raw: str) -> Optional[str]:
        """Parse a date string into YYYY-MM-DD.

        Supports:
            "today"       → today's logical date
            "tomorrow"    → tomorrow's logical date
            "DD-MM-YYYY"  → normalized to YYYY-MM-DD

        Returns None on failure.
        """
        raw = raw.strip().lower()
        today = datetime.strptime(BehaviorTracker.get_today_date(), "%Y-%m-%d").date()

        if raw == "today":
            return today.strftime("%Y-%m-%d")
        if raw == "tomorrow":
            from datetime import timedelta
            return (today + timedelta(days=1)).strftime("%Y-%m-%d")

        # Try DD-MM-YYYY
        try:
            parts = raw.replace("/", "-").split("-")
            if len(parts) == 3 and len(parts[2]) == 4:
                # DD-MM-YYYY
                d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
                return datetime(y, m, d).strftime("%Y-%m-%d")
        except Exception:
            pass

        # Try YYYY-MM-DD (already normalized)
        try:
            datetime.strptime(raw, "%Y-%m-%d")
            return raw
        except Exception:
            pass

        return None

    @staticmethod
    def _next_id(memory: "JarvisMemory") -> int:
        """Generate next task ID (max existing + 1)."""
        if not memory.tasks:
            return 1
        return max(t.get("id", 0) for t in memory.tasks) + 1

    # ── CRUD ──────────────────────────────────────────────────────────────────

    @staticmethod
    def add_tasks(memory: "JarvisMemory", texts: list, date_str: str) -> int:
        """Add multiple tasks for a given date. Returns count added."""
        count = 0
        for text in texts:
            text = text.strip()
            if not text:
                continue
            task = {
                "id":         TaskReminder._next_id(memory),
                "text":       text,
                "date":       date_str,
                "completed":  False,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            memory.tasks.append(task)
            count += 1
        memory.save_memory()
        return count

    @staticmethod
    def get_pending_tasks(memory: "JarvisMemory") -> list:
        """Return all incomplete tasks for today or earlier, sorted oldest-first.

        Rollover is implicit: any task with date <= today that is not completed
        is included. No duplication, no separate rollover job.
        """
        today = BehaviorTracker.get_today_date()
        pending = [
            t for t in memory.tasks
            if not t.get("completed", False) and t.get("date", "9999-99-99") <= today
        ]
        # Sort: oldest date first, then by id within same date
        pending.sort(key=lambda t: (t.get("date", ""), t.get("id", 0)))
        return pending

    @staticmethod
    def complete_task_by_index(memory: "JarvisMemory", display_index: int) -> Optional[dict]:
        """Mark a pending task as completed by its 1-based display index.

        display_index maps to get_pending_tasks() order.
        Returns the task dict if found, None otherwise.
        """
        pending = TaskReminder.get_pending_tasks(memory)
        idx = display_index - 1  # convert to 0-based
        if idx < 0 or idx >= len(pending):
            return None
        task = pending[idx]
        # Find and update in the master list
        for t in memory.tasks:
            if t.get("id") == task.get("id"):
                t["completed"] = True
                break
        memory.save_memory()
        return task

    @staticmethod
    def delete_task_by_id(memory: "JarvisMemory", task_id: int) -> bool:
        """Permanently remove a task by its ID. Returns True if removed."""
        before = len(memory.tasks)
        memory.tasks = [t for t in memory.tasks if t.get("id") != task_id]
        if len(memory.tasks) < before:
            memory.save_memory()
            return True
        return False

    # ── Announcement ─────────────────────────────────────────────────────────

    @staticmethod
    def announce_pending_tasks(memory: "JarvisMemory"):
        """Announce pending tasks for today. Silent if none."""
        pending = TaskReminder.get_pending_tasks(memory)
        if not pending:
            return  # stay silent — no tasks

        count = len(pending)
        label = "task" if count == 1 else "tasks"
        jarvis_say(f"Boss, you have {count} pending {label} today:", Colors.CYAN)
        for i, task in enumerate(pending, start=1):
            # Show overdue marker for tasks from previous days
            today = BehaviorTracker.get_today_date()
            overdue = task.get("date", today) < today
            marker = f"{Colors.ORANGE}[overdue]{Colors.END} " if overdue else ""
            print(f"  {Colors.YELLOW}{i}.{Colors.END} {marker}{task['text']}")
        print()


# ==============================================================================
# POST-EXECUTION SUGGESTION ENGINE
# ==============================================================================

class SuggestionEngine:
    """Analyzes user behavior from memory and generates 1 smart suggestion
    after every command execution.

    Suggestions are context-aware — only intents that make sense as a
    follow-up to the last command are considered. For information_query
    intents, domain-specific suggestions take priority over generic ones.
    Avoids repeating the last suggestion.
    """

    last_suggestion = None  # class-level state to prevent repetition

    # Maps last_intent → which intent categories are valid follow-ups.
    VALID_FOLLOWUPS: dict = {
        "open_app":         ["open", "play"],
        "play_song":        ["play"],
        "media_control":    ["play"],
        "system_action":    ["open", "play"],
        "translate":        ["translate"],
        "analyze_data":     ["analyze"],
        "information_query":["open", "search", "domain"],  # domain = query follow-ups
        "get_weather":      ["open", "domain"],
        "get_system_info":  [],
        "none":             [],
    }

    # Intent keywords used to classify a suggestion string
    _INTENT_KEYWORDS: dict = {
        "open":     ("open ", "go to ", "launch "),
        "play":     ("play ",),
        "analyze":  ("analyze ",),
        "translate":("translate ",),
        "search":   ("search ", "what ", "how ", "why "),
        "domain":   ("check ", "view ", "read ", "watch "),  # domain follow-ups
    }

    # Domain keyword → suggestion text
    # Ordered: more specific domains first
    _DOMAIN_RULES: list = [
        # Sports
        (["ipl", "match", "score", "cricket", "football", "nba", "goal",
          "winner", "league", "player", "wicket", "over", "innings"],
         "check live score"),
        # Weather
        (["weather", "temperature", "rain", "forecast", "humidity",
          "climate", "wind", "storm", "sunny"],
         "check weekly forecast"),
        # Finance
        (["stock", "market", "crypto", "bitcoin", "nifty", "sensex",
          "share", "invest", "price", "rate"],
         "view detailed chart"),
        # News / headlines
        (["news", "headline", "latest", "breaking", "update", "election",
          "vote", "government", "minister"],
         "read full article"),
        # Movies / entertainment
        (["movie", "film", "trailer", "series", "episode", "cast",
          "release", "watch"],
         "watch trailer"),
    ]

    @classmethod
    def _domain_suggestion(cls, query_text: str) -> str:
        """Return a domain-specific suggestion for an information query, or None."""
        q = query_text.lower()
        for keywords, suggestion in cls._DOMAIN_RULES:
            if any(kw in q for kw in keywords):
                return suggestion
        return None

    @classmethod
    def _suggestion_category(cls, text: str) -> str:
        """Return the intent category a suggestion string belongs to."""
        t = text.lower()
        for category, prefixes in cls._INTENT_KEYWORDS.items():
            if any(t.startswith(p) for p in prefixes):
                return category
        return "other"

    @classmethod
    def _is_allowed(cls, suggestion: str, allowed_categories: list) -> bool:
        """Return True if the suggestion belongs to one of the allowed categories."""
        if not allowed_categories:
            return False
        return cls._suggestion_category(suggestion) in allowed_categories

    @staticmethod
    def call_llm(prompt: str) -> str:
        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return ""
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 50
        }
        try:
            res = requests.post(endpoint, headers=headers, json=payload, timeout=5)
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            pass
        return ""

    @staticmethod
    def generate(memory, last_intent: str, entities: dict):
        if not hasattr(memory, "recent_intents"):
            memory.recent_intents = []
        if not hasattr(memory, "patterns"):
            memory.patterns = {}
        if not hasattr(memory, "session_mode"):
            memory.session_mode = "general"

        # Update tracking
        memory.recent_intents.append(last_intent)
        if len(memory.recent_intents) > 10:
            memory.recent_intents.pop(0)
            
        if len(memory.recent_intents) >= 3:
            key = tuple(memory.recent_intents[-3:-1])
            val = memory.recent_intents[-1]
            if key not in memory.patterns:
                memory.patterns[key] = []
            if val not in memory.patterns[key]:
                memory.patterns[key].append(val)

        # STEP 1: ADD INPUT CONTEXT
        context = {
            "last_intent": last_intent,
            "entities": entities,
            "recent_intents": memory.recent_intents,
            "session_mode": memory.session_mode,
        }

        # STEP 2: BEHAVIOR MATCH (PRIORITY 1)
        behavior_result = None
        if len(memory.recent_intents) >= 2:
            pattern_key = tuple(memory.recent_intents[-2:])
            if pattern_key in memory.patterns and memory.patterns[pattern_key]:
                behavior_result = random.choice(memory.patterns[pattern_key])

        # STEP 3: DOMAIN RULES (PRIORITY 2)
        domain_result = None
        if context["session_mode"] == "work":
            domain_result = "export results"
        elif context["session_mode"] == "entertainment":
            domain_result = "play next song"

        # Check existing domain rule logic if nothing found yet
        if not domain_result and last_intent in ("information_query", "get_weather"):
            query_text = (entities.get("query_text", "") or entities.get("query", ""))
            if query_text:
                domain_sug = SuggestionEngine._domain_suggestion(query_text)
                if domain_sug:
                    domain_result = domain_sug

        # STEP 4: AI SUGGESTION (PRIORITY 3)
        ai_result = None
        if not behavior_result and not domain_result:
            prompt = f"""
User just did: {context['last_intent']}
Recent actions: {context['recent_intents']}
Domain: {context['session_mode']}

Suggest ONE useful next action.
Rules:
- Keep it short (max 5 words)
- No random suggestions
- Must be logical continuation
"""
            ai_output = SuggestionEngine.call_llm(prompt)
            if ai_output:
                # STEP 5: FILTER AI OUTPUT
                bad_keywords = ["play music", "open chrome"]
                if not any(k in ai_output.lower() for k in bad_keywords):
                    ai_result = ai_output.strip().lower()

        # STEP 6: FINAL DECISION
        suggestion = (
            behavior_result or
            domain_result or
            ai_result
        )

        # STEP 7: ANTI-SPAM
        if suggestion == SuggestionEngine.last_suggestion:
            return None

        SuggestionEngine.last_suggestion = suggestion
        return suggestion


def format_suggestion(text: str) -> str:
    """Format a suggestion in JARVIS tone with natural variety."""
    phrases = [
        f"You usually follow this with '{text}'.",
        f"Might I suggest {text}?",
        f"Based on your pattern, {text} seems likely.",
        f"You may want to {text}.",
    ]
    return random.choice(phrases)


def resolve_browser(intent: str, entities: dict) -> str:
    """Resolve the correct browser for a given intent and entities.
    
    Rules:
      - If entities explicitly name a browser, use it.
      - play_song intent → Brave (YouTube/Spotify always in Brave).
      - youtube intent   → Brave (any YouTube-related open).
      - Everything else  → Chrome (default).
    """
    if entities.get("browser"):
        return entities["browser"]

    if intent in ("play_song", "youtube"):
        return "brave"

    return "chrome"


# ==============================================================================
# TRANSLATION ENGINE
# ==============================================================================

class TranslationEngine:
    """Translates text between any languages using Google Translate (no API key needed).
    
    Auto-detects source language. Defaults target to English if not specified.
    Uses the free gtx endpoint — no quota, no key, works offline-tolerant.
    """

    # Map common language names to BCP-47 codes accepted by the gtx endpoint
    LANG_CODES = {
        "english": "en", "hindi": "hi", "french": "fr", "spanish": "es",
        "german": "de", "italian": "it", "portuguese": "pt", "russian": "ru",
        "japanese": "ja", "chinese": "zh-CN", "arabic": "ar", "korean": "ko",
        "dutch": "nl", "turkish": "tr", "polish": "pl", "swedish": "sv",
        "danish": "da", "norwegian": "no", "finnish": "fi", "greek": "el",
        "hebrew": "iw", "thai": "th", "vietnamese": "vi", "indonesian": "id",
        "malay": "ms", "bengali": "bn", "urdu": "ur", "punjabi": "pa",
        "gujarati": "gu", "marathi": "mr", "tamil": "ta", "telugu": "te",
        "kannada": "kn", "malayalam": "ml", "nepali": "ne", "sinhala": "si",
        "burmese": "my", "khmer": "km", "lao": "lo", "mongolian": "mn",
        "ukrainian": "uk", "czech": "cs", "slovak": "sk", "hungarian": "hu",
        "romanian": "ro", "bulgarian": "bg", "croatian": "hr", "serbian": "sr",
        "catalan": "ca", "latvian": "lv", "lithuanian": "lt", "estonian": "et",
        "slovenian": "sl", "albanian": "sq", "macedonian": "mk", "icelandic": "is",
        "afrikaans": "af", "swahili": "sw", "zulu": "zu", "yoruba": "yo",
        "igbo": "ig", "hausa": "ha", "amharic": "am", "somali": "so",
        "persian": "fa", "farsi": "fa", "pashto": "ps", "azerbaijani": "az",
        "georgian": "ka", "armenian": "hy", "kazakh": "kk", "uzbek": "uz",
    }

    @staticmethod
    def sanitize_translation_input(user_input: str) -> tuple:
        """Deterministically extract (text_to_translate, target_language) from
        a raw user command, bypassing AI entity extraction errors.

        Handles:
          - translate hello to hindi
          - translate hello into hindi
          - translate hello in hindi
          - translate tussi jithe vi jaande o sirra karane into english
          - translate नमस्ते to french
          - translate hola                          (no target → default english)

        Also cleans up cases where the AI already extracted entities but
        accidentally included "to <lang>" / "into <lang>" inside the text field.

        Returns:
            (source_text: str, target_lang: str)
        """
        text = user_input.strip()

        # Remove leading "translate" keyword (case-insensitive)
        text = re.sub(r"^translate\s+", "", text, flags=re.IGNORECASE).strip()

        # Try each separator pattern — longest match wins (greedy on text side)
        # Only accept the split when the captured language token is a known
        # language name or a 2-letter BCP-47 code.  This prevents false splits
        # like "good morning to japanese" → text="good morning to", lang="japanese"
        # being confused with "good morning" → text="good", lang="morning".
        patterns = [
            r"^(.+?)\s+into\s+([a-zA-Z\-]+)\s*$",   # "into" — most specific
            r"^(.+?)\s+to\s+([a-zA-Z\-]+)\s*$",
            r"^(.+?)\s+in\s+([a-zA-Z\-]+)\s*$",
        ]
        for pattern in patterns:
            match = re.match(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                source_text = match.group(1).strip()
                target_lang = match.group(2).strip().lower()
                # Only accept if target_lang is a recognised language name/code
                is_known_lang = (
                    target_lang in TranslationEngine.LANG_CODES
                    or (len(target_lang) == 2 and target_lang.isalpha())
                )
                if is_known_lang:
                    return source_text, target_lang

        # No separator found — translate to English by default
        return text.strip(), "english"

    @staticmethod
    def _resolve_lang_code(lang_name: str) -> str:
        """Convert a language name to its BCP-47 code. Falls back to the raw value."""
        return TranslationEngine.LANG_CODES.get(lang_name.lower().strip(), lang_name.lower().strip())

    @staticmethod
    def translate(text: str, target: str = "english") -> tuple:
        """Translate text to the target language.
        
        Returns:
            (translated_text, detected_lang_code)
            On failure: (error_message, None)
        """
        try:
            tl = TranslationEngine._resolve_lang_code(target)
            url = "https://translate.googleapis.com/translate_a/single"
            params = {
                "client": "gtx",
                "sl": "auto",   # auto-detect source language
                "tl": tl,
                "dt": "t",
                "q": text,
            }
            response = requests.get(url, params=params, timeout=5)

            if response.status_code != 200:
                return "Translation failed, Boss.", None

            data = response.json()
            translated = "".join(item[0] for item in data[0] if item[0])

            # data[2] holds the detected source language code when available
            detected = data[2] if len(data) > 2 and data[2] else None

            return translated, detected

        except Exception:
            return "Translation system is currently unavailable, Boss.", None


# ==============================================================================
# DATA ANALYSIS ENGINE
# ==============================================================================

try:
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")   # non-interactive backend — no GUI window needed
    import matplotlib.pyplot as plt
    from sklearn.linear_model import LinearRegression
    import numpy as np
    _DATA_LIBS_AVAILABLE = True
except ImportError:
    _DATA_LIBS_AVAILABLE = False


class DataAnalyzer:
    """Loads CSV/Excel files, generates insights, charts, and linear predictions.
    
    All methods are static and return clean data — no side effects except
    writing the chart PNG to disk.
    """

    # ── File loading ──────────────────────────────────────────────────────────

    @staticmethod
    def load_file(file_path: str):
        """Load a CSV or Excel file into a DataFrame.
        
        Returns:
            (DataFrame, None)  on success
            (None, error_str)  on failure
        """
        if not _DATA_LIBS_AVAILABLE:
            return None, "Data analysis libraries not installed. Run: pip install pandas matplotlib scikit-learn openpyxl"

        if not os.path.exists(file_path):
            return None, f"File not found: {file_path}"

        ext = os.path.splitext(file_path)[1].lower()
        try:
            if ext == ".csv":
                df = pd.read_csv(file_path)
            elif ext in (".xlsx", ".xls"):
                df = pd.read_excel(file_path)
            else:
                return None, f"Unsupported format '{ext}'. Use .csv or .xlsx"

            if df.empty:
                return None, "File loaded but contains no data."

            return df, None
        except Exception as e:
            return None, f"Could not read file: {e}"

    # ── Insights ──────────────────────────────────────────────────────────────

    @staticmethod
    def analyze(df):
        """Generate summary insights from a DataFrame.
        
        Returns:
            (insights_list, numeric_cols_list)
        """
        rows, cols = df.shape
        numeric_cols = df.select_dtypes(include=np.number).columns.tolist()

        insights = []
        insights.append(f"Dataset: {rows} rows, {cols} columns.")

        missing = df.isnull().sum().sum()
        if missing:
            insights.append(f"Missing values: {missing} cells across the dataset.")

        if numeric_cols:
            for col in numeric_cols:
                avg     = round(df[col].mean(), 2)
                max_val = df[col].max()
                min_val = df[col].min()
                insights.append(f"{col}: avg={avg}, max={max_val}, min={min_val}")
        else:
            insights.append("No numeric columns found for statistical analysis.")

        return insights, numeric_cols

    # ── Chart generation ──────────────────────────────────────────────────────

    @staticmethod
    def generate_chart(df, numeric_cols: list, filename: str = "chart.png") -> str:
        """Plot the first numeric column as a line chart and save to PNG.
        
        Returns:
            filename on success, None if no numeric data.
        """
        if not numeric_cols:
            return None

        col = numeric_cols[0]
        try:
            plt.figure(figsize=(10, 4))
            df[col].plot(color="#00bfff", linewidth=1.5)
            plt.title(f"{col} — Trend", fontsize=13)
            plt.xlabel("Index")
            plt.ylabel(col)
            plt.tight_layout()
            plt.savefig(filename, dpi=100)
            plt.close()
            return filename
        except Exception as e:
            logging.debug(f"DataAnalyzer chart error: {e}")
            return None

    # ── Linear prediction ─────────────────────────────────────────────────────

    @staticmethod
    def predict(df, numeric_cols: list):
        """Fit a simple linear regression on the first numeric column and
        predict the next value (index = len(series)).
        
        Returns:
            Predicted float rounded to 2 dp, or None if insufficient data.
        """
        if not numeric_cols:
            return None

        col = numeric_cols[0]
        y = df[col].dropna().values

        if len(y) < 5:
            return None

        X = np.arange(len(y)).reshape(-1, 1)
        model = LinearRegression()
        model.fit(X, y)
        next_val = model.predict([[len(y)]])[0]
        return round(float(next_val), 2)


# # NEW: Rate Limiting System
class RateLimiter:
    """Tracks and enforces Groq Free Plan limits (RPM-30, RPD-1k, TPM-12k, TPD-100k)."""
    
    def __init__(self, memory: JarvisMemory):
        self.memory = memory
        self.minute_requests = [] # List of (timestamp)
        self.minute_tokens = [] # List of (timestamp, token_count)
        
    def check_limit(self, estimated_tokens: int = 500) -> Tuple[bool, str]:
        now = time.time()
        today = datetime.now().strftime("%Y-%m-%d")
        
        # Reset daily counts if it's a new day
        if self.memory.last_reset_date != today:
            self.memory.daily_requests = 0
            self.memory.daily_tokens = 0
            self.memory.last_reset_date = today
            self.memory.save_memory()

        # Clean old minute entries
        self.minute_requests = [t for t in self.minute_requests if now - t < 60]
        self.minute_tokens = [t for t in self.minute_tokens if now - t[0] < 60]
        
        # 1. RPM Check (30)
        if len(self.minute_requests) >= 30:
            return False, "RPM Limit reached (30 requests/min)."
            
        # 2. TPM Check (12k)
        current_minute_tokens = sum(t[1] for t in self.minute_tokens)
        if current_minute_tokens + estimated_tokens > 12000:
            return False, f"TPM Limit reached ({current_minute_tokens}/12k tokens/min)."
            
        # 3. RPD Check (1k)
        if self.memory.daily_requests >= 1000:
            return False, "RPD Limit reached (1k requests/day)."
            
        # 4. TPD Check (100k)
        if self.memory.daily_tokens >= 100000:
            return False, "TPD Limit reached (100k tokens/day)."
            
        return True, ""

    def record_usage(self, token_count: int):
        now = time.time()
        self.minute_requests.append(now)
        self.minute_tokens.append((now, token_count))
        
        self.memory.daily_requests += 1
        self.memory.daily_tokens += token_count
        self.memory.save_memory()

# # NEW: Grok AI Intent Router
class IntentRouter:
    """Uses Grok AI (xAI) to analyze user input and extract intent/entities."""
    
    # OLLAMA_URL = "http://localhost:11434/api/generate" # Legacy TinyLlama
    XAI_ENDPOINT = "https://api.x.ai/v1/chat/completions"
    
    @staticmethod
    def _get_ai_config():
        """# NEW: Auto-detects if using Grok (xAI) or Groq based on key prefix."""
        api_key = os.getenv("XAI_API_KEY")
        if not api_key:
            return None, None, None
            
        if api_key.startswith("gsk_"):
            # It's a Groq key
            return api_key, "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"
        else:
            # Assume it's a Grok (xAI) key
            return api_key, "https://api.x.ai/v1/chat/completions", "grok-beta"

    @staticmethod
    def _ollama_fallback(text: str, is_intent: bool = True):
        """# NEW: Fallback to local Ollama if Groq/Grok limits reached."""
        try:
            jarvis_say("Local engine (Ollama) engaged...", Colors.YELLOW)
            url = "http://localhost:11434/api/generate"
            
            if is_intent:
                prompt = f"""
                [INST] You are an Intent Router for a JARVIS assistant. 
                Analyze the input and return ONLY a JSON object. 
                Types: "command", "query", "chat".
                Intents: "open_app", "play_song", "media_control", "system_action", "get_system_info", "get_weather", "information_query", "none".
                Query categories: "news", "social", "local", "general".
                Entities: app, song, platform, browser, info_type, location, query_text, query_category.
                Input: "{text}"
                Output: [/INST]
                """
                res = requests.post(url, json={"model": "tinyllama", "prompt": prompt, "stream": False}, timeout=10)
                if res.status_code == 200:
                    result = res.json().get("response", "").strip()
                    start = result.find("{")
                    end = result.rfind("}") + 1
                    if start != -1 and end != 0:
                        return json.loads(result[start:end])
            else:
                res = requests.post(url, json={"model": "tinyllama", "prompt": f"Respond very concisely to: {text}", "stream": False}, timeout=15)
                if res.status_code == 200:
                    return res.json().get("response", "").strip()
                    
        except Exception as e:
            logging.debug(f"Ollama fallback failed: {e}")
        
        return {"type": "fallback", "confidence": 0} if is_intent else "Local engine also unavailable, Boss."

    @staticmethod
    def route(text: str) -> Dict:
        """Sends input to AI and returns a structured JSON response with query detection."""
        # Use global rate limiter if available
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            # Rough estimation: 1 word ~ 1.3 tokens
            estimated = int(len(text.split()) * 1.5) + 300 # + system prompt
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                logging.warning(f"Rate Limiter: {msg}")
                return IntentRouter._ollama_fallback(text, is_intent=True)

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            logging.error("AI API Key missing in .env")
            return {"type": "fallback", "confidence": 0}

        prompt = f"""
        Analyze the input and return ONLY a JSON object.
        
        CRITICAL: Distinguish between COMMANDS and QUERIES:
        - COMMANDS: System actions (open, close, play, pause, schedule, mute, etc.) → type: "command"
        - QUERIES: Information-seeking questions → type: "query"
        - CHAT: Conversational statements → type: "chat"
        
        Types: "command", "query", "chat"
        Intents: "open_app", "play_song", "media_control", "system_action", "get_system_info", "get_weather", "information_query", "none"
        Query Categories: "news", "social", "local", "general"
        Entities: app, song, platform, browser, info_type, location, query_text, query_category
        
        ADDITIONAL FIELDS for query type only:
        intent_type: classify the kind of answer needed:
          "real_time"   → needs live/current data (scores, prices, weather, elections, breaking news)
          "factual"     → stable correct answer (capital of France, definitions, historical facts)
          "explanation" → conceptual understanding (how does X work, what is black hole, explain Y)
          "entertainment" → content consumption (funny reels, lofi music, movie trailer, trending)
        open_platforms: true | false
          false = AI answer alone is sufficient (high-confidence factual queries)
          true  = open browser platforms after answering
        
        COMMAND Examples:
        Input: "open youtube"
        Output: {{"type": "command", "intent": "open_app", "entities": {{"app": "youtube"}}, "confidence": 100}}
        
        Input: "play amplifier on brave"
        Output: {{"type": "command", "intent": "play_song", "entities": {{"song": "amplifier", "platform": "youtube", "browser": "brave"}}, "confidence": 98}}
        
        Input: "close chrome"
        Output: {{"type": "command", "intent": "system_action", "entities": {{"action": "close", "app": "chrome"}}, "confidence": 100}}
        
        QUERY Examples:
        Input: "bengal elections 2026"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "real_time", "open_platforms": true, "entities": {{"query_text": "bengal elections 2026", "query_category": "news"}}, "confidence": 95}}
        
        Input: "most liked insta reel"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "entertainment", "open_platforms": true, "entities": {{"query_text": "most liked insta reel", "query_category": "social"}}, "confidence": 90}}
        
        Input: "petrol pumps near gota"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "real_time", "open_platforms": true, "entities": {{"query_text": "petrol pumps near gota", "query_category": "local", "location": "gota"}}, "confidence": 95}}
        
        Input: "what is black hole"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "explanation", "open_platforms": true, "entities": {{"query_text": "what is black hole", "query_category": "general"}}, "confidence": 90}}
        
        Input: "capital of france"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "factual", "open_platforms": false, "entities": {{"query_text": "capital of france", "query_category": "general"}}, "confidence": 97}}
        
        Input: "ipl score today"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "real_time", "open_platforms": true, "entities": {{"query_text": "ipl score today", "query_category": "news"}}, "confidence": 95}}
        
        Input: "best phone under 20k"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "factual", "open_platforms": true, "entities": {{"query_text": "best phone under 20k", "query_category": "general"}}, "confidence": 92}}

        DATA ANALYSIS Examples:
        Input: "analyze sales.csv"
        Output: {{"type": "command", "intent": "analyze_data", "entities": {{"file": "sales.csv"}}, "confidence": 95}}

        Input: "analyze report.xlsx"
        Output: {{"type": "command", "intent": "analyze_data", "entities": {{"file": "report.xlsx"}}, "confidence": 95}}

        Input: "analyze data.csv"
        Output: {{"type": "command", "intent": "analyze_data", "entities": {{"file": "data.csv"}}, "confidence": 95}}

        TRANSLATION Examples:
        Input: "translate hello to hindi"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "hello", "target_language": "hindi"}}, "confidence": 95}}

        Input: "translate hola to english"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "hola", "target_language": "english"}}, "confidence": 95}}

        Input: "translate bonjour"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "bonjour"}}, "confidence": 90}}

        Input: "translate नमस्ते to french"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "नमस्ते", "target_language": "french"}}, "confidence": 95}}

        SCREENSHOT Examples:
        Input: "take screenshot"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "capture screen"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "screenshot this"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "take a screenshot"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "{text}"
        Output:
        """
        
        try:
            # # UPDATED: Dynamic AI Routing
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are an Intent Router for a JARVIS assistant. Distinguish between commands (system actions) and queries (information-seeking). Return ONLY valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=10)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                result = res_json['choices'][0]['message']['content'].strip()
                # Extract JSON if model adds extra text
                start = result.find("{")
                end = result.rfind("}") + 1
                if start != -1 and end != 0:
                    return json.loads(result[start:end])
            elif response.status_code == 429:
                return IntentRouter._ollama_fallback(text, is_intent=True)
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
        except Exception as e:
            logging.debug(f"AI routing failed: {e}")
            
        return {"type": "fallback", "confidence": 0}


# # NEW: Query Automation System
class QueryAutomation:
    """Intent-type classification system that selects platforms based on what kind
    of answer the query needs — not just what topic it's about.
    
    4 intent types: real_time, factual, explanation, entertainment
    Domain detection: sports, finance, medical, coding, legal, music, social, movies, weather, politics
    Max 2 platforms per query. 0 platforms for high-confidence factual queries.
    """
    
    # Confidence threshold for automation (unchanged)
    CONFIDENCE_THRESHOLD = 85
    
    # Platform URLs — base set + new domain-specific platforms
    PLATFORMS = {
        # Generic
        "google":               "https://www.google.com/search?q={}",
        "google_news":          "https://news.google.com/search?q={}",
        "youtube":              "https://www.youtube.com/results?search_query={}",
        "instagram_search":     "https://www.instagram.com/explore/search/keyword/?q={}",
        "maps":                 "https://www.google.com/maps/search/{}",
        # Domain-specific
        "crex":                 "https://crex.live",
        "google_search_sports": "https://www.google.com/search?q={}&sports=1",
        "google_finance":       "https://www.google.com/search?q={}&tbm=fin",
        "webmd":                "https://www.webmd.com/search/search_results/default.aspx?query={}",
        "stackoverflow":        "https://stackoverflow.com/search?q={}",
        "spotify_search":       "https://open.spotify.com/search/{}",
    }
    
    # ── Intent → Domain → Platform list (max 2 entries per list) ──────────────
    INTENT_PLATFORM_MAP = {
        "real_time": {
            "default":  ["google_news", "google"],
            "sports":   ["google_search_sports", "crex"],
            "finance":  ["google_finance", "google"],
            "weather":  ["google"],             # Google shows live weather card
            "politics": ["google_news", "google"],
        },
        "factual": {
            "default":  [],                     # answered inline — no browser
            "medical":  ["webmd"],
            "coding":   ["stackoverflow"],
            "legal":    ["google"],
        },
        "explanation": {
            "default":  ["google", "youtube"],
            "science":  ["google", "youtube"],
            "coding":   ["stackoverflow", "youtube"],
        },
        "entertainment": {
            "default":  ["youtube"],
            "social":   ["instagram_search", "youtube"],
            "music":    ["youtube", "spotify_search"],
            "movies":   ["youtube"],
        },
    }
    
    # ── Domain keyword lists (≤10 entries each) ────────────────────────────────
    DOMAIN_KEYWORDS = {
        "sports":   ["score", "match", "ipl", "cricket", "football", "nba", "goal", "winner", "league", "player"],
        "finance":  ["stock", "share", "market", "nifty", "sensex", "crypto", "bitcoin", "invest", "stock price", "finance"],
        "medical":  ["symptom", "disease", "medicine", "doctor", "treatment", "health", "pain", "cure", "fever", "virus"],
        "coding":   ["code", "error", "bug", "python", "javascript", "rest api", "syntax", "debug", "programming", "recursion"],
        "legal":    ["lawsuit", "legal advice", "court case", "legal rights", "section ipc", "judgment", "penalty", "lawyer", "attorney", "legislation"],
        "music":    ["song", "album", "artist", "lyrics", "playlist", "music", "track", "singer", "band", "concert"],
        "social":   ["reel", "meme", "trend", "viral", "instagram", "hashtag", "tiktok", "shorts", "influencer", "social media"],
        "movies":   ["movie", "film", "trailer", "review", "cast", "release date", "cinema", "series", "episode", "watch film"],
        "weather":  ["weather", "temperature", "rain", "forecast", "humidity", "climate", "wind", "storm", "snow", "sunny"],
        "politics": ["election", "vote", "political party", "minister", "government", "parliament", "bill", "policy", "president", "prime minister"],
    }

    @staticmethod
    def _detect_domain(query_text: str) -> str:
        """Detect the domain of a query from its keywords.
        Returns one of: sports, finance, medical, coding, legal, music,
                        social, movies, weather, politics, general
        """
        text_lower = query_text.lower()
        for domain, keywords in QueryAutomation.DOMAIN_KEYWORDS.items():
            if any(kw in text_lower for kw in keywords):
                return domain
        return "general"

    @staticmethod
    def should_automate(ai_data: Dict) -> bool:
        """Entry gate — unchanged confidence threshold logic."""
        if not ai_data:
            return False
        if ai_data.get("type", "").lower() != "query":
            return False
        if ai_data.get("intent", "") != "information_query":
            return False
        if ai_data.get("confidence", 0) < QueryAutomation.CONFIDENCE_THRESHOLD:
            logging.debug(f"QueryAutomation: Confidence too low ({ai_data.get('confidence')}% < {QueryAutomation.CONFIDENCE_THRESHOLD}%)")
            return False
        return True

    @staticmethod
    def execute_automation(ai_data: Dict, memory=None):
        """Execute platform automation using 4-tier intent classification.
        
        Flow:
          1. Read intent_type from AI output (fallback: infer from query_category)
          2. Detect domain from query_text keywords
          3. Look up INTENT_PLATFORM_MAP[intent_type][domain]
          4. If open_platforms == False → skip browser, AI answer only
          5. Open ≤2 platforms with contextual JARVIS feedback
        """

        entities    = ai_data.get("entities", {})
        query_text  = entities.get("query_text", "")
        query_category = entities.get("query_category", "general")
        location    = entities.get("location", "")

        if not query_text:
            return

        shared_hud.activate(query=query_text, platforms=[])
        shared_hud.update_status("SCANNING", "#ffaa00")
        shared_hud.set_progress(10)

        # ── 1. Resolve intent_type ─────────────────────────────────────────────
        intent_type = ai_data.get("intent_type", "").lower()
        if intent_type not in QueryAutomation.INTENT_PLATFORM_MAP:
            # Fallback: infer from query_category (backward compat)
            _fallback_map = {
                "news":    "real_time",
                "social":  "entertainment",
                "local":   "real_time",
                "general": "explanation",
            }
            intent_type = _fallback_map.get(query_category, "explanation")

        # ── 2. Check open_platforms flag ───────────────────────────────────────
        open_platforms = ai_data.get("open_platforms", True)  # default True for backward compat

        # ── 3. Detect domain ───────────────────────────────────────────────────
        domain = QueryAutomation._detect_domain(query_text)

        # ── FORCE real-time domains to always open platforms ───────────────────
        # AI sometimes sets open_platforms=False for real-time queries when it
        # thinks it can answer inline. For live data (scores, weather, news,
        # prices) we must always open a trusted source — never rely on AI alone.
        FORCE_OPEN_DOMAINS = {"sports", "weather", "finance", "politics", "general"}
        if intent_type == "real_time":
            open_platforms = True   # always open for any real_time query
        elif intent_type == "real_time" and domain in FORCE_OPEN_DOMAINS:
            open_platforms = True

        # ── 4. Resolve platform list ───────────────────────────────────────────
        intent_map  = QueryAutomation.INTENT_PLATFORM_MAP.get(intent_type, {})
        platform_keys = intent_map.get(domain, intent_map.get("default", []))
        platform_keys = platform_keys[:2]  # hard cap at 2

        # ── 5. Special case: local/maps queries ───────────────────────────────
        if query_category == "local":
            platform_keys = ["maps"]
            fuel_keywords = ["petrol", "diesel", "fuel", "gas", "pump"]
            if any(kw in query_text.lower() for kw in fuel_keywords):
                platform_keys = ["maps", "google"]
            open_platforms = True

        # ── 6. Browser selection ───────────────────────────────────────────────
        # YouTube platforms always open in Brave; everything else uses Chrome
        # unless the user explicitly names a browser in the query.
        user_browser = next(
            (b for b in ("brave", "edge", "firefox") if b in query_text.lower()), ""
        )
        if user_browser:
            browser = user_browser
        elif any(k in platform_keys for k in ("youtube", "spotify_search")):
            browser = "brave"
        else:
            browser = resolve_browser("information_query", {"browser": ""})

        # ── 7. Encode query ────────────────────────────────────────────────────
        search_text = query_text
        if location:
            # For local queries, append location if not already in text
            if location.lower() not in query_text.lower():
                search_text = f"{query_text} {location}"
        encoded = _encode_query(search_text)

        # ── 8. Open platforms (if allowed) ────────────────────────────────────
        platforms_opened = []
        PLATFORM_LABELS = {
            "google":               "Google Search",
            "google_news":          "Google News",
            "youtube":              "YouTube",
            "instagram_search":     "Instagram",
            "maps":                 "Google Maps",
            "crex":                 "CREX",
            "google_search_sports": "Google Sports",
            "google_finance":       "Google Finance",
            "webmd":                "WebMD",
            "stackoverflow":        "Stack Overflow",
            "spotify_search":       "Spotify",
        }
        
        if open_platforms and platform_keys:
            shared_hud.update_platforms([PLATFORM_LABELS.get(k, k) for k in platform_keys])
            shared_hud.set_progress(50)
            shared_hud.update_status("OPENING PLATFORMS", "#ffaa00")

            for i, key in enumerate(platform_keys):
                url_template = QueryAutomation.PLATFORMS.get(key)
                if not url_template:
                    continue
                # Static URLs (no {} placeholder) are used as-is
                url = url_template.format(encoded) if "{}" in url_template else url_template
                SystemActions.open_url(url, browser_name=browser)
                platforms_opened.append(key)
                if i < len(platform_keys) - 1:
                    time.sleep(0.5)  # brief delay between tabs

        # ── 9. Contextual JARVIS feedback ─────────────────────────────────────
        if platforms_opened:
            labels = " and ".join(PLATFORM_LABELS.get(k, k) for k in platforms_opened)
            jarvis_say(f"Opening {labels} for that, Boss.", Colors.GREEN)
        # (no feedback when open_platforms=False — AI answer already shown above)

        # ── 10. Log ────────────────────────────────────────────────────────────
        JarvisLogger.log_action({
            "intent":           "query_automation",
            "query":            query_text,
            "category":         query_category,
            "intent_type":      intent_type,
            "domain":           domain,
            "platforms_opened": platforms_opened,
            "open_platforms":   open_platforms,
            "confidence":       ai_data.get("confidence", 0),
            "browser":          browser,
            "success":          True,
        })

        shared_hud.set_progress(100)
        shared_hud.update_status("COMPLETE", "#00ff99")

# # NEW: Real-Time Search & News System
class SearchManager:
    """Fetches real-time search results and news, integrates with AI responses."""
    
    # Keywords that indicate the query needs live/current data
    SEARCH_KEYWORDS = [
        "news", "latest", "current", "what's going on", "what is going on",
        "happening", "updates", "recent", "today", "situation", "events",
        "search", "find", "look up", "tell me about"
    ]

    # Additional patterns that always need real-time data regardless of SEARCH_KEYWORDS
    REALTIME_PATTERNS = [
        # prices / markets
        r"\bprice\b", r"\bstock\b", r"\bcrypto\b", r"\bbitcoin\b", r"\brate\b",
        r"\bmarket\b", r"\bnifty\b", r"\bsensex\b",
        # scores / sports
        r"\bscore\b", r"\bmatch\b", r"\bipl\b", r"\bwinner\b", r"\bresult\b",
        # weather
        r"\bweather\b", r"\btemperature\b", r"\brain\b", r"\bforecast\b",
        # elections / politics
        r"\belection\b", r"\bvote\b", r"\bminister\b", r"\bgovernment\b",
        # general "who/what/when" about current events
        r"\bwho won\b", r"\bwho is\b", r"\bwhat happened\b", r"\bwhen did\b",
        r"\bhow much\b", r"\bhow many\b",
        # explicit recency
        r"\bright now\b", r"\bthis week\b", r"\bthis month\b", r"\bthis year\b",
        r"\b2024\b", r"\b2025\b", r"\b2026\b",
    ]

    @staticmethod
    def is_search_query(text: str) -> bool:
        """Check if user query is asking for real-time information (keyword-based)."""
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in SearchManager.SEARCH_KEYWORDS)

    @staticmethod
    def needs_realtime(text: str) -> bool:
        """Broader check — returns True if the query needs live data.
        
        Covers both SEARCH_KEYWORDS and REALTIME_PATTERNS so queries like
        'bitcoin price', 'ipl score', 'weather today', 'who won the match'
        are all caught even if they don't contain a SEARCH_KEYWORD.
        """
        text_lower = text.lower()
        if SearchManager.is_search_query(text_lower):
            return True
        return any(re.search(p, text_lower) for p in SearchManager.REALTIME_PATTERNS)

    @staticmethod
    def answer_with_realtime(query: str) -> str:
        """Fetch live data, validate, and generate a grounded AI answer."""
        data = SearchManager.search_google(query)
        if data:
            context = SearchManager.build_search_context(data)
            if context:
                response = SearchManager.generate_search_response(query, context)
                if "INSUFFICIENT_DATA" not in response:
                    return response
        
        # Fallback to NewsAPI if Google lacked strict data
        news_context = SearchManager.fetch_news(query)
        if news_context:
            response = SearchManager.generate_search_response(query, news_context)
            if "INSUFFICIENT_DATA" not in response:
                return response
        
        return "I couldn't find verified live data for that right now, Boss."
    
    @staticmethod
    def search_google(query: str, num_results: int = 5) -> dict:
        """Search Google using Serper API. Returns full JSON response."""
        try:
            api_key = os.getenv("SERPER_API_KEY")
            if not api_key:
                logging.warning("SERPER_API_KEY not found in .env file")
                return {}
            
            url = "https://google.serper.dev/search"
            payload = {
                "q": query,
                "num": num_results
            }
            headers = {
                "X-API-KEY": api_key,
                "Content-Type": "application/json"
            }
            
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code != 200:
                logging.error(f"Serper API error ({response.status_code}): {response.text}")
                return {}
            
            return response.json()
            
        except Exception as e:
            logging.error(f"Google search failed: {e}")
            return {}
    
    @staticmethod
    def extract_content(url: str, max_paragraphs: int = 5) -> str:
        """Extract text content from a webpage."""
        try:
            from bs4 import BeautifulSoup
            
            response = requests.get(url, timeout=5, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            
            if response.status_code != 200:
                return ""
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text from paragraphs
            paragraphs = [p.get_text().strip() for p in soup.find_all("p") if p.get_text().strip()]
            
            # Limit content size
            content = " ".join(paragraphs[:max_paragraphs])
            
            # Truncate if too long
            if len(content) > 1000:
                content = content[:1000] + "..."
            
            return content
            
        except Exception as e:
            logging.debug(f"Content extraction failed for {url}: {e}")
            return ""
    
    @staticmethod
    def build_search_context(data: dict, extract_content: bool = False) -> str:
        """Build context from search results, prioritizing live boxes."""
        if not data:
            return None
        
        context = "Live Real-Time Search Results:\n\n"
        
        if "sports" in data:
            context += f"[LIVE SPORTS DATA]: {json.dumps(data['sports'])}\n\n"
            
        if "answerBox" in data:
            context += f"[DIRECT ANSWER BOX]: {json.dumps(data['answerBox'])}\n\n"
            
        if "knowledgeGraph" in data:
            context += f"[KNOWLEDGE GRAPH]: {json.dumps(data['knowledgeGraph'])}\n\n"
            
        if "topStories" in data:
            context += "[TOP STORIES]:\n"
            for story in data["topStories"][:3]:
                context += f"- {story.get('title')} ({story.get('date', '')})\n"
            context += "\n"
            
        results = data.get("organic", [])
        if results:
            context += "[ORGANIC SEARCH RESULTS]:\n"
            for i, result in enumerate(results[:4], 1):
                title = result.get("title", "No title")
                snippet = result.get("snippet", "")
                date = result.get("date", "")
                context += f"{i}. {title} (Date: {date})\n   Summary: {snippet}\n"
        
        return context
    
    @staticmethod
    def fetch_news(query: str, max_articles: int = 5) -> str:
        """Fetch latest news from NewsAPI (fallback)."""
        try:
            api_key = os.getenv("NEWS_API_KEY")
            if not api_key:
                return None
            
            # Clean query
            query_clean = query.lower()
            for keyword in SearchManager.SEARCH_KEYWORDS:
                query_clean = query_clean.replace(keyword, "")
            query_clean = query_clean.strip()
            
            if not query_clean:
                return None
            
            url = f"https://newsapi.org/v2/everything"
            params = {
                "q": query_clean,
                "sortBy": "publishedAt",
                "language": "en",
                "apiKey": api_key,
                "pageSize": max_articles
            }
            
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code != 200:
                return None
            
            data = response.json()
            articles = data.get("articles", [])
            
            if not articles:
                return None
            
            news_text = "Latest news articles:\n\n"
            for i, article in enumerate(articles[:max_articles], 1):
                title = article.get("title", "No title")
                source = article.get("source", {}).get("name", "Unknown")
                description = article.get("description", "")
                
                news_text += f"{i}. {title}\n"
                news_text += f"   Source: {source}\n"
                if description:
                    news_text += f"   {description}\n"
                news_text += "\n"
            
            return news_text
            
        except Exception as e:
            logging.debug(f"News fetch failed: {e}")
            return None
    
    @staticmethod
    def fetch_realtime_info(query: str) -> str:
        """Fetch real-time information using Serper (primary) and NewsAPI (fallback)."""
        data = SearchManager.search_google(query)
        if data:
            context = SearchManager.build_search_context(data, extract_content=False)
            if context:
                return context
        
        # Fallback to NewsAPI
        news_context = SearchManager.fetch_news(query)
        if news_context:
            return news_context
        
        return None
    
    @staticmethod
    def generate_search_response(query: str, context: str) -> str:
        """Generate AI response with search context."""
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            estimated = int(len(query.split()) * 1.5) + int(len(context.split()) * 1.5) + 200
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                return "Rate limit reached. Here's what I found:\n\n" + context

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return "My apologies, Boss, but the AI API key is missing."

        try:
            system_prompt = """You are JARVIS, a strict, factual AI assistant.
Your ONLY source of truth is the provided real-time search data.
CRITICAL RULES:
1. NEVER guess or use internal knowledge. NEVER use past match data.
2. If asked for a live score, verify the data contains BOTH teams, match status (live/completed), and current score.
3. If the context lacks exact, up-to-date data matching the query, you MUST reply EXACTLY with: INSUFFICIENT_DATA
4. Keep the answer concise, factual, and professional. Do NOT hallucinate.
Example: 'PBKS are currently 145/3 in 16 overs against GT.'
Do NOT add assumptions. Do NOT say 'Based on the search results...'."""

            user_prompt = f"""Search Context:\n{context}\n\nUser Question: {query}\n\nOutput only the answer or INSUFFICIENT_DATA."""

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.7
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=20)
            
            if response.status_code == 200:
                res_json = response.json()
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return "Rate limit reached. Here's what I found:\n\n" + context
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
                return "Couldn't process the information, Boss. Here's what I found:\n\n" + context
                
        except Exception as e:
            logging.error(f"Search AI generation failed: {e}")
            return "Couldn't process the information, Boss. Here's what I found:\n\n" + context

class ChatManager:
    """# UPDATED: Handles conversational logic with AI Generation."""
    
    @staticmethod
    def get_fast_response(text: str) -> Optional[str]:
        """# NEW: Instant response for simple greetings/status without AI."""
        text = text.lower().strip()
        
        intent_map = {
            "greeting": (["hi", "hello", "hey", "greetings"], ["Hello! How can I help you today?", "Greetings!", "At your service, Boss."]),
            "status": (["how are you", "status"], ["I'm functioning at 100% capacity.", "All systems nominal.", "Optimized and ready."]),
            "help": (["help", "what can you do"], ["I can play songs, open apps, and control your system."])
        }
        
        for intent, (keywords, res_list) in intent_map.items():
            is_match = False
            for kw in keywords:
                # Matches if exactly the keyword OR keyword + short tail (e.g. "hello jarvis")
                if text == kw or (text.startswith(kw) and len(text.split()) <= 3):
                    is_match = True
                    break
            
            if is_match:
                import random
                return random.choice(res_list)
        return None

    @staticmethod
    def get_response(text: str, context: str) -> str:
        # 1. Try fast path first
        fast_res = ChatManager.get_fast_response(text)
        if fast_res: return fast_res
        
        # 2. AI Fallback (search is now handled upstream in handle_command)
        return ChatManager.generate_ai_response(text)

    @staticmethod
    def generate_ai_response(text: str, context: Optional[Dict] = None) -> str:
        """# NEW: Uses detected AI provider to generate a response."""
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            estimated = int(len(text.split()) * 1.5) + 100
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                return IntentRouter._ollama_fallback(text, is_intent=False)

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return "My apologies, Boss, but the AI API key is missing."

        try:
            # Build system message with memory context
            system_content = (
                "You are JARVIS, a helpful, professional AI assistant. "
                "Answer every question directly and confidently. "
                "NEVER say 'I don't know', 'I'm not aware', or mention knowledge cutoffs. "
                "If you lack exact current data, give your best answer from training knowledge "
                "and note it may have changed. Always be useful."
            )

            # Inject memory summary if provided
            if context and context.get("memory_summary"):
                system_content += f" Context about the user: {context['memory_summary']}."

            # Inject recent system events (task deletions, etc.)
            if context and context.get("recent_events"):
                system_content += f" Recent events: {context['recent_events']}."

            messages = [{"role": "system", "content": system_content}]

            # Inject conversation history
            if context and context.get("history"):
                for turn in context["history"][-6:]:
                    if turn.get("user"):
                        messages.append({"role": "user", "content": turn["user"]})
                    if turn.get("jarvis"):
                        messages.append({"role": "assistant", "content": turn["jarvis"]})

            messages.append({"role": "user", "content": text})

            # # UPDATED: Dynamic AI Generation
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=15)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return IntentRouter._ollama_fallback(text, is_intent=False)
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
        except Exception as e:
            logging.debug(f"AI Generation failed: {e}")
        return "I'm online, but my brain (AI) is having trouble connecting. Check your API key or endpoint."


# # NEW: Voice Input System
class VoiceManager:
    """# NEW: Handles Speech-to-Text with manual confirmation."""
    
    @staticmethod
    def capture_voice_input() -> Optional[str]:
        """# NEW: Captures audio and converts to text without auto-execution."""
        try:
            import speech_recognition as sr
        except ImportError:
            jarvis_say("Speech recognition library not found. Please run: pip install SpeechRecognition PyAudio", Colors.RED)
            return None

        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                # 1. Adjust for noise
                sys.stdout.write(f"\r{Colors.YELLOW}JARVIS: Adjusting for background noise...{Colors.END}")
                sys.stdout.flush()
                recognizer.adjust_for_ambient_noise(source, duration=0.8)
                
                # 2. Listen
                sys.stdout.write(f"\r{Colors.CYAN}{Colors.BOLD}JARVIS: Listening... (Speak now){Colors.END}       ")
                sys.stdout.flush()
                audio = recognizer.listen(source, timeout=5, phrase_time_limit=8)
                
                # 3. Process
                sys.stdout.write(f"\r{Colors.GREEN}JARVIS: Processing...{Colors.END}                         ")
                sys.stdout.flush()
                
                text = recognizer.recognize_google(audio)
                return text.strip()
                
        except Exception as e:
            error_msg = "Could not understand, try again"
            if "pyaudio" in str(e).lower():
                error_msg = "Microphone error: PyAudio not installed or no mic found."
            elif "timeout" in str(type(e)).lower():
                error_msg = "Listening timed out."
            
            sys.stdout.write(f"\r{Colors.RED}JARVIS: {error_msg}{Colors.END}                         ")
            sys.stdout.flush()
            time.sleep(1.5)
            return None

class MediaSearcher:
    """Handles searching and playing media with Auto-Play capability."""
    
    @staticmethod
    def play_song(query: str, platform: str = "youtube", browser_exec: str = None):
        """# UPDATED: Searches and plays a song with True Tab Reuse (No new tabs)."""
        # # NEW: Detect 'new tab' request
        query_lower = query.lower()
        force_new = any(kw in query_lower for kw in ["new tab", "another tab", "fresh tab", "new window"])
        
        # 1. Clean Query: Remove browser, platform and control keywords
        clean_query = query_lower
        browsers = SUPPORTED_BROWSERS
        platforms = SUPPORTED_PLATFORMS
        modifiers = ["on", "in", "using", "with"]
        new_tab_keywords = ["new tab", "another tab", "fresh tab", "new window"]
        
        for kw in new_tab_keywords:
            clean_query = clean_query.replace(kw, "")

        for b in browsers:
            for m in modifiers:
                clean_query = clean_query.replace(f"{m} {b}", "")
            clean_query = clean_query.replace(b, "")
            
        for p in platforms:
            for m in modifiers:
                clean_query = clean_query.replace(f"{m} {p}", "")
            clean_query = clean_query.replace(p, "")
            
        clean_query = clean_query.strip()
        query_encoded = clean_query.replace(" ", "+")

        # 2. Generate Target URL (Determine direct video or search)
        target_url = ""
        if "spotify" in platform.lower():
            target_url = f"https://open.spotify.com/search/{query_encoded}"
        else:
            # Use yt-dlp to get a direct video URL (autoplay)
            # Attempt 1: exact clean_query
            # Attempt 2: clean_query + "song" (helps with short/ambiguous titles)
            direct_url = None
            try:
                import yt_dlp
                ydl_opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'extract_flat': True,
                    'socket_timeout': 10,
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    result = ydl.extract_info(f"ytsearch1:{clean_query}", download=False)
                    if result and result.get('entries'):
                        entry = result['entries'][0]
                        video_id = entry.get('id')
                        if video_id:
                            direct_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
                            logging.debug(f"yt-dlp found: {direct_url}")
            except Exception as e:
                logging.warning(f"yt-dlp search failed for '{clean_query}': {e}")

            target_url = direct_url if direct_url else f"https://www.youtube.com/results?search_query={query_encoded}"
        
        # 3. Smart Tab Reuse Logic
        found, hwnd, media_type = SystemActions.find_media_window()
        
        if found and not force_new:
            jarvis_say(f"Reusing existing {media_type.capitalize()} session, Boss.", Colors.CYAN)
            if SystemActions.focus_app(media_type):
                time.sleep(0.6) # Wait for window to stabilize
                
                # Special Case: Spotify Desktop App (doesn't have an address bar)
                is_spotify_app = False
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if "spotify.exe" in psutil.Process(pid).name().lower():
                        is_spotify_app = True
                except: pass

                if is_spotify_app:
                    # Use Spotify URI protocol for instant app reuse
                    os.startfile(f"spotify:search:{query_encoded}")
                    return
                else:
                    # Browser-based Tab Reuse (Brave/Chrome/Edge)
                    pyautogui.hotkey('ctrl', 'l') # Focus Address Bar
                    time.sleep(0.2)
                    pyautogui.write(target_url) # Type URL directly
                    pyautogui.press('enter')
                    time.sleep(2.5)  # let navigation start before minimizing
                    MediaSearcher._minimize_media_window(hwnd)
                    return
        
        # 4. Fallback: Open in new tab
        if force_new:
            jarvis_say("Opening in new tab, Boss.", Colors.CYAN)

        browser_app = SystemActions.BROWSERS.get(browser_exec, browser_exec) if browser_exec else "default browser"
        logging.debug(f"Executing '{clean_query}' on {platform.upper()} using {browser_app}")
        SystemActions.open_url(target_url, browser_exec, force_new=force_new)
        # Wait for browser to open and page to start loading before minimizing
        time.sleep(4.0)
        MediaSearcher._minimize_media_window()

    @staticmethod
    def _minimize_media_window(hwnd=None):
        """Minimize the browser/media window so music plays in the background."""
        try:
            import win32con
            if hwnd:
                win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                return
            # No hwnd supplied — find the foreground window and minimize it
            fg = win32gui.GetForegroundWindow()
            if fg:
                win32gui.ShowWindow(fg, win32con.SW_MINIMIZE)
        except Exception as e:
            logging.debug(f"Minimize media window failed: {e}")

class LocalAppCache:
    """Scans Start Menu + Program Files once at startup and provides fuzzy app lookup."""

    # Common name → real executable stem mappings
    APP_ALIASES = {
        "word":         "winword",
        "excel":        "excel",
        "powerpoint":   "powerpnt",
        "outlook":      "outlook",
        "onenote":      "onenote",
        "access":       "msaccess",
        "publisher":    "mspub",
        "teams":        "teams",
        "whatsapp":     "whatsapp",
        "telegram":     "telegram",
        "discord":      "discord",
        "slack":        "slack",
        "zoom":         "zoom",
        "spotify":      "spotify",
        "vlc":          "vlc",
        "notepad":      "notepad",
        "notepad++":    "notepad++",
        "vscode":       "code",
        "vs code":      "code",
        "visual studio code": "code",
        "chrome":       "chrome",
        "brave":        "brave",
        "firefox":      "firefox",
        "edge":         "msedge",
        "explorer":     "explorer",
        "calculator":   "calc",
        "paint":        "mspaint",
        "task manager": "taskmgr",
        "control panel":"control",
        "settings":     "ms-settings",
        "steam":        "steam",
        "obs":          "obs64",
        "postman":      "postman",
        "figma":        "figma",
        "notion":       "notion",
        "pycharm":      "pycharm64",
        "intellij":     "idea64",
        "android studio": "studio64",
        "git bash":     "git-bash",
        "winrar":       "winrar",
        "7zip":         "7zfm",
        "7-zip":        "7zfm",
    }

    # Populated once at startup
    _cache: Dict[str, str] = {}   # stem_lower → full_path
    _built = False

    @classmethod
    def build(cls):
        """Scan Start Menu + Program Files and populate the cache. Call once at startup."""
        if cls._built:
            return
        logging.debug("LocalAppCache: scanning installed apps...")
        scan_paths = [
            os.path.expandvars(r"%ProgramFiles%"),
            os.path.expandvars(r"%ProgramFiles(x86)%"),
            os.path.expandvars(r"%AppData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%LocalAppData%\Programs"),
            os.path.expandvars(r"%LocalAppData%\Microsoft\WindowsApps"),
        ]
        found = 0
        for base in scan_paths:
            if not os.path.isdir(base):
                continue
            try:
                for root, dirs, files in os.walk(base):
                    # Skip deep vendor/resource dirs to keep scan fast
                    dirs[:] = [d for d in dirs if d.lower() not in
                                ("resources", "locales", "assets", "cache", "logs",
                                 "crashpad", "swiftshader", "extensions")]
                    for f in files:
                        if f.lower().endswith((".exe", ".lnk")):
                            stem = os.path.splitext(f)[0].lower()
                            full = os.path.join(root, f)
                            if stem not in cls._cache:   # first hit wins
                                cls._cache[stem] = full
                                found += 1
            except Exception:
                continue
        cls._built = True
        logging.debug(f"LocalAppCache: indexed {found} entries.")

    @classmethod
    def find(cls, query: str) -> Optional[str]:
        """
        Return the full path for a query, or None.
        Resolution order:
          1. Alias map  (word → winword)
          2. Exact stem match
          3. Strict fuzzy match (cutoff 0.85 + substring guard)
        """
        if not cls._built:
            cls.build()

        q = query.lower().strip()

        # 1. Alias normalisation
        q = cls.APP_ALIASES.get(q, q)

        # 2. Exact match
        if q in cls._cache:
            return cls._cache[q]

        # 3. Strict fuzzy match — high cutoff + substring guard
        #    Prevents garbage matches like "clock" → "codeblocks"
        matches = difflib.get_close_matches(q, cls._cache.keys(), n=1, cutoff=0.85)
        if matches:
            match = matches[0]
            # Extra safety: one must be a substring of the other
            if q in match or match in q:
                return cls._cache[match]

        return None


class FileOpener:
    """Scans user directories and drives for files and folders. Call once at startup."""
    
    # Common user folders
    KNOWN_FOLDERS = {
        "desktop": os.path.expandvars(r"%USERPROFILE%\Desktop"),
        "documents": os.path.expandvars(r"%USERPROFILE%\Documents"),
        "downloads": os.path.expandvars(r"%USERPROFILE%\Downloads"),
        "pictures": os.path.expandvars(r"%USERPROFILE%\Pictures"),
        "videos": os.path.expandvars(r"%USERPROFILE%\Videos"),
        "music": os.path.expandvars(r"%USERPROFILE%\Music"),
    }
    
    # Words to strip from queries
    FILLER_WORDS = {"my", "the", "a", "an", "file", "document", "folder", "open", "launch"}
    
    # Populated once at startup
    _cache: Dict[str, List[Tuple[str, float]]] = {}  # filename_lower → [(full_path, mtime), ...]
    _built = False
    
    @classmethod
    def build(cls):
        """Scan user directories and drives in background thread."""
        if cls._built:
            return
        
        def _scan():
            logging.debug("FileOpener: scanning user directories and drives...")
            
            # Scan user directories
            user_dirs = [
                os.path.expandvars(r"%USERPROFILE%\Desktop"),
                os.path.expandvars(r"%USERPROFILE%\Documents"),
                os.path.expandvars(r"%USERPROFILE%\Downloads"),
                os.path.expandvars(r"%USERPROFILE%\Pictures"),
                os.path.expandvars(r"%USERPROFILE%\Videos"),
                os.path.expandvars(r"%USERPROFILE%\Music"),
                os.path.expandvars(r"%USERPROFILE%"),
            ]
            
            found = 0
            for base_dir in user_dirs:
                if not os.path.isdir(base_dir):
                    continue
                found += cls._scan_directory(base_dir, max_depth=5)
            
            # Scan all available drives (C:, D:, E:, etc.) - root level only
            import string
            for drive_letter in string.ascii_uppercase:
                drive = f"{drive_letter}:\\"
                if os.path.exists(drive):
                    # Only scan root level of drives (not C:\Windows, etc.)
                    try:
                        for item in os.listdir(drive):
                            item_path = os.path.join(drive, item)
                            # Skip system directories
                            if item.lower() in ("windows", "program files", "program files (x86)", 
                                              "programdata", "$recycle.bin", "system volume information"):
                                continue
                            if item.startswith("$"):
                                continue
                            
                            if os.path.isdir(item_path):
                                # Scan user-created folders on drive root
                                found += cls._scan_directory(item_path, max_depth=3)
                    except (PermissionError, OSError):
                        continue
            
            cls._built = True
            logging.debug(f"FileOpener: indexed {found} files and folders.")
        
        # Run in background thread
        threading.Thread(target=_scan, daemon=True).start()
    
    @classmethod
    def _scan_directory(cls, directory: str, max_depth: int, current_depth: int = 0) -> int:
        """Recursively scan directory up to max_depth."""
        if current_depth >= max_depth:
            return 0
        
        found = 0
        try:
            for item in os.listdir(directory):
                # Skip hidden/system items
                if item.startswith(".") or item.startswith("$"):
                    continue
                
                item_path = os.path.join(directory, item)
                
                try:
                    # Get modification time
                    mtime = os.path.getmtime(item_path)
                    
                    if os.path.isfile(item_path):
                        # Skip executable files (handled by LocalAppCache)
                        if item.lower().endswith((".exe", ".dll", ".sys", ".bat", ".msi")):
                            continue
                        
                        # Index by filename (with and without extension)
                        filename = item.lower()
                        stem = os.path.splitext(filename)[0]
                        
                        # Add to cache
                        if filename not in cls._cache:
                            cls._cache[filename] = []
                        cls._cache[filename].append((item_path, mtime))
                        
                        if stem != filename:
                            if stem not in cls._cache:
                                cls._cache[stem] = []
                            cls._cache[stem].append((item_path, mtime))
                        
                        found += 1
                    
                    elif os.path.isdir(item_path):
                        # Index folder by name
                        folder_name = item.lower()
                        if folder_name not in cls._cache:
                            cls._cache[folder_name] = []
                        cls._cache[folder_name].append((item_path, mtime))
                        found += 1
                        
                        # Recurse into subdirectory
                        found += cls._scan_directory(item_path, max_depth, current_depth + 1)
                
                except (PermissionError, OSError):
                    continue
        
        except (PermissionError, OSError):
            pass
        
        return found
    
    @classmethod
    def _normalize_query(cls, query: str) -> str:
        """Remove filler words and normalize query."""
        words = query.lower().split()
        filtered = [w for w in words if w not in cls.FILLER_WORDS]
        return " ".join(filtered) if filtered else query.lower()
    
    @classmethod
    def find(cls, query: str) -> Optional[Tuple[str, int]]:
        """
        Find file or folder matching query.
        Returns: (full_path, match_count) or None
        """
        # Never match queries that look like URLs or domain names
        # e.g. "lovable.dev", "github.com", "example.co.in"
        if SystemActions.is_url(query.lower().strip()):
            return None

        if not cls._built:
            # If not built yet, try to find in known folders
            return cls._find_known_folder(query)
        
        # Check for known folders first
        folder_result = cls._find_known_folder(query)
        if folder_result:
            return folder_result
        
        # Check for drive letters (e.g., "d drive", "e drive")
        drive_result = cls._find_drive(query)
        if drive_result:
            return drive_result
        
        # Normalize query
        normalized = cls._normalize_query(query)

        # ── Exact cache hit ───────────────────────────────────────────────────
        if normalized in cls._cache:
            matches = cls._cache[normalized]
            matches.sort(key=lambda x: x[1], reverse=True)
            return (matches[0][0], len(matches))

        # ── Extension hint: "jarvis docx" → "jarvis.docx" ────────────────────
        parts = normalized.split()
        if len(parts) >= 2:
            potential_ext = parts[-1]
            if len(potential_ext) <= 5 and not potential_ext.startswith("."):
                ext_query = ".".join(parts[:-1]) + "." + potential_ext
                if ext_query in cls._cache:
                    matches = cls._cache[ext_query]
                    matches.sort(key=lambda x: x[1], reverse=True)
                    return (matches[0][0], len(matches))

        # ── Synchronous filesystem search for exact filename queries ──────────
        # Handles the case where the background index isn't built yet,
        # or the file exists but wasn't indexed (e.g. very deep path).
        # Only runs when the query looks like a specific filename (has a dot).
        if "." in normalized and " " not in normalized:
            found_path = cls._sync_find_exact(normalized)
            if found_path:
                return (found_path, 1)

        # ── Fuzzy search across all cached files ──────────────────────────────
        best_match = None
        best_score = 0
        match_count = 0

        for cached_name, paths in cls._cache.items():
            if normalized in cached_name:
                score = 1.0  # substring match
            else:
                score = difflib.SequenceMatcher(None, normalized, cached_name).ratio()

            if score > best_score and score >= 0.6:
                best_score = score
                paths.sort(key=lambda x: x[1], reverse=True)
                best_match = paths[0][0]
                match_count = len(paths)

        if best_match:
            return (best_match, match_count)

        return None

    @classmethod
    def _sync_find_exact(cls, filename: str) -> Optional[str]:
        """
        Synchronous exact-filename search across user directories.
        Used as a fallback when the background index isn't ready yet,
        or when the user asks for a specific file by name (e.g. 'jarvis.docx').
        Returns the most recently modified match, or None.
        """
        search_dirs = [
            os.path.expandvars(r"%USERPROFILE%\Desktop"),
            os.path.expandvars(r"%USERPROFILE%\Documents"),
            os.path.expandvars(r"%USERPROFILE%\Downloads"),
            os.path.expandvars(r"%USERPROFILE%\Pictures"),
            os.path.expandvars(r"%USERPROFILE%\Videos"),
            os.path.expandvars(r"%USERPROFILE%\Music"),
            os.path.expandvars(r"%USERPROFILE%"),
        ]
        candidates: list = []
        for base in search_dirs:
            if not os.path.isdir(base):
                continue
            try:
                for root, dirs, files in os.walk(base):
                    # Skip hidden / system dirs
                    dirs[:] = [d for d in dirs if not d.startswith(".") and not d.startswith("$")]
                    for f in files:
                        if f.lower() == filename:
                            full = os.path.join(root, f)
                            try:
                                candidates.append((full, os.path.getmtime(full)))
                            except OSError:
                                pass
            except (PermissionError, OSError):
                continue
        if candidates:
            candidates.sort(key=lambda x: x[1], reverse=True)
            return candidates[0][0]
        return None

    @classmethod
    def _find_known_folder(cls, query: str) -> Optional[Tuple[str, int]]:
        """Check if query matches a known folder."""
        q = query.lower().strip()
        
        # Direct folder name match
        if q in cls.KNOWN_FOLDERS:
            path = cls.KNOWN_FOLDERS[q]
            if os.path.exists(path):
                return (path, 1)
        
        # Fuzzy match on folder names
        for folder_name, folder_path in cls.KNOWN_FOLDERS.items():
            if folder_name in q or q in folder_name:
                if os.path.exists(folder_path):
                    return (folder_path, 1)
        
        return None
    
    @classmethod
    def _find_drive(cls, query: str) -> Optional[Tuple[str, int]]:
        """Check if query is a drive letter."""
        q = query.lower().strip()
        
        # Match patterns like "d drive", "e drive", "d:", "e:"
        match = re.search(r'\b([a-z])(?:\s*drive|:)?\b', q)
        if match:
            drive_letter = match.group(1).upper()
            drive_path = f"{drive_letter}:\\"
            if os.path.exists(drive_path):
                return (drive_path, 1)
        
        return None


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
        if browser_name and browser_name in SystemActions.BROWSERS:
            path = SystemActions._find_local_path(SystemActions.BROWSERS[browser_name])
            if path:
                # Chromium based browsers usually open in new tab by default if already running.
                cmd = [path, "--autoplay-policy=no-user-gesture-required", url]
                subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                return
        
        # Fallback to webbrowser
        # new=2: open in new tab if possible. new=0: same window if possible.
        webbrowser.open(url, new=2 if force_new else 0)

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
    def get_weather_info(location: str = "") -> str:
        """# NEW: Fetches live weather info for a location."""
        if not location:
            location = os.getenv("DEFAULT_CITY", "")
        if not location:
            return "Please specify a location, Boss. Example: weather in Mumbai."
        try:
            # Using wttr.in (Free, no-key weather service)
            # format=%C+%t -> Condition + Temperature
            response = requests.get(f"https://wttr.in/{location}?format=%C+%t", timeout=5)
            if response.status_code == 200:
                weather_data = response.text
                return f"The current weather in {location.capitalize()} is {weather_data}."
        except Exception as e:
            logging.debug(f"Weather fetch failed: {e}")
        return f"I'm sorry, Boss. I couldn't fetch the weather for {location} right now."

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
    def focus_app(target: str) -> bool:
        """# UPDATED: Robust window focusing using Title and Process Name."""
        target = target.lower().strip()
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

            # Match by title or process name
            if target in title or target in proc_name:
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
        "calculator":   "calc.exe",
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

        # ── helpers ───────────────────────────────────────────────────────────
        def _launch_exe(path: str) -> bool:
            try:
                subprocess.Popen(
                    f'start "" "{path}"',
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return True
            except Exception as e:
                logging.warning(f"open_app: launch failed for {path!r}: {e}")
                return False

        def _open_file(path: str) -> bool:
            try:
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
                _open_file(last_file)
                return
            if last_app_name:
                jarvis_say(f"Reopening {last_app_name.capitalize()}, Boss.", Colors.CYAN)
                SystemActions.open_app(last_app_name, force_browser=force_browser,
                                       browser_name=browser_name, want_app=True)
                return
            jarvis_say("I don't have anything to reopen, Boss.", Colors.YELLOW)
            return

        # ── STEP 2: Direct URL ────────────────────────────────────────────────
        if SystemActions.is_url(target_lower):
            url = SystemActions.normalize_url(target)
            logging.debug(f"open_app: direct URL → {url}")
            jarvis_say(f"Opening {target_lower}, Boss.", Colors.CYAN)
            SystemActions.open_url(url, browser_name)
            return

        # ── STEP 3: Known web-app name ────────────────────────────────────────
        # Only route to browser if user did NOT explicitly ask for a local app.
        if target_lower in SystemActions.WEB_APPS and not want_app:
            url = SystemActions.WEB_APPS[target_lower]
            logging.debug(f"open_app: web-app map → {url}")
            jarvis_say(f"Opening {target_lower.capitalize()}, Boss.", Colors.CYAN)
            SystemActions.open_url(url, browser_name)
            return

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
            SystemActions.open_url(url, browser_name)
            return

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
                _launch_exe(local_path)
                return

            # 5b. WINDOWS_APPS
            if target_lower in SystemActions.WINDOWS_APPS:
                win_cmd = SystemActions.WINDOWS_APPS[target_lower]
                logging.debug(f"open_app: WINDOWS_APPS → {win_cmd}")
                jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
                _launch_exe(win_cmd)
                return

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
                _launch_exe(legacy_path)
                return

            # 5d. Web-app map fallback (e.g. "open instagram app")
            if target_lower in SystemActions.WEB_APPS:
                url = SystemActions.WEB_APPS[target_lower]
                jarvis_say(f"No local install found. Opening {target.capitalize()} in browser, Boss.", Colors.CYAN)
                SystemActions.open_url(url, browser_name)
                return

            jarvis_say(f"Couldn't find '{target}' installed, Boss.", Colors.YELLOW)
            return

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
                    _open_file(file_path)
                    return
            # File with extension not found — do NOT fall through to browser
            jarvis_say(
                f"I couldn't find '{target}' on your PC, Boss. "
                f"Make sure the file exists and JARVIS has finished indexing.",
                Colors.YELLOW,
            )
            return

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
                _open_file(file_path)
                return

        # 7b. LocalAppCache
        local_path = LocalAppCache.find(target_lower)
        if local_path:
            logging.debug(f"open_app: LocalAppCache (generic) → {local_path}")
            jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
            _launch_exe(local_path)
            return

        # 7c. WINDOWS_APPS
        if target_lower in SystemActions.WINDOWS_APPS:
            win_cmd = SystemActions.WINDOWS_APPS[target_lower]
            logging.debug(f"open_app: WINDOWS_APPS (generic) → {win_cmd}")
            jarvis_say(f"Opening {target.capitalize()}, Boss.", Colors.CYAN)
            _launch_exe(win_cmd)
            return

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
            _launch_exe(legacy_path)
            return

        # 7e. Nothing found locally — do NOT auto-search browser for generic names
        jarvis_say(
            f"I couldn't find '{target}' on your PC, Boss. "
            f"Say 'open {target} in browser' if you want to search online.",
            Colors.YELLOW,
        )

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
        
        # CASE 2: APP-LEVEL INTENT (explicit "browser"/"app" keyword OR is a browser name)
        if is_app_intent or is_browser:
            return SystemActions._close_app_only(search_name, target_clean)
        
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
            closed = False
            
            def callback_explorer(hwnd, _):
                nonlocal closed
                if not win32gui.IsWindowVisible(hwnd):
                    return
                title = win32gui.GetWindowText(hwnd).lower()
                if any(x in title for x in ["file explorer", "this pc"]) or (title and "\\" in title):
                    try:
                        win32gui.ShowWindow(hwnd, 9)
                        win32gui.SetForegroundWindow(hwnd)
                        time.sleep(0.3)
                        pyautogui.hotkey("alt", "f4")
                        closed = True
                    except:
                        pass
            
            win32gui.EnumWindows(callback_explorer, None)
            
            if closed:
                return True, "File Explorer window"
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


# ============================================================
# COMMAND PARSER — Clean Intent Extraction
# ============================================================

class CommandParser:
    """Extracts clean intent from natural language commands.
    
    Handles:
      - "open whatsapp on chrome" → app=whatsapp, browser=chrome, force_browser=True
      - "play lofi on spotify" → query=lofi, platform=spotify
      - "open github.com" → app=github.com (preserves URLs)
    """
    
    BROWSERS = SUPPORTED_BROWSERS
    PLATFORMS = SUPPORTED_PLATFORMS
    
    @staticmethod
    def parse_open(command: str) -> dict:
        """Parse open/launch/start commands.

        Returns:
            {
                "app":           str,        # cleaned target (name, filename, or URL)
                "browser":       str|None,   # detected browser name
                "force_browser": bool,       # True if user said "in browser / on chrome"
                "skip_files":    bool,       # True if user explicitly wants app/website
                "want_app":      bool,       # True if user said "app" / "application"
            }
        """
        cmd = command.strip()
        cmd_lower = cmd.lower()

        # ── Step 1: Strip leading verb (preserve casing for URLs) ─────────────
        for verb in ("open", "launch", "start"):
            if cmd_lower.startswith(verb + " ") or cmd_lower == verb:
                cmd = cmd[len(verb):].strip()
                cmd_lower = cmd.lower()
                break

        # ── Step 2: Detect browser modifier ───────────────────────────────────
        browser = None
        force_browser = False
        for b in CommandParser.BROWSERS:
            for pattern in (f"on {b}", f"in {b}", f"using {b}", f"with {b}"):
                if pattern in cmd_lower:
                    browser = b
                    force_browser = True
                    cmd_lower = cmd_lower.replace(pattern, "").strip()
                    cmd = cmd.lower().replace(pattern, "").strip()
                    break
            if browser:
                break

        # Bare "in browser" / "on browser" / "online"
        if not force_browser:
            for phrase in ("in browser", "on browser", "on the web", "on web", "online"):
                if phrase in cmd_lower:
                    force_browser = True
                    cmd_lower = cmd_lower.replace(phrase, "").strip()
                    cmd = cmd[:len(cmd_lower)].strip()
                    break

        # ── Step 3: Detect explicit app/website keywords ──────────────────────
        want_app = False
        skip_files = force_browser  # browser flag already implies skip files
        for keyword in (" app", " application", " program", " software",
                        " website", " site", " web app"):
            if keyword in cmd_lower:
                want_app = True
                skip_files = True
                idx = cmd_lower.find(keyword)
                cmd_lower = (cmd_lower[:idx] + cmd_lower[idx + len(keyword):]).strip()
                cmd = (cmd[:idx] + cmd[idx + len(keyword):]).strip()
                break

        # ── Step 4: Clean trailing noise (only if not a URL) ──────────────────
        if not SystemActions.is_url(cmd_lower):
            for noise in ("locally",):
                cmd_lower = cmd_lower.replace(noise, "").strip()
            if cmd_lower.endswith(" on"):
                cmd_lower = cmd_lower[:-3].strip()

        app = cmd_lower.strip()

        return {
            "app":           app,
            "browser":       browser,
            "force_browser": force_browser,
            "skip_files":    skip_files,
            "want_app":      want_app,
        }
    
    @staticmethod
    def parse_play(command: str) -> dict:
        """Parse play commands.
        
        Returns:
            {
                "query": str,         # song/video query
                "platform": str|None, # youtube or spotify
                "browser": str|None   # detected browser
            }
        """
        cmd_lower = command.lower().strip()
        
        # Step 1: Strip "play"
        if cmd_lower.startswith("play"):
            cmd_lower = cmd_lower[4:].strip()
        
        # Step 2: Detect platform
        platform = None
        for p in CommandParser.PLATFORMS:
            if f"on {p}" in cmd_lower:
                platform = p
                cmd_lower = cmd_lower.replace(f"on {p}", "")
                break
        
        # Step 3: Detect browser
        browser = None
        for b in CommandParser.BROWSERS:
            patterns = [f"on {b}", f"in {b}", f"using {b}"]
            for pattern in patterns:
                if pattern in cmd_lower:
                    browser = b
                    cmd_lower = cmd_lower.replace(pattern, "")
                    break
            if browser:
                break
        
        query = cmd_lower.strip()
        
        return {
            "query": query,
            "platform": platform,
            "browser": browser
        }

    @staticmethod
    def parse_whatsapp(command: str) -> dict:
        """Parse WhatsApp messaging commands.

        Handles patterns like:
          "reply to hdk on whatsapp that hi i am doing good"
          "send message to mom on whatsapp that reached home"
          "whatsapp hdk that hello"
          "message hdk on whatsapp hi there"

        Returns:
            {
                "target": str,    # contact name
                "message": str,   # message text
                "valid": bool     # False if parsing failed
            }
        """
        cmd = command.strip()
        cmd_lower = cmd.lower()

        target = ""
        message = ""

        # ── Pattern 1: "reply to <name> on whatsapp that <msg>"
        #               "send message to <name> on whatsapp that <msg>"
        m = re.search(
            r'(?:reply to|send(?:\s+\w+)?\s+to|message)\s+(.+?)\s+(?:on\s+)?whatsapp\s+that\s+(.+)',
            cmd_lower
        )
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            # Recover original casing for message
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        # ── Pattern 2: "whatsapp <name> that <msg>"
        m = re.search(r'whatsapp\s+(.+?)\s+that\s+(.+)', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        # ── Pattern 3: "reply to <name> that <msg>"  (whatsapp implied)
        m = re.search(r'reply to\s+(.+?)\s+that\s+(.+)', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        return {"target": "", "message": "", "valid": False}


# ==============================================================================
# WHATSAPP MESSENGER — Web-based reliable messaging via WhatsApp Web
# ==============================================================================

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
        jarvis_say(f"Opening WhatsApp Web for {target.title()}, Boss.", Colors.CYAN)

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
                    jarvis_say("Loading WhatsApp Web...", Colors.YELLOW)
                    time.sleep(WhatsAppMessenger.T_PAGE_LOAD)
                else:
                    time.sleep(1.0)  # let the tab settle after switching
        else:
            # Chrome not open at all — launch fresh
            SystemActions.open_url(WhatsAppMessenger.WHATSAPP_URL, browser_name="chrome")
            jarvis_say("Waiting for WhatsApp Web to load...", Colors.YELLOW)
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
                jarvis_say(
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
        jarvis_say(f"Message sent to {target.title()}, Boss.", Colors.GREEN)
        JarvisLogger.log_action({
            "intent": "whatsapp_send",
            "target": target,
            "message_length": len(message),
            "header_verified": bool(header),
            "success": True
        })
        return True, f"Message sent to {target.title()}."



class MediaController:
    """Universal media control system using Windows Media Transport API.

    Pause/resume use winsdk GlobalSystemMediaTransportControlsSessionManager
    to read the real OS-level playback state — works for browsers, Spotify,
    VLC, and any modern Windows media app without window-focus tricks.

    Next/previous/skip still use the platform-specific keyboard path because
    the transport API does not expose reliable skip support across all apps.
    """

    # Platform-specific control mappings (used for next/previous/skip only)
    CONTROLS = {
        "youtube": {
            "next":     "shift+n",
            "previous": "shift+p",
            "forward":  "l",
            "backward": "j",
        },
        "spotify": {
            "next":     "nexttrack",
            "previous": "prevtrack",
        },
        "vlc": {
            "next":     "n",
            "previous": "p",
        },
        "general": {
            "next":     "nexttrack",
            "previous": "prevtrack",
        },
    }

    # Track last active media source (for next/previous fallback)
    _last_media_type = None
    _last_media_hwnd = None

    # ── winsdk helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _run_async(coro):
        """Run an async coroutine synchronously from a sync context."""
        import asyncio
        try:
            # Python 3.10+: always create a fresh event loop to avoid
            # 'no current event loop' or 'loop is closed' errors.
            return asyncio.run(coro)
        except RuntimeError:
            # Already inside a running loop (e.g. winsdk asyncio thread)
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, coro)
                return future.result(timeout=3)

    @staticmethod
    async def _get_session():
        """Return the current GlobalSystemMediaTransportControls session, or None."""
        try:
            from winsdk.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager,
            )
            sessions = await MediaManager.request_async()
            return sessions.get_current_session()
        except Exception as e:
            logging.debug(f"MediaController._get_session: {e}")
            return None

    @staticmethod
    async def _get_playback_status() -> str:
        """
        Return 'playing', 'paused', or 'nothing' using the OS transport API.

        Playback status values:
          0 = Closed  1 = Opened  2 = Changing
          3 = Stopped  4 = Playing  5 = Paused
        """
        session = await MediaController._get_session()
        if session is None:
            return "nothing"
        try:
            status = session.get_playback_info().playback_status
            if status == 4:
                return "playing"
            elif status == 5:
                return "paused"
            else:
                return "nothing"
        except Exception as e:
            logging.debug(f"MediaController._get_playback_status: {e}")
            return "nothing"

    @staticmethod
    async def _pause_async() -> Tuple[bool, str]:
        """Pause via OS transport API with pyautogui playpause fallback."""
        session = await MediaController._get_session()
        if session is None:
            # No winsdk session — send playpause key directly and trust it works
            pyautogui.press("playpause")
            return True, "paused"
        status = await MediaController._get_playback_status()
        if status == "paused":
            return False, "Media is already paused"
        # Send the universal play/pause media key
        pyautogui.press("playpause")
        return True, "paused"

    @staticmethod
    async def _resume_async() -> Tuple[bool, str]:
        """Resume via OS transport API with pyautogui playpause fallback."""
        session = await MediaController._get_session()
        if session is None:
            # No winsdk session — send playpause key directly and trust it works
            pyautogui.press("playpause")
            return True, "resumed"
        status = await MediaController._get_playback_status()
        if status == "playing":
            return False, "Media is already playing"
        # Send the universal play/pause media key
        pyautogui.press("playpause")
        return True, "resumed"

    # ── Window detection (kept for next/previous) ─────────────────────────────

    @classmethod
    def detect_active_media(cls) -> Tuple[bool, Optional[int], str]:
        """Detect currently active media source window."""
        found, hwnd, media_type = SystemActions.find_media_window()
        if found:
            cls._last_media_type = media_type
            cls._last_media_hwnd = hwnd
        return found, hwnd, media_type

    @classmethod
    def get_last_media(cls) -> Tuple[Optional[str], Optional[int]]:
        """Get last known media source."""
        return cls._last_media_type, cls._last_media_hwnd

    # ── Public entry point ────────────────────────────────────────────────────

    @classmethod
    def execute_control(cls, action: str, memory: "JarvisMemory" = None) -> Tuple[bool, str]:
        """
        Execute a media control action.

        pause / resume / play  → winsdk OS transport API (real playback state)
        next / previous / skip → platform-specific keyboard path (unchanged)
        """
        action = action.lower().strip()

        # Normalise aliases
        if action in ("skip", "forward"):
            action = "next"
        elif action in ("prev", "back", "backward"):
            action = "previous"
        elif action == "resume":
            action = "play"

        # ── pause ─────────────────────────────────────────────────────────────
        if action == "pause":
            try:
                success, msg = cls._run_async(cls._pause_async())
                if success and memory:
                    memory.is_playing = False
                    memory.save_memory()
                return success, msg
            except Exception as e:
                logging.debug(f"MediaController pause error: {e}")
                return False, f"Pause failed: {e}"

        # ── play / resume ─────────────────────────────────────────────────────
        if action == "play":
            try:
                success, msg = cls._run_async(cls._resume_async())
                if success and memory:
                    memory.is_playing = True
                    memory.save_memory()
                return success, msg
            except Exception as e:
                logging.debug(f"MediaController resume error: {e}")
                return False, f"Resume failed: {e}"

        # ── next / previous — keyboard path ───────────────────────────────────
        found, hwnd, media_type = cls.detect_active_media()
        if not found:
            media_type, hwnd = cls.get_last_media()
            found = bool(media_type)

        if not found or not media_type:
            return False, "No active media detected"

        controls = cls.CONTROLS.get(media_type, cls.CONTROLS["general"])
        key = controls.get(action)
        if not key:
            return False, f"Action '{action}' not supported for {media_type}"

        success = cls._send_control(hwnd, media_type, key, action)
        if success and memory:
            memory.is_playing = True
            memory.save_memory()
        return (True, f"{action.capitalize()} executed") if success else (False, f"Failed to execute {action}")

    @classmethod
    def _send_control(cls, hwnd: Optional[int], media_type: str, key: str, action: str) -> bool:
        """Send a keyboard control to the media window (next/previous only)."""
        try:
            if media_type in ("youtube", "netflix"):
                if not hwnd:
                    return False
                win32gui.ShowWindow(hwnd, 9)
                win32gui.SetForegroundWindow(hwnd)
                time.sleep(0.6)
                if "+" in key:
                    pyautogui.hotkey(*key.split("+"))
                else:
                    pyautogui.press(key)
                time.sleep(0.4)
                return True
            else:
                if key in ("nexttrack", "prevtrack"):
                    pyautogui.press(key)
                    time.sleep(0.4)
                    return True
                if hwnd:
                    win32gui.ShowWindow(hwnd, 9)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.6)
                    pyautogui.press(key)
                    time.sleep(0.4)
                    return True
                return False
        except Exception as e:
            logging.error(f"MediaController._send_control failed: {e}")
            return False


# ==============================================================================
# SCREENSHOT HELPER
# ==============================================================================

def _take_screenshot(command: str = "screenshot"):
    """Capture the full screen, excluding the JARVIS HUD overlay.

    Sequence (atomic — HUD is always restored even on failure):
      1. Hide HUD via withdraw()
      2. Force Tk event loop to process the withdraw (update_idletasks)
      3. Sleep 0.15 s — let the compositor remove the window from the frame buffer
      4. Capture with pyautogui.screenshot()
      5. Restore HUD via deiconify()
      6. Save to screenshots/screenshot_YYYY-MM-DD_HH-MM-SS.png
      7. Speak confirmation

    Does NOT steal focus from the active application.
    """
    import os as _os

    # ── 1. Hide HUD ───────────────────────────────────────────────────────────
    hud_hidden = False
    try:
        if shared_hud.root:
            shared_hud.root.withdraw()
            # Force Tk to process the withdraw before we sleep
            try:
                shared_hud.root.update_idletasks()
            except Exception:
                pass
            hud_hidden = True
    except Exception as e:
        logging.debug(f"screenshot: HUD hide failed: {e}")

    # ── 2. Wait for compositor to remove the window ───────────────────────────
    time.sleep(0.15)

    # ── 3. Capture ────────────────────────────────────────────────────────────
    screenshot = None
    error_msg  = None
    try:
        screenshot = pyautogui.screenshot()
    except Exception as e:
        error_msg = str(e)
        logging.debug(f"screenshot: capture failed: {e}")

    # ── 4. Restore HUD immediately (always, even on failure) ──────────────────
    if hud_hidden:
        try:
            shared_hud.root.deiconify()
        except Exception as e:
            logging.debug(f"screenshot: HUD restore failed: {e}")

    # ── 5. Handle failure ─────────────────────────────────────────────────────
    if screenshot is None:
        jarvis_say("Screenshot capture failed, Boss.", Colors.RED)
        JarvisLogger.log_action({
            "command": command,
            "intent": "screenshot",
            "success": False,
            "error": error_msg,
        })
        return

    # ── 6. Save ───────────────────────────────────────────────────────────────
    save_dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "screenshots")
    _os.makedirs(save_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename  = f"screenshot_{timestamp}.png"
    filepath  = _os.path.join(save_dir, filename)

    try:
        screenshot.save(filepath)
    except Exception as e:
        jarvis_say("Screenshot captured but could not be saved, Boss.", Colors.RED)
        logging.debug(f"screenshot: save failed: {e}")
        JarvisLogger.log_action({
            "command": command,
            "intent": "screenshot",
            "success": False,
            "error": f"save failed: {e}",
        })
        return

    # ── 7. Confirm ────────────────────────────────────────────────────────────
    jarvis_say(f"Screenshot captured, Boss. Saved as {filename}.", Colors.GREEN)
    logging.debug(f"screenshot: saved to {filepath}")

    JarvisLogger.log_action({
        "command": command,
        "intent": "screenshot",
        "success": True,
        "file": filepath,
    })


class ActionExecutor:
    """# UPDATED: Maps structured AI data or raw commands to system actions."""
    
    COMMAND_MAP = {
        "YouTube": {"play": "space", "pause": "space", "next": "l", "previous": "j"},
        "Spotify": {"play": "playpause", "pause": "playpause", "next": "nexttrack"},
        "General": {"play": "playpause", "pause": "playpause", "next": "nexttrack"}
    }
    
    # Shared keywords for UI highlighting
    MANUAL_KEYWORDS = ("play", "open", "launch", "start", "pause", "skip", "resume", "previous", "next", "go to", "close", "mute", "unmute", "silence", "volume", "increase volume", "decrease volume", "set routine", "activate", "list routines", "delete routine", "remove routine", "remove", "update", "add", "schedule", "delete scheduled", "list scheduled", "voice", "hi", "hello", "hey", "greetings", "reply", "send message", "whatsapp", "screenshot", "take screenshot", "capture screen")

    # # NEW: Central Response Map
    COMMAND_FEEDBACK = {
        "play": "Playing {song}, Boss.",
        "pause": "Pausing playback, Boss.",
        "resume": "Resuming playback, Boss.",
        "next": "Skipping to next track, Boss.",
        "previous": "Going back to previous track, Boss.",
        "open": "Opening {app}, Boss.",
        "focus": "Switching to {app}, Boss.",
        "close": "Closing {app}, Boss.",           # # NEW
        "close_this": "Closing current application, Boss."  # # NEW
    }

    @staticmethod
    def execute_manual(context_name: str, command: str, memory: JarvisMemory = None):
        """# UPDATED: Instant manual execution bypassing AI with Memory integration."""
        cmd_lower = command.lower().strip()
        
        # Helper to find browser in text
        def find_browser(text):
            for b in SystemActions.BROWSERS:
                if b in text: return b
            return None

        # # NEW: Manual "Open it again"
        if "open it again" in cmd_lower:
            if memory and memory.last_app:
                logging.debug(f"Re-opening previous app: {memory.last_app}")
                SystemActions.open_app(memory.last_app)
            else:
                jarvis_say("No previous app found in memory.", Colors.RED)
            return

        # # NEW: WhatsApp Messaging
        # Triggers on: "reply to X on whatsapp that ...", "send message to X on whatsapp that ...",
        #              "whatsapp X that ...", "reply to X that ..."
        # IMPORTANT: "open whatsapp" / "open whatsapp app" must NOT match here —
        # those are open commands and must fall through to the open handler below.
        is_whatsapp_cmd = (
            (cmd_lower.startswith("reply to") and "that" in cmd_lower) or
            (cmd_lower.startswith("send") and "whatsapp" in cmd_lower and "that" in cmd_lower) or
            (cmd_lower.startswith("whatsapp") and "that" in cmd_lower)
        )
        if is_whatsapp_cmd:
            parsed = CommandParser.parse_whatsapp(command)
            if not parsed["valid"]:
                jarvis_say(
                    "Couldn't parse that. Try: 'reply to [name] on whatsapp that [message]', Boss.",
                    Colors.YELLOW
                )
                return
            target  = parsed["target"]
            message = parsed["message"]
            success, feedback = WhatsAppMessenger.send(target, message)
            if not success:
                jarvis_say(f"I couldn't confirm the contact — {feedback}", Colors.RED)
            return

        # # NEW: Voice Control — Mute/Unmute JARVIS voice
        if cmd_lower in ("mute", "mute voice", "silence", "shut up", "be quiet"):
            mute_voice()
            print(f"JARVIS: {Colors.YELLOW}Voice muted, Boss.{Colors.END}")
            logging.debug("Voice output muted")
            return
        
        if cmd_lower in ("unmute", "unmute voice", "speak", "talk", "voice on"):
            unmute_voice()
            jarvis_say("Voice restored, Boss.", Colors.GREEN)
            logging.debug("Voice output unmuted")
            return

        # # NEW: System Audio Mute/Unmute
        if cmd_lower in ("mute audio", "mute system", "mute sound", "mute volume"):
            success = SystemActions.mute_volume()
            if success:
                jarvis_say("System audio muted, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "mute_audio", "success": True})
            else:
                jarvis_say("Could not mute audio, Boss.", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "mute_audio", "success": False})
            return

        if cmd_lower in ("unmute audio", "unmute system", "unmute sound", "unmute volume"):
            success = SystemActions.unmute_volume()
            if success:
                jarvis_say("System audio unmuted, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "unmute_audio", "success": True})
            else:
                jarvis_say("Could not unmute audio, Boss.", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "unmute_audio", "success": False})
            return

        # # NEW: Volume Control — Increase/Decrease
        if cmd_lower.startswith(("increase volume", "volume up", "raise volume")):
            percent = _extract_percent(cmd_lower)
            success, new_level, message = SystemActions.increase_volume(percent)
            if success:
                level_str = f" — now at {new_level}%" if new_level >= 0 else ""
                jarvis_say(f"Volume increased{level_str}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "increase_volume", "percent": percent, "new_level": new_level, "success": True})
            else:
                jarvis_say(f"Could not increase volume, Boss. {message}", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "increase_volume", "success": False, "error": message})
            return

        if cmd_lower.startswith(("decrease volume", "volume down", "lower volume", "reduce volume")):
            percent = _extract_percent(cmd_lower)
            success, new_level, message = SystemActions.decrease_volume(percent)
            if success:
                level_str = f" — now at {new_level}%" if new_level >= 0 else ""
                jarvis_say(f"Volume decreased{level_str}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "decrease_volume", "percent": percent, "new_level": new_level, "success": True})
            else:
                jarvis_say(f"Could not decrease volume, Boss. {message}", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "decrease_volume", "success": False, "error": message})
            return

        if cmd_lower.startswith(("set volume", "volume")):
            level = _extract_percent(cmd_lower, default=0)
            if level:
                success = SystemActions.set_volume(level)
                if success:
                    jarvis_say(f"Volume set to {level}%, Boss.", Colors.GREEN)
                    JarvisLogger.log_action({"command": command, "intent": "set_volume", "level": level, "success": True})
                else:
                    jarvis_say("Could not set volume, Boss.", Colors.RED)
                    JarvisLogger.log_action({"command": command, "intent": "set_volume", "success": False})
            else:
                # "volume" alone — report current level
                current = SystemActions.get_current_volume()
                if current >= 0:
                    jarvis_say(f"Current volume is {current}%, Boss.", Colors.CYAN)
                else:
                    jarvis_say("Please specify a volume level, Boss. Example: set volume 50", Colors.YELLOW)
            return

        # # UPDATED: Manual "Close" — intent-aware close system
        if cmd_lower.startswith("close"):
            raw_target = cmd_lower.replace("close", "", 1).strip()
            app_name = raw_target

            # Handle "close tab" / "close this tab" / "close current tab"
            if raw_target in ("tab", "this tab", "current tab"):
                jarvis_say("Closing current tab, Boss.", Colors.CYAN)
                pyautogui.hotkey('ctrl', 'w')
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_tab",
                    "target": "current",
                    "success": True
                })
                return

            if app_name:
                # Check if it's a known web app (Instagram, Snapchat, WhatsApp, etc.)
                web_app_names = list(WEB_APPS.keys())
                is_web_app = any(w in app_name for w in web_app_names)

                if is_web_app:
                    # Use tab-cycling close for browser-based apps
                    if close_web_app(app_name):
                        jarvis_say(f"Closed {app_name} tab, Boss.", Colors.GREEN)
                        JarvisLogger.log_action({
                            "command": command,
                            "intent": "close_tab",
                            "target": app_name,
                            "success": True
                        })
                    else:
                        jarvis_say(f"{app_name.capitalize()} tab not found, Boss.", Colors.YELLOW)
                        JarvisLogger.log_action({
                            "command": command,
                            "intent": "close_tab",
                            "target": app_name,
                            "success": False
                        })
                    return

                # For native apps / other targets — use intent-aware close
                success, result = SystemActions.close_app(app_name)
                if success:
                    jarvis_say(f"Closed {app_name}, Boss.", Colors.GREEN)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_app",
                        "target": app_name,
                        "result": result,
                        "success": True
                    })
                else:
                    jarvis_say(f"Could not close {app_name}, Boss.", Colors.RED)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_app",
                        "target": app_name,
                        "success": False,
                        "error": result
                    })
                return

            # If no target specified, close current window
            feedback = "Closing current window, Boss."
            jarvis_say(feedback, Colors.CYAN)
            
            success, result = SystemActions.close_app(None)
            
            if success:
                logging.debug(f"Closed: {result}")
                if memory:
                    memory.last_app = ""
                    memory.save_memory()
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_app",
                    "target": raw_target,
                    "result": result,
                    "success": True
                })
            else:
                jarvis_say(f"Could not close — {result}", Colors.RED)
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_app",
                    "target": raw_target,
                    "success": False,
                    "error": result
                })
            return

        # A. Manual "Open/Launch"
        if cmd_lower.startswith(("open", "launch", "start")):
            parsed      = CommandParser.parse_open(command)
            target      = parsed["app"]
            browser     = parsed["browser"]
            is_browser  = parsed["force_browser"]
            skip_files  = parsed["skip_files"]
            want_app    = parsed["want_app"]

            logging.debug(f"CommandParser: {parsed}")

            # ── Route through LauncherOrchestrator ────────────────────────────
            try:
                from modules.launcher import LauncherOrchestrator
                result = LauncherOrchestrator.launch(
                    raw_command  = command,
                    target       = target,
                    force_browser= is_browser,
                    browser_name = browser,
                    skip_files   = skip_files,
                    want_app     = want_app,
                    memory       = memory,
                )
                # open_app already called jarvis_say; only speak if there's extra feedback
                if result.get("feedback"):
                    jarvis_say(result["feedback"], Colors.CYAN)

                # HUD state
                try:
                    if result["success"]:
                        shared_hud.mark_success()
                    else:
                        shared_hud.mark_error()
                except Exception:
                    pass

            except Exception as e:
                logging.warning(f"LauncherOrchestrator failed, falling back: {e}")
                SystemActions.open_app(target, force_browser=is_browser,
                                       browser_name=browser, skip_files=skip_files,
                                       want_app=want_app)
                if memory:
                    memory.last_app = target
                    memory.save_memory()

            # Track usage
            if memory:
                if browser:
                    BehaviorTracker.track_browser(memory, browser)
                if not SystemActions.is_url(target):
                    BehaviorTracker.track_app(memory, target)
                memory.save_memory()

            JarvisLogger.log_action({
                "command": command, "intent": "open_app",
                "success": True, "app": target, "browser": browser,
            })

            # Update action context session state
            if SystemActions.is_url(target.lower()):
                action_ctx.update_ctx(last_opened_url=target, active_app=target)
            else:
                action_ctx.update_ctx(active_app=target)

            # Companion app suggestion
            try:
                companions = persistent_memory.suggest_companion_apps(target)
                if companions:
                    jarvis_say(f"You usually open {companions[0]} alongside {target}, Boss.", Colors.MAGENTA)
            except Exception:
                pass

            return

        # B. Manual "Go To" (Focus window)
        if cmd_lower.startswith("go to"):
            target = cmd_lower.replace("go to", "").strip()
            
            # # UPDATED: Feedback before execution
            feedback = ActionExecutor.COMMAND_FEEDBACK["focus"].format(app=target.capitalize()) if target else "Switching to your request, Boss."
            jarvis_say(feedback, Colors.CYAN)
            
            success = SystemActions.focus_app(target)
            if not success:
                # If app not running, fall back to opening it
                SystemActions.open_app(target)
                success = True
            
            if memory:
                memory.last_app = target
                memory.save_memory()

            # # NEW: Log the action
            JarvisLogger.log_action({
                "command": command,
                "intent": "focus_app",
                "success": success,
                "app": target
            })
            return

        # C. Manual "Play"
        if cmd_lower.startswith("play"):
            # # NEW: Use CommandParser for clean extraction
            parsed = CommandParser.parse_play(command)
            song_query = parsed["query"]
            platform = parsed["platform"] or (memory.last_platform if memory else "youtube")
            browser = parsed["browser"]
            
            if not browser:
                # Use resolve_browser: play_song → brave, else → chrome
                browser = resolve_browser("play_song", {"browser": parsed["browser"] or ""})
                if browser not in SystemActions.BROWSERS:
                    browser = memory.last_browser if memory else "brave"

            # # NEW: Track song and generate contextual response (behavior tracking)
            song_name = song_query.strip()
            if memory:
                BehaviorTracker.track_song(memory, song_name)
                feedback = BehaviorTracker.music_response(memory, song_name)
            else:
                feedback = f"Playing '{song_name.capitalize()}', Boss."
            
            jarvis_say(feedback, Colors.CYAN)

            MediaSearcher.play_song(song_query.strip(), platform=platform, browser_exec=browser)
            
            if memory: 
                memory.last_song = song_query.strip()
                memory.last_platform = platform
                memory.last_browser = browser if browser else memory.last_browser
                memory.save_memory()

            # Update action context so "play it" / "play that" works
            action_ctx.update_ctx(active_media=song_query.strip())

            # # NEW: Log the action
            JarvisLogger.log_action({
                "command": command,
                "intent": "play_song",
                "success": True,
                "song": song_query.strip(),
                "platform": platform,
                "browser": browser
            })
            return

        # # NEW: Media Playback Controls — State-Aware Context-Intelligent System
        playback_actions = ["pause", "resume", "play", "skip", "next", "previous", "prev"]
        
        for action in playback_actions:
            if cmd_lower.startswith(action):
                # Execute control using MediaController
                success, message = MediaController.execute_control(action, memory=memory)
                
                if success:
                    feedback_map = {
                        "pause": "Pausing playback, Boss.",
                        "resume": "Resuming playback, Boss.",
                        "play": "Resuming playback, Boss.",
                        "skip": "Skipping to next track, Boss.",
                        "next": "Skipping to next track, Boss.",
                        "previous": "Going back to previous track, Boss.",
                        "prev": "Going back to previous track, Boss."
                    }
                    jarvis_say(feedback_map.get(action, f"{action.capitalize()} executed, Boss."), Colors.GREEN)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "media_control",
                        "action": action,
                        "success": True
                    })
                    # Wait for the skip/action to fully process before minimizing
                    time.sleep(0.8)
                    # Minimize the media window so it plays in the background
                    MediaSearcher._minimize_media_window()
                else:
                    if "already" in message.lower():
                        jarvis_say(message, Colors.YELLOW)
                    elif "no active media" in message.lower():
                        jarvis_say("No active media detected, Boss.", Colors.YELLOW)
                    else:
                        jarvis_say(f"Could not {action}: {message}", Colors.RED)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "media_control",
                        "action": action,
                        "success": False,
                        "error": message
                    })
                
                return

        # Screenshot — manual keyword detection
        _SCREENSHOT_TRIGGERS = (
            "take screenshot", "take a screenshot", "capture screen",
            "screenshot this", "screenshot", "capture screenshot",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _SCREENSHOT_TRIGGERS):
            _take_screenshot(command)
            return


    @staticmethod
    def execute(context_name: str, command: str, ai_data: Dict = None, memory: JarvisMemory = None):
        
        # Scenario A: Use AI Structured Data
        if ai_data and ai_data.get("type") == "command":
            intent = ai_data.get("intent")
            entities = ai_data.get("entities", {})
            
            if intent == "open_app":
                app      = entities.get("app")
                platform = entities.get("platform", "")
                browser  = entities.get("browser", "")

                # Resolve browser: entity may come as "browser" or "platform"
                # e.g. "open youtube in brave" → browser="brave" or platform="brave"
                resolved_browser = None
                for candidate in (browser, platform):
                    c = str(candidate).lower().strip()
                    if c in SystemActions.BROWSERS:
                        resolved_browser = c
                        break

                if app:
                    try:
                        from modules.launcher import LauncherOrchestrator
                        # force_browser=True when a browser was explicitly named
                        result = LauncherOrchestrator.launch(
                            raw_command  = command,
                            target       = app,
                            force_browser= bool(resolved_browser),
                            browser_name = resolved_browser,
                            skip_files   = True,
                            want_app     = True,
                            memory       = memory,
                        )
                        if result.get("feedback"):
                            jarvis_say(result["feedback"], Colors.CYAN)
                    except Exception as e:
                        logging.warning(f"LauncherOrchestrator in execute() failed: {e}")
                        SystemActions.open_app(app, browser_name=resolved_browser or platform or None,
                                               want_app=True)
                    if memory:
                        memory.last_app = app
                        memory.save_memory()
                    return
            
            if intent == "play_song":
                song = entities.get("song")
                platform = str(entities.get("platform", "")).lower()
                browser = str(entities.get("browser", "")).lower()
                
                def detect_browser(text):
                    text = text.lower()
                    for b in SystemActions.BROWSERS:
                        if b in text: return b
                    return None

                detected_browser = detect_browser(platform) or detect_browser(browser) or detect_browser(command)

                if detected_browser:
                    browser = detected_browser
                    if detected_browser in platform: platform = "youtube"
                
                # Final defaults from memory
                if not platform or platform not in ["youtube", "spotify"]:
                    platform = memory.last_platform if memory else "youtube"
                
                # Use resolve_browser: play_song always uses brave unless explicitly overridden
                browser = resolve_browser("play_song", {"browser": browser if browser in SystemActions.BROWSERS else ""})

                if song:
                    # # UPDATED: Feedback before execution
                    song_name = song.capitalize()
                    feedback = ActionExecutor.COMMAND_FEEDBACK["play"].format(song=song_name)
                    jarvis_say(feedback, Colors.CYAN)

                    MediaSearcher.play_song(song, platform=platform, browser_exec=browser)
                    if memory: 
                        memory.last_song = song
                        memory.last_platform = platform
                        memory.last_browser = browser if browser else memory.last_browser
                        memory.save_memory()
                    
                    # # NEW: Log the AI action
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "play_song",
                        "success": True,
                        "song": song,
                        "platform": platform,
                        "browser": browser
                    })
                    return

            if intent == "get_system_info":
                info_type = entities.get("info_type", "all")
                response = SystemActions.get_time_info(info_type)
                jarvis_say(response)
                return

            if intent == "get_weather":
                location = entities.get("location") or "Ahmedabad"
                response = SystemActions.get_weather_info(location)
                jarvis_say(response)
                return

            if intent == "translate":
                text   = entities.get("text", "").strip()
                target = (entities.get("target_language", "") or "").strip()

                # ── Sanitization layer ────────────────────────────────────────
                # Always run the deterministic sanitizer on the original command.
                # It is more reliable than AI entity extraction for:
                #   - Romanized / multilingual text (Punjabi, Hindi, etc.)
                #   - Long phrases where AI includes "to <lang>" inside text
                #   - Missing target_language entity
                san_text, san_target = TranslationEngine.sanitize_translation_input(command)

                # Prefer sanitized values when:
                #   a) AI gave no text at all, OR
                #   b) AI text still contains a language separator ("to hindi", "into english")
                #   c) AI gave no target language
                _sep_pattern = re.compile(
                    r'\s+(to|into|in)\s+[a-zA-Z\-]+\s*$', re.IGNORECASE
                )
                if not text or _sep_pattern.search(text) or not target:
                    text   = san_text
                    target = san_target or "english"

                # Final guard
                target = target or "english"

                if not text:
                    jarvis_say("What exactly do you want me to translate, Boss?", Colors.RED)
                    return

                translated, detected = TranslationEngine.translate(text, target)

                # ── Unchanged-result retry ────────────────────────────────────
                # Google Translate sometimes returns the input unchanged when
                # it cannot detect the source language on the first attempt.
                # Retry once with explicit source-language hint (auto stays auto,
                # but a second call often succeeds after the first warms the cache).
                if translated.strip().lower() == text.strip().lower():
                    translated2, detected2 = TranslationEngine.translate(text, target)
                    if translated2.strip().lower() != text.strip().lower():
                        translated, detected = translated2, detected2

                # Check if translation itself is an error message
                if translated in ("Translation failed, Boss.", "Translation system is currently unavailable, Boss."):
                    jarvis_say(translated, Colors.RED)
                    return

                target_display = target.capitalize()
                jarvis_say(f'"{text}" in {target_display} is "{translated}"', Colors.GREEN)

                JarvisLogger.log_action({
                    "command": command,
                    "intent": "translate",
                    "text": text,
                    "target": target,
                    "detected_lang": detected,
                    "success": True,
                })
                return

            if intent == "analyze_data":
                file = entities.get("file", "").strip()

                if not file:
                    jarvis_say("Please specify a file to analyze, Boss. Example: analyze sales.csv", Colors.RED)
                    return

                # ── Path resolution (widest-first search) ─────────────────
                resolved = None

                # 1. Absolute path or already exists as-is
                if os.path.isabs(file) and os.path.exists(file):
                    resolved = file

                # 2. Exists relative to current working directory
                if not resolved:
                    cwd_path = os.path.join(os.getcwd(), file)
                    if os.path.exists(cwd_path):
                        resolved = cwd_path

                # 3. Exists in the JARVIS script directory
                if not resolved:
                    script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file)
                    if os.path.exists(script_path):
                        resolved = script_path

                # 4. Use FileOpener to search the whole system (Desktop,
                #    Documents, Downloads, drives, etc.)
                if not resolved:
                    result = FileOpener.find(file)
                    if result:
                        candidate, _ = result
                        # Only accept data files, not folders
                        if os.path.isfile(candidate):
                            resolved = candidate

                # 5. Manual scan of common user directories as last resort
                if not resolved:
                    search_dirs = [
                        os.path.expandvars(r"%USERPROFILE%\Desktop"),
                        os.path.expandvars(r"%USERPROFILE%\Documents"),
                        os.path.expandvars(r"%USERPROFILE%\Downloads"),
                        os.path.expandvars(r"%USERPROFILE%"),
                    ]
                    for base in search_dirs:
                        candidate = os.path.join(base, file)
                        if os.path.exists(candidate):
                            resolved = candidate
                            break

                if not resolved:
                    jarvis_say(
                        f"Could not find '{file}' anywhere on your system, Boss. "
                        f"Try providing the full path.",
                        Colors.RED
                    )
                    JarvisLogger.log_action({"command": command, "intent": "analyze_data",
                                             "file": file, "success": False,
                                             "error": "file not found"})
                    return

                file = resolved
                df, error = DataAnalyzer.load_file(file)

                if error:
                    jarvis_say(error, Colors.RED)
                    JarvisLogger.log_action({"command": command, "intent": "analyze_data",
                                             "file": file, "success": False, "error": error})
                    return

                # ── Insights ──────────────────────────────────────────────
                insights, numeric_cols = DataAnalyzer.analyze(df)
                for line in insights:
                    jarvis_say(line, Colors.GREEN)

                # ── Chart ─────────────────────────────────────────────────
                chart_path = os.path.join(os.path.dirname(file), "chart.png")
                chart = DataAnalyzer.generate_chart(df, numeric_cols, filename=chart_path)
                if chart:
                    jarvis_say(f"Chart saved: {chart}", Colors.CYAN)
                    try:
                        os.startfile(chart)   # auto-open on Windows
                    except Exception:
                        pass
                else:
                    jarvis_say("No numeric data available for chart generation.", Colors.YELLOW)

                # ── Prediction ────────────────────────────────────────────
                prediction = DataAnalyzer.predict(df, numeric_cols)
                if prediction is not None:
                    col_name = numeric_cols[0] if numeric_cols else "value"
                    jarvis_say(f"Predicted next {col_name}: {prediction}", Colors.YELLOW)

                JarvisLogger.log_action({
                    "command": command,
                    "intent": "analyze_data",
                    "file": file,
                    "rows": df.shape[0],
                    "cols": df.shape[1],
                    "success": True,
                })
                return

            if intent == "screenshot":
                _take_screenshot(command)
                return

        # Scenario B: Rule-based Fallback (Legacy Logic)
        cmd_lower = command.lower().strip()
        
        # Rule-based "Open" (Handles 'open', 'opened', 'launch', etc)
        if any(kw in cmd_lower for kw in ["open", "opened", "launch", "start"]):
            # Detect modifiers
            is_browser = any(kw in cmd_lower for kw in ["browser", "web", "online"])
            
            # Extract target name (naive approach for fallback)
            words = cmd_lower.split()
            try:
                # Find index of the command verb
                verb_idx = next(i for i, w in enumerate(words) if w in ["open", "opened", "launch", "start"])
                target_words = words[verb_idx+1:]
                # Remove modifiers from target
                target = " ".join([w for w in target_words if w not in ["in", "on", "browser", "web", "online", "locally", "local"]]).strip()
                
                # # UPDATED: Feedback before execution
                feedback = ActionExecutor.COMMAND_FEEDBACK["open"].format(app=target.capitalize()) if target else "Opening your request, Boss."
                jarvis_say(feedback, Colors.CYAN)
                
                SystemActions.open_app(target, force_browser=is_browser)
                return
            except: pass
            
        # Rule-based "Play"
        if cmd_lower.startswith("play ") and len(cmd_lower.split()) > 1:
            song_query = cmd_lower.replace("play ", "")
            platform = "youtube"
            # Basic platform extraction for fallback
            if " on spotify" in song_query:
                platform = "spotify"
                song_query = song_query.replace(" on spotify", "")
            
            # # UPDATED: Feedback before execution
            song_name = song_query.strip().capitalize()
            feedback = ActionExecutor.COMMAND_FEEDBACK["play"].format(song=song_name) if song_name else "Playing your request, Boss."
            jarvis_say(feedback, Colors.CYAN)
            
            MediaSearcher.play_song(song_query.strip(), platform=platform)
            return

        # Keyboard shortcuts
        app_map = ActionExecutor.COMMAND_MAP.get(context_name, ActionExecutor.COMMAND_MAP["General"])
        keys = app_map.get(cmd_lower) or ActionExecutor.COMMAND_MAP["General"].get(cmd_lower)
        if keys:
            if isinstance(keys, list): pyautogui.hotkey(*keys)
            else: pyautogui.press(keys)
            return

        # Scenario C: No command found
        jarvis_say(ChatManager.get_response(command, context_name))





# # NEW: Routine Engine — define and execute multi-step command sequences
class RoutineEngine:
    """Manages named routines: create, persist, and execute multi-step command sequences.
    
    Implements proper CRUD operations with:
    - Structured storage (not raw strings)
    - Fuzzy matching for commands
    - Unique routine names (normalized)
    - Proper update vs create distinction
    """

    ROUTINES_FILE = "logs/routines.json"

    def __init__(self):
        self.routines: Dict[str, dict] = {}  # Changed to dict for structured storage
        self._load()

    # ==========================================================================
    # PERSISTENCE LAYER
    # ==========================================================================

    def _load(self):
        """Load routines from disk. Silently starts fresh if file is missing/corrupt."""
        if os.path.exists(self.ROUTINES_FILE):
            try:
                with open(self.ROUTINES_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    
                    # Migrate old format (list) to new format (dict with metadata)
                    self.routines = {}
                    for name, content in data.items():
                        if isinstance(content, list):
                            # Old format: just steps
                            self.routines[name] = {
                                "name": name,
                                "display_name": name.replace("_", " ").title(),
                                "steps": content,
                                "created": datetime.now().isoformat(),
                                "modified": datetime.now().isoformat()
                            }
                        else:
                            # New format: structured dict
                            # Ensure display_name exists
                            if "display_name" not in content:
                                content["display_name"] = content.get("name", name).replace("_", " ").title()
                            self.routines[name] = content
                    
                logging.debug(f"RoutineEngine: loaded {len(self.routines)} routine(s).")
            except Exception as e:
                logging.warning(f"RoutineEngine: could not load routines — {e}. Starting fresh.")
                self.routines = {}
        else:
            self.routines = {}

    def _save(self):
        """Persist routines to disk."""
        try:
            with open(self.ROUTINES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.routines, f, indent=2)
            logging.debug(f"RoutineEngine: saved {len(self.routines)} routine(s).")
        except Exception as e:
            logging.error(f"RoutineEngine: failed to save routines — {e}")

    # ==========================================================================
    # CRUD OPERATIONS
    # ==========================================================================

    def _normalize_name(self, name: str) -> str:
        """Normalize routine name for consistent storage and lookup."""
        return name.lower().strip()

    def create(self, name: str, steps: list, overwrite: bool = False) -> tuple:
        """Create a new routine. Returns (success, message).
        
        Args:
            name: Routine name
            steps: List of {"cmd": str, "delay": float}
            overwrite: If True, overwrites existing routine
        
        Returns:
            (True, "created") or (False, "already exists")
        """
        key = self._normalize_name(name)
        
        # Check if routine already exists
        if key in self.routines and not overwrite:
            return False, "already exists"
        
        # Create structured routine object
        self.routines[key] = {
            "name": key,
            "display_name": name.title(),
            "steps": steps,
            "created": datetime.now().isoformat(),
            "modified": datetime.now().isoformat()
        }
        
        self._save()
        action = "updated" if overwrite else "created"
        logging.debug(f"RoutineEngine: {action} routine '{name}' with {len(steps)} step(s).")
        return True, action

    def read(self, name: str) -> Optional[dict]:
        """Read a routine by name. Returns routine dict or None."""
        key = self._normalize_name(name)
        return self.routines.get(key)

    def update(self, name: str, steps: list) -> tuple:
        """Update an existing routine. Returns (success, message).
        
        Returns:
            (True, "updated") if found and updated
            (False, "not found") if routine doesn't exist
        """
        key = self._normalize_name(name)
        
        if key not in self.routines:
            # Try fuzzy matching
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "not found"
        
        # Update existing routine
        self.routines[key]["steps"] = steps
        self.routines[key]["modified"] = datetime.now().isoformat()
        
        self._save()
        logging.debug(f"RoutineEngine: updated routine '{name}' with {len(steps)} step(s).")
        return True, "updated"

    def delete(self, name: str) -> tuple:
        """Delete a routine. Returns (success, message).
        
        Uses fuzzy matching to find the routine.
        
        Returns:
            (True, actual_name) if deleted
            (False, "not found") if not found
        """
        key = self._normalize_name(name)
        
        # Try exact match first
        if key in self.routines:
            actual_name = self.routines[key]["display_name"]
            del self.routines[key]
            self._save()
            logging.debug(f"RoutineEngine: deleted routine '{name}'.")
            return True, actual_name
        
        # Try fuzzy match
        match = self._find_routine_fuzzy(name)
        if match:
            actual_name = self.routines[match]["display_name"]
            del self.routines[match]
            self._save()
            logging.debug(f"RoutineEngine: deleted routine '{match}' (fuzzy matched from '{name}').")
            return True, actual_name
        
        return False, "not found"

    def list_routines(self) -> list:
        """Return list of routine names."""
        return [r.get("display_name", r.get("name", "Unknown")) for r in self.routines.values()]

    def exists(self, name: str) -> bool:
        """Check if a routine exists."""
        key = self._normalize_name(name)
        return key in self.routines

    # ==========================================================================
    # FUZZY MATCHING
    # ==========================================================================

    def _find_routine_fuzzy(self, query: str) -> Optional[str]:
        """Find routine using fuzzy matching. Returns normalized key or None."""
        if not self.routines:
            return None
        
        query_lower = query.lower().strip()
        routine_names = list(self.routines.keys())
        
        # Try fuzzy matching (60% similarity threshold)
        matches = difflib.get_close_matches(query_lower, routine_names, n=1, cutoff=0.6)
        
        if matches:
            return matches[0]
        
        return None

    # ==========================================================================
    # EXECUTION
    # ==========================================================================

    def execute(self, name: str, engine=None, memory=None) -> bool:
        """Execute a routine. Returns True if found, False otherwise.
        
        Uses engine.handle_command() so each step goes through the same
        manual-first → AI routing that a live user command would.
        Falls back to ActionExecutor.execute_manual() if no engine provided.
        Skips failed steps — never aborts the whole routine.
        """
        key = self._normalize_name(name)
        
        # Try exact match first
        routine = self.routines.get(key)
        
        # Try fuzzy match if exact fails
        if not routine:
            match = self._find_routine_fuzzy(name)
            if match:
                routine = self.routines[match]
            else:
                return False

        steps = routine.get("steps", [])
        display_name = routine.get("display_name", name.title())

        print()  # blank line before routine banner
        jarvis_say(f"Starting routine: {display_name}, Boss.", Colors.CYAN)

        for i, step in enumerate(steps, start=1):
            cmd   = step.get("cmd", "").strip()
            delay = float(step.get("delay", 1))

            if not cmd:
                continue

            # Guard against recursive routine calls
            if cmd.lower().startswith("activate"):
                print(f"  {Colors.YELLOW}Step {i}: Skipping nested routine call '{cmd}' to prevent recursion.{Colors.END}")
                logging.warning(f"RoutineEngine: skipped recursive 'activate' in step {i} of '{name}'.")
                continue

            print(f"  {Colors.YELLOW}Step {i}: {cmd.capitalize()}{Colors.END}")

            try:
                if engine is not None:
                    engine.handle_command(cmd)
                else:
                    ActionExecutor.execute_manual("General", cmd, memory=memory)
            except Exception as e:
                logging.warning(f"RoutineEngine: step {i} ('{cmd}') failed — {e}. Skipping.")
                print(f"  {Colors.RED}Step {i} failed, skipping.{Colors.END}")

            if delay > 0:
                time.sleep(delay)

        jarvis_say("Routine completed, Boss.", Colors.GREEN)
        print()  # blank line for spacing
        return True

    # ==========================================================================
    # SMART EDITING (Step-level operations)
    # ==========================================================================

    def _find_best_match(self, steps: list, query: str) -> Optional[int]:
        """Find best matching step using fuzzy matching.
        Returns the index of the best match, or None if no good match found.
        """
        if not steps:
            return None
        
        commands = [step["cmd"].lower() for step in steps]
        query_lower = query.lower()
        
        matches = difflib.get_close_matches(query_lower, commands, n=1, cutoff=0.4)
        
        if matches:
            return commands.index(matches[0])
        return None

    def remove_step_by_text(self, name: str, query: str) -> Tuple[bool, str]:
        """Remove a step from a routine using fuzzy text matching.
        Returns (success, message) tuple.
        """
        key = self._normalize_name(name)
        
        # Try fuzzy match if exact key not found
        if key not in self.routines:
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "Routine not found"
        
        routine = self.routines[key]
        steps = routine.get("steps", [])
        
        idx = self._find_best_match(steps, query)
        if idx is None:
            return False, "No matching step found"
        
        removed = steps.pop(idx)
        routine["modified"] = datetime.now().isoformat()
        self._save()
        return True, removed["cmd"]

    def update_step_by_text(self, name: str, old_query: str, new_cmd: str) -> Tuple[bool, str]:
        """Update a step in a routine using fuzzy text matching.
        Returns (success, message) tuple.
        """
        key = self._normalize_name(name)
        
        # Try fuzzy match if exact key not found
        if key not in self.routines:
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "Routine not found"
        
        routine = self.routines[key]
        steps = routine.get("steps", [])
        
        idx = self._find_best_match(steps, old_query)
        if idx is None:
            return False, "No matching step found"
        
        steps[idx]["cmd"] = new_cmd
        routine["modified"] = datetime.now().isoformat()
        self._save()
        return True, new_cmd

    def add_step_by_text(self, name: str, cmd: str) -> Tuple[bool, str]:
        """Add a new step to an existing routine.
        Returns (success, message) tuple.
        """
        key = self._normalize_name(name)
        
        # Try fuzzy match if exact key not found
        if key not in self.routines:
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "Routine not found"
        
        routine = self.routines[key]
        steps = routine.get("steps", [])
        steps.append({"cmd": cmd, "delay": 1})
        routine["modified"] = datetime.now().isoformat()
        self._save()
        return True, cmd


# # NEW: Scheduler Engine — delegates to Windows Task Scheduler (schtasks)
#         JARVIS does NOT need to stay running for scheduled tasks to fire.
class SchedulerEngine:
    """Creates, deletes, and lists Windows scheduled tasks that invoke jarvis.py --run."""

    # Prefix all task names so they're easy to identify and bulk-manage
    TASK_PREFIX = "JARVIS_"

    # # NEW: Day keyword maps -------------------------------------------------

    # Special multi-day aliases → resolved to schtasks /d values
    SPECIAL_DAYS: Dict[str, str] = {
        "everyday":   "MON,TUE,WED,THU,FRI,SAT,SUN",
        "every day":  "MON,TUE,WED,THU,FRI,SAT,SUN",
        "daily":      "MON,TUE,WED,THU,FRI,SAT,SUN",
        "weekdays":   "MON,TUE,WED,THU,FRI",
        "weekends":   "SAT,SUN",
    }

    # Individual day names → schtasks abbreviations
    DAYS_MAP: Dict[str, str] = {
        "monday":    "MON",
        "tuesday":   "TUE",
        "wednesday": "WED",
        "thursday":  "THU",
        "friday":    "FRI",
        "saturday":  "SAT",
        "sunday":    "SUN",
        "mon": "MON", "tue": "TUE", "wed": "WED",
        "thu": "THU", "fri": "FRI", "sat": "SAT", "sun": "SUN",
    }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _python_path() -> str:
        """
        Return the venv Python interpreter if running inside the project venv,
        otherwise fall back to the venv path relative to this script's directory.
        This ensures scheduled tasks created at runtime always use the venv.
        """
        import os as _os
        # Prefer the venv Python next to this script
        _script_dir = _os.path.dirname(_os.path.abspath(__file__))
        _venv_python = _os.path.join(_script_dir, ".venv", "Scripts", "python.exe")
        if _os.path.exists(_venv_python):
            return _venv_python
        # Fallback: whatever interpreter is currently running
        return sys.executable

    @staticmethod
    def _script_path() -> str:
        """Return the absolute path of this script."""
        return os.path.abspath(__file__)

    @staticmethod
    def _run_schtasks(args: list) -> Tuple[bool, str]:
        """Run a schtasks command and return (success, output/error)."""
        try:
            result = subprocess.run(
                ["schtasks"] + args,
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return True, result.stdout.strip()
            return False, (result.stderr or result.stdout).strip()
        except FileNotFoundError:
            return False, "schtasks not found — this feature requires Windows."
        except subprocess.TimeoutExpired:
            return False, "schtasks timed out."
        except Exception as e:
            return False, str(e)

    # # NEW: Day parser -------------------------------------------------------

    @staticmethod
    def _parse_days(text: str) -> Tuple[Optional[str], Optional[str], str]:
        """
        # NEW: Extract day specification from a command string.

        Checks special keywords first (longest match wins to avoid 'every day'
        matching 'day' inside 'everyday'), then individual day names.

        Returns:
            (days_csv, matched_keyword, cleaned_text)
            days_csv        — e.g. "MON,TUE,WED,THU,FRI,SAT,SUN" or None
            matched_keyword — the raw keyword found, e.g. "everyday" or None
            cleaned_text    — original text with the day keyword stripped out
        """
        lower = text.lower()

        # Check special keywords — longest key first to avoid partial matches
        for key in sorted(SchedulerEngine.SPECIAL_DAYS, key=len, reverse=True):
            if key in lower:
                days_csv = SchedulerEngine.SPECIAL_DAYS[key]
                cleaned  = text.replace(key, "").strip()
                # Collapse any double spaces left behind
                while "  " in cleaned:
                    cleaned = cleaned.replace("  ", " ")
                return days_csv, key, cleaned

        # Check individual day names
        days_found = []
        cleaned = text
        for day_name, code in SchedulerEngine.DAYS_MAP.items():
            if day_name in lower and code not in days_found:
                days_found.append(code)
                cleaned = cleaned.replace(day_name, "").strip()

        if days_found:
            return ",".join(days_found), None, cleaned

        return None, None, text  # no day found — caller decides (one-time)

    # ------------------------------------------------------------------ flexible parser

    @staticmethod
    def _parse_schedule_flexible(text: str) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
        """
        # NEW: Flexible natural language parser for scheduling commands.
        
        Extracts task, day, and time regardless of order or keyword placement.
        Supports multiple sentence structures:
        - "task + day + time"
        - "task + at + day + time"
        - "task + day + at + time"
        - "task + on + day + at + time"
        
        Returns:
            (task_command, days_csv, day_keyword, time_str, cleaned_text)
        """
        
        # Step 1: Extract time (most specific pattern)
        time_patterns = [
            r'\b(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)\b',  # 12:15 PM, 12:15pm, 21:00
            r'\b(\d{1,2}\s*(?:AM|PM|am|pm))\b',          # 9 PM, 9pm
        ]
        
        time_str = None
        time_match = None
        for pattern in time_patterns:
            match = re.search(pattern, text)
            if match:
                time_str = match.group(1).strip()
                time_match = match
                break
        
        if not time_str:
            return None, None, None, None, text
        
        # Remove time from text
        text_without_time = text[:time_match.start()] + text[time_match.end():]
        text_without_time = text_without_time.strip()
        
        # Step 2: Extract day specification (check special keywords first)
        lower = text_without_time.lower()
        days_csv = None
        day_keyword = None
        text_without_day = text_without_time
        
        # Check special keywords (longest first to avoid partial matches)
        for key in sorted(SchedulerEngine.SPECIAL_DAYS, key=len, reverse=True):
            if key in lower:
                days_csv = SchedulerEngine.SPECIAL_DAYS[key]
                day_keyword = key
                # Remove the keyword from text (case-insensitive)
                pattern = re.compile(re.escape(key), re.IGNORECASE)
                text_without_day = pattern.sub('', text_without_day).strip()
                break
        
        # If no special keyword, check individual day names
        if not days_csv:
            days_found = []
            for day_name, code in SchedulerEngine.DAYS_MAP.items():
                if day_name in lower and code not in days_found:
                    days_found.append(code)
                    # Remove day name from text (case-insensitive)
                    pattern = re.compile(r'\b' + re.escape(day_name) + r'\b', re.IGNORECASE)
                    text_without_day = pattern.sub('', text_without_day).strip()
            
            if days_found:
                days_csv = ",".join(days_found)
        
        # Step 3: Remove common prepositions/connectors
        connectors = ['at', 'on', 'for', 'every', 'the']
        for connector in connectors:
            pattern = re.compile(r'\b' + re.escape(connector) + r'\b', re.IGNORECASE)
            text_without_day = pattern.sub('', text_without_day).strip()
        
        # Step 4: Clean up multiple spaces
        task_command = re.sub(r'\s+', ' ', text_without_day).strip()
        
        if not task_command:
            return None, None, None, None, text
        
        return task_command, days_csv, day_keyword, time_str, text

    # ------------------------------------------------------------------ public API

    @staticmethod
    def schedule(task_name: str, time_str: str, command: str,
                 days: Optional[str] = None,
                 day_keyword: Optional[str] = None) -> Tuple[bool, str]:
        """
        # UPDATED: Create a Windows scheduled task — one-time, daily, or weekly.

        Args:
            task_name   : human label, e.g. "evening alarm"
            time_str    : 24-h or 12-h time, e.g. "21:00" or "9:00 PM"
            command     : any valid JARVIS command, e.g. "play lofi hip hop"
            days        : CSV of schtasks day codes, e.g. "MON,TUE,WED,THU,FRI"
                          None → one-time (/sc once)
            day_keyword : the matched keyword ("everyday"/"daily"/etc.) used to
                          choose /sc daily vs /sc weekly

        Returns:
            (success, task_name_used)
        """
        parsed_time = SchedulerEngine._parse_time(time_str)
        if not parsed_time:
            return False, f"Could not parse time '{time_str}'. Use formats like 21:00 or 9:00 PM."

        tn = SchedulerEngine.TASK_PREFIX + task_name.strip().replace(" ", "_")
        python = SchedulerEngine._python_path()
        script = SchedulerEngine._script_path()
        tr     = f'"{python}" "{script}" --run "{command}"'

        # # UPDATED: Choose correct schedule type
        if days is None:
            # One-time task
            sc_args = ["/sc", "once", "/st", parsed_time]

        elif day_keyword in ("everyday", "every day", "daily"):
            # /sc daily — simpler and more reliable than /sc weekly for all-7-days
            sc_args = ["/sc", "daily", "/st", parsed_time]

        else:
            # /sc weekly with specific days (weekdays / weekends / named days)
            sc_args = ["/sc", "weekly", "/d", days, "/st", parsed_time]

        ok, msg = SchedulerEngine._run_schtasks(
            ["/create", "/f", "/tn", tn, "/tr", tr] + sc_args
        )

        if ok:
            logging.debug(f"SchedulerEngine: task '{tn}' created — {sc_args}.")
            return True, tn
        return False, msg

    @staticmethod
    def delete(task_name: str) -> Tuple[bool, str]:
        """# NEW: Delete a JARVIS scheduled task by its human label."""
        tn = SchedulerEngine.TASK_PREFIX + task_name.strip().replace(" ", "_")
        ok, msg = SchedulerEngine._run_schtasks(["/delete", "/tn", tn, "/f"])
        if ok:
            logging.debug(f"SchedulerEngine: task '{tn}' deleted.")
            return True, tn
        return False, msg

    @staticmethod
    def list_tasks() -> list:
        """# NEW: Return all JARVIS-created scheduled tasks as a list of name strings."""
        ok, output = SchedulerEngine._run_schtasks([
            "/query", "/fo", "LIST", "/v"
        ])
        if not ok or not output:
            return []

        tasks = []
        for line in output.splitlines():
            if line.strip().startswith("TaskName:") and SchedulerEngine.TASK_PREFIX in line:
                raw = line.split("TaskName:")[-1].strip()
                # Strip leading backslash added by schtasks
                tasks.append(raw.lstrip("\\"))
        return tasks

    # ------------------------------------------------------------------ time parser

    @staticmethod
    def _parse_time(raw: str) -> Optional[str]:
        """
        # NEW: Normalise a user-supplied time string to HH:MM (24-h).
        Accepts: "21:00", "9:00 PM", "9 PM", "21.00", "9:30pm", "9:30PM"
        """
        # Normalise: uppercase, replace dots, insert space before AM/PM if missing
        raw = raw.strip().upper().replace(".", ":")
        raw = re.sub(r'(\d)(AM|PM)', r'\1 \2', raw)  # "9:30PM" → "9:30 PM"

        formats = [
            "%I:%M %p",   # 9:30 PM
            "%I %p",      # 9 PM
            "%H:%M",      # 21:00
            "%H",         # 21
        ]
        for fmt in formats:
            try:
                t = datetime.strptime(raw, fmt)
                return t.strftime("%H:%M")
            except ValueError:
                continue
        return None


# ==============================================================================
# DAILY BRIEFING — runs once per day on first launch
# ==============================================================================

# ==============================================================================
# YOUTUBE SUBSCRIPTION UPDATES
# ==============================================================================

class YouTubeSubscriptions:
    """Monitors subscribed YouTube channels for new uploads via RSS (feedparser).

    No API key or quota required — uses the public YouTube Atom feed:
        https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID

    memory.json keys used:
        youtube_channels      → list of channel IDs to monitor
        youtube_seen_videos   → list of video IDs already announced
        last_youtube_check    → ISO timestamp of the last successful check

    Design rules:
    - Never crashes JARVIS on network failure or bad feed.
    - Announces at most MAX_SHOW new videos per cycle.
    - Stores pending videos so "play it" opens the correct URL.
    - Caps youtube_seen_videos at MAX_SEEN_STORE to prevent unbounded growth.
    - Adds a short delay between channel fetches to avoid hammering the network.
    """

    MAX_SHOW        = 3     # max videos announced per cycle
    MAX_SEEN_STORE  = 500   # max video IDs kept in memory
    MAX_PER_CHANNEL = 3     # entries to read from each feed
    FETCH_DELAY     = 1.0   # seconds between channel fetches

    RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

    # Holds the last announced video list so "play it" works
    _pending_videos: list = []

    # ── Core RSS fetch (single channel) ──────────────────────────────────────

    @classmethod
    def get_latest_videos(cls, channel_id: str) -> list:
        """Fetch the latest uploads for one channel via feedparser RSS.

        Returns up to MAX_PER_CHANNEL entries:
            [{"id": str, "title": str, "link": str, "channel": str}]
        Returns [] silently on any network or parse error.
        """
        import feedparser

        url = cls.RSS_URL.format(channel_id=channel_id)
        try:
            feed = feedparser.parse(url)

            # feedparser sets bozo=True on malformed XML but still parses what it can
            if feed.get("bozo") and not feed.entries:
                logging.debug(
                    f"YouTube fetch failed for channel {channel_id}: "
                    f"malformed feed ({feed.get('bozo_exception', 'unknown error')})"
                )
                return []

            if not feed.entries:
                logging.debug(f"YouTube fetch: empty feed for channel {channel_id}.")
                return []

            channel_name = feed.feed.get("title", "Unknown")
            videos = []

            for entry in feed.entries[: cls.MAX_PER_CHANNEL]:
                # video ID: yt_videoid attribute (feedparser maps yt:videoId)
                video_id = getattr(entry, "yt_videoid", "") or ""

                # Fallback: extract from entry.id  →  "yt:video:VIDEO_ID"
                if not video_id:
                    raw = entry.get("id", "")
                    video_id = raw.split(":")[-1] if ":" in raw else ""

                title = entry.get("title", "Untitled")
                link  = entry.get("link", f"https://www.youtube.com/watch?v={video_id}")

                if video_id:
                    videos.append({
                        "id":      video_id,
                        "title":   title,
                        "link":    link,
                        "channel": channel_name,
                    })

            return videos

        except Exception as e:
            logging.debug(f"YouTube fetch failed for channel {channel_id}: {e}")
            return []

    # ── New-video detector ────────────────────────────────────────────────────

    @classmethod
    def check_new_uploads(cls, memory) -> list:
        """Loop through youtube_channels, fetch RSS, return only unseen videos.

        Adds new video IDs to memory.youtube_seen_videos immediately so
        subsequent calls in the same session never re-announce.
        Returns a flat list of new video dicts (may be empty).
        """
        channel_ids = memory.youtube_channels
        if not channel_ids:
            return []

        seen      = set(memory.youtube_seen_videos)
        new_videos = []

        for channel_id in channel_ids:
            try:
                videos = cls.get_latest_videos(channel_id)
                for v in videos:
                    if v["id"] not in seen:
                        new_videos.append(v)
                        seen.add(v["id"])                        # dedup within this run
                        memory.youtube_seen_videos.append(v["id"])  # persist later
            except Exception as e:
                logging.debug(f"YouTubeSubscriptions.check_new_uploads error ({channel_id}): {e}")

            time.sleep(cls.FETCH_DELAY)   # polite delay between channels

        return new_videos

    # ── Announcer ─────────────────────────────────────────────────────────────

    @classmethod
    def notify_new_videos(cls, new_videos: list, startup: bool = False):
        """Speak and print new video notifications.

        Args:
            new_videos: list returned by check_new_uploads()
            startup:    True  → "Boss, you have new video …" (offline catch-up)
                        False → "New video detected: …"      (real-time)
        """
        if not new_videos:
            return

        show = new_videos[: cls.MAX_SHOW]
        cls._pending_videos = show   # store for "play it"

        for v in show:
            if startup:
                jarvis_say(
                    f"Boss, you have new video '{v['title']}' from {v['channel']}.",
                    Colors.GREEN
                )
            else:
                jarvis_say(
                    f"New video detected: '{v['title']}' from {v['channel']}.",
                    Colors.GREEN
                )

        jarvis_say("Say 'play it' to watch the first one, Boss.", Colors.MAGENTA)

    # ── Memory persistence ────────────────────────────────────────────────────

    @staticmethod
    def update_memory(memory):
        """Persist youtube_seen_videos and last_youtube_check to memory.json.

        Caps youtube_seen_videos at MAX_SEEN_STORE to prevent unbounded growth.
        """
        # Trim oldest entries if over the cap
        if len(memory.youtube_seen_videos) > YouTubeSubscriptions.MAX_SEEN_STORE:
            memory.youtube_seen_videos = (
                memory.youtube_seen_videos[-YouTubeSubscriptions.MAX_SEEN_STORE:]
            )
        memory.last_youtube_check = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        memory.save_memory()

    # ── "play it" handler ─────────────────────────────────────────────────────

    @classmethod
    def handle_play_it(cls, cmd_lower: str) -> bool:
        """Intercept 'play it' / 'play first' / 'play the first one' etc.

        Opens the first pending video on YouTube in the default browser.
        Returns True if the command was consumed, False otherwise.
        """
        PLAY_PHRASES = {
            "play it", "play the video", "play first",
            "play the first one", "yes play it", "open it",
        }
        if cmd_lower not in PLAY_PHRASES:
            return False

        if not cls._pending_videos:
            jarvis_say("No video queued right now, Boss.", Colors.YELLOW)
            return True

        video = cls._pending_videos[0]
        url   = video.get("link") or f"https://www.youtube.com/watch?v={video['id']}"
        jarvis_say(f"Opening '{video['title']}' by {video['channel']}, Boss.", Colors.CYAN)
        SystemActions.open_url(url, browser_name="brave")
        cls._pending_videos = []   # clear after playing
        return True

    # ── Background periodic watcher ───────────────────────────────────────────

    @classmethod
    def youtube_watcher(cls, memory, interval: int = 1800):
        """Background loop — checks RSS feeds every `interval` seconds (default 30 min).

        Designed to run in a daemon thread. Silently handles all errors.
        """
        logging.debug(
            f"YouTubeSubscriptions: RSS watcher started (interval={interval}s)."
        )
        while True:
            try:
                time.sleep(interval)
                logging.debug("YouTubeSubscriptions: watcher polling RSS feeds...")
                new_videos = cls.check_new_uploads(memory)
                cls.notify_new_videos(new_videos, startup=False)
                cls.update_memory(memory)
            except Exception as e:
                logging.debug(f"YouTubeSubscriptions.youtube_watcher error: {e}")

    # ── Legacy / compat wrappers ──────────────────────────────────────────────

    @classmethod
    def show_updates(cls, memory) -> bool:
        """Backward-compatible wrapper used by daily_briefing and other callers."""
        new_videos = cls.check_new_uploads(memory)
        cls.notify_new_videos(new_videos, startup=True)
        cls.update_memory(memory)
        return bool(new_videos)


def daily_briefing(memory: "JarvisMemory"):
    """Deliver the structured daily briefing in strict sequential order.

    Called exclusively by StartupOrchestrator — never self-executes.
    Every jarvis_say_sync() call BLOCKS until TTS finishes before the next line.

    Order: header → stats → tasks → weather → news → trending
    Does NOT print a "Ready" line — that belongs to the final orchestrator phase only.
    """
    jarvis_say_sync("Here's your daily briefing.", Colors.CYAN)
    print()

    # ── 1. Personal stats (start time analysis + daily insight) ──────────────
    try:
        today = BehaviorTracker.get_today_date()
        if getattr(memory, "last_active_date", "") != today:
            # Capture last logout before resetting
            last_logout_time = memory.day_end_time

            memory.day_start_time = BehaviorTracker.format_time_now()
            memory.last_active_date = today
            memory.day_end_time = ""
            memory.save_memory()

            # Start time analysis (early/late/on-time)
            base = BehaviorTracker.time_to_minutes(memory.base_start_time)
            now_mins = BehaviorTracker.current_time_in_minutes()
            diff = now_mins - base
            lower_bound = base - 60
            upper_bound = base + 60

            if now_mins < lower_bound:
                jarvis_say_sync("Boss, you're too early. The system wasn't expecting you yet.", Colors.YELLOW)
            elif now_mins > upper_bound:
                jarvis_say_sync("Boss, you're too late. Quite a delayed entrance.", Colors.YELLOW)
            elif diff < 0:
                jarvis_say_sync(f"You are {abs(diff)} minutes early today, Boss. Punctual, almost.", Colors.CYAN)
            elif diff > 0:
                jarvis_say_sync(f"You are {diff} minutes late today, Boss. Noted.", Colors.CYAN)
            else:
                jarvis_say_sync("Right on time, Boss. That's new.", Colors.GREEN)

            # Daily insight (browser, songs, sleep)
            favourite_song = BehaviorTracker.get_favourite_song(memory)
            preferred_browser = BehaviorTracker.get_preferred_browser(memory)
            song_count = sum(memory.music_preferences.values())

            insights = []
            if preferred_browser:
                insights.append(f"you primarily use {preferred_browser.capitalize()}")
            if song_count > 0:
                insights.append(f"you've played {song_count} songs in total")
            if favourite_song:
                insights.append(f"'{favourite_song}' is your most played track")

            # Sleep duration
            try:
                if last_logout_time and memory.day_start_time:
                    from datetime import datetime as _dt, timedelta as _td
                    fmt = "%H:%M"
                    logout_t = _dt.strptime(last_logout_time, fmt)
                    login_t  = _dt.strptime(memory.day_start_time, fmt)
                    if login_t <= logout_t:
                        login_t += _td(days=1)
                    delta = login_t - logout_t
                    total_mins = int(delta.total_seconds() // 60)
                    slept_hrs  = total_mins // 60
                    slept_mins = total_mins % 60
                    if slept_hrs > 0 and slept_mins > 0:
                        insights.insert(0, f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''} and {slept_mins} min{'s' if slept_mins != 1 else ''}")
                    elif slept_hrs > 0:
                        insights.insert(0, f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''}")
                    elif slept_mins > 0:
                        insights.insert(0, f"you slept {slept_mins} min{'s' if slept_mins != 1 else ''}")
            except Exception:
                pass

            if insights:
                jarvis_say_sync(f"For context, Sir — {', '.join(insights)}.", Colors.CYAN)

    except Exception as e:
        logging.debug(f"daily_briefing stats error: {e}")

    # ── 2. Pending tasks ──────────────────────────────────────────────────────
    try:
        pending = TaskReminder.get_pending_tasks(memory)
        if pending:
            count = len(pending)
            label = "task" if count == 1 else "tasks"
            jarvis_say_sync(f"Boss, you have {count} pending {label} today:", Colors.CYAN)
            for i, task in enumerate(pending, start=1):
                today = BehaviorTracker.get_today_date()
                overdue = task.get("date", today) < today
                marker = f"{Colors.ORANGE}[overdue]{Colors.END} " if overdue else ""
                print(f"  {Colors.YELLOW}{i}.{Colors.END} {marker}{task['text']}")
            print()
    except Exception as e:
        logging.debug(f"daily_briefing tasks error: {e}")

    # ── 3. Weather ────────────────────────────────────────────────────────────
    try:
        jarvis_say_sync("Checking today's weather...", Colors.YELLOW)
        city = os.getenv("DEFAULT_CITY", "")
        weather = SystemActions.get_weather_info(city)
        if weather and "couldn't fetch" not in weather and "Please specify" not in weather:
            jarvis_say_sync(weather, Colors.GREEN)
        else:
            # Fallback to search-based weather if direct fetch fails
            query = f"weather today {city} in Celsius" if city else "weather today in Celsius"
            weather_search = SearchManager.answer_with_realtime(query)
            if weather_search and "INSUFFICIENT_DATA" not in weather_search:
                import re as _re
                def _f_to_c(m):
                    try:
                        f = float(m.group(1))
                        c = round((f - 32) * 5 / 9, 1)
                        return f"{c}°C"
                    except Exception:
                        return m.group(0)
                weather_c = _re.sub(r'(\d+(?:\.\d+)?)\s*°?\s*F\b', _f_to_c, weather_search)
                jarvis_say_sync(weather_c[:400], Colors.GREEN)
            else:
                jarvis_say_sync("Weather data unavailable right now, Sir.", Colors.YELLOW)
    except Exception as e:
        logging.debug(f"daily_briefing weather error: {e}")
        jarvis_say_sync("Could not fetch weather, Sir.", Colors.YELLOW)

    print()

    # ── 4. Latest news ────────────────────────────────────────────────────────
    try:
        jarvis_say_sync("Fetching latest headlines...", Colors.YELLOW)
        news = SearchManager.answer_with_realtime("latest news India today")
        if news and "INSUFFICIENT_DATA" not in news:
            jarvis_say_sync(news[:500], Colors.GREEN)
        else:
            jarvis_say_sync("No news data available right now, Sir.", Colors.YELLOW)
    except Exception as e:
        logging.debug(f"daily_briefing news error: {e}")
        jarvis_say_sync("Could not fetch news, Sir.", Colors.YELLOW)

    print()

    # ── 5. Trending topics ────────────────────────────────────────────────────
    try:
        jarvis_say_sync("Looking up what's trending...", Colors.YELLOW)
        trends = SearchManager.answer_with_realtime("trending topics India today")
        if trends and "INSUFFICIENT_DATA" not in trends:
            jarvis_say_sync(trends[:300], Colors.GREEN)
        else:
            jarvis_say_sync("Trending data unavailable right now, Sir.", Colors.YELLOW)
    except Exception as e:
        logging.debug(f"daily_briefing trends error: {e}")
        jarvis_say_sync("Could not fetch trending topics, Sir.", Colors.YELLOW)

    print()


# ==============================================================================
# WHATSAPP MESSAGE INTELLIGENCE
# ==============================================================================

class WhatsAppIntelligence:
    """Background WhatsApp message monitor with AI-suggested replies.

    Detection strategy:
    - Polls the Chrome window title every 2 seconds.
    - Tracks the unread count numerically — fires only when count INCREASES.
    - Resets cleanly when the user reads messages (count drops to 0).
    - No _seen-set: avoids the bug where the same count reappears after
      being read and is silently ignored.

    Design rules (strictly enforced):
    - NEVER auto-send. Every reply requires explicit "send it" confirmation.
    - Only 1 pending reply at a time. New messages ignored until resolved.
    - Suggestions expire after 60 seconds.
    - Privacy mode suppresses reading the message aloud.
    - Silently skips if WhatsApp Web is not open.
    """

    # ── Shared state (class-level, accessed from main thread) ─────────────────
    _pending_reply: dict = None
    _pending_timestamp: float = 0.0
    _lock = threading.Lock()

    PRIVACY_MODE: bool = False
    REPLY_EXPIRY_SECS: int = 60
    POLL_INTERVAL_SECS: int = 2       # reduced from 10 → detects within ~2s

    # Personalised quick replies — checked before AI generation
    _PERSONAL_REPLIES: dict = {
        "mishwa": "hey 😄 what's up?",
        "adish":  "bhai aa ja 😂",
    }

    # ── Window title helpers ──────────────────────────────────────────────────

    @staticmethod
    def _get_wa_window_title() -> str:
        """Return the Chrome window title containing 'WhatsApp', or ''."""
        try:
            titles = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    t = win32gui.GetWindowText(hwnd)
                    if "WhatsApp" in t:
                        titles.append(t)
            win32gui.EnumWindows(cb, None)
            return titles[0] if titles else ""
        except Exception as e:
            logging.debug(f"WhatsAppIntelligence: window scan failed: {e}")
            return ""

    @staticmethod
    def _extract_unread_count(title: str) -> int:
        """Extract the unread badge number from a WA Web title.

        "(3) WhatsApp"          → 3
        "(2) Adish - WhatsApp"  → 2
        "WhatsApp"              → 0
        "Adish - WhatsApp"      → 0
        """
        m = re.search(r'\((\d+)\)', title)
        return int(m.group(1)) if m else 0

    @staticmethod
    def _extract_sender(title: str) -> str:
        """Extract contact name from title when a specific chat is active.

        "(2) Adish - WhatsApp"  → "Adish"
        "(3) WhatsApp"          → "Someone"
        """
        # Remove the badge "(N) " prefix first
        clean = re.sub(r'^\(\d+\)\s*', '', title).strip()
        # "Adish - WhatsApp" → "Adish"
        if " - WhatsApp" in clean:
            return clean.replace(" - WhatsApp", "").strip()
        return "Someone"

    # ── Reply generation ──────────────────────────────────────────────────────

    @staticmethod
    def generate_reply(name: str, msg: str):
        """Generate a short, context-aware AI reply suggestion.

        Delegates to whatsapp_listener.generate_reply() which uses Groq/xAI.
        Returns None if generation fails.
        """
        try:
            from modules.whatsapp_listener import generate_reply as _wa_generate
            return _wa_generate(name, msg)
        except Exception as e:
            logging.debug(f"WhatsAppIntelligence.generate_reply: {e}")
        return None

    # ── New message handler ───────────────────────────────────────────────────

    @classmethod
    def handle_new_message(cls, sender: str, new_count: int, message: str = ""):
        """Notify user of new messages and set a pending reply suggestion."""
        # Gate: do not announce messages during startup boot sequence
        from core.startup_orchestrator import startup_orchestrator as _so
        if not _so.is_boot_complete():
            logging.debug(f"WhatsAppIntelligence: deferred message from {sender} (boot in progress)")
            return

        # Notify
        if new_count > 1:
            jarvis_say(f"{sender} sent {new_count} new messages.", "")
        else:
            msg_preview = f": {message}" if message else ""
            jarvis_say(f"New WhatsApp message from {sender}{msg_preview}", "")

        # Don't overwrite a pending reply that hasn't been confirmed yet
        with cls._lock:
            if cls._pending_reply is not None:
                # Still waiting on a previous confirmation — skip suggestion
                return

        # Generate suggestion using actual message content
        suggestion = cls.generate_reply(sender, message or "new message")

        if suggestion:
            with cls._lock:
                # Double-check: another thread may have set one while AI was running
                if cls._pending_reply is None:
                    cls._pending_reply = {"name": sender, "message": suggestion}
                    cls._pending_timestamp = time.time()
                else:
                    return  # lost the race — don't overwrite

            # Register in ActionContextManager so follow-up resolution works
            def _wa_execute(action: PendingAction) -> tuple:
                success, feedback = WhatsAppMessenger.send(
                    action.target, action.payload.get("message", "")
                )
                return success, feedback

            action_ctx.set_pending(PendingAction(
                type=ActionType.WHATSAPP_REPLY,
                target=sender,
                payload={"message": suggestion},
                source="whatsapp_intelligence",
                description=f"Reply to {sender}: \"{suggestion[:40]}\"",
                execute_fn=_wa_execute,
                confidence=0.98,
            ))
            # Also update session context so "reply to him" works later
            action_ctx.update_ctx(last_sender=sender, active_chat=sender)

            jarvis_say(
                f"Suggested reply to {sender}: \"{suggestion}\"  —  say 'send it' to confirm.",
                Colors.MAGENTA
            )
        else:
            jarvis_say(
                "No reply suggestion available. Open WhatsApp to respond, Boss.",
                Colors.YELLOW
            )

    # ── Confirmation handler ──────────────────────────────────────────────────

    @classmethod
    def handle_confirmation(cls, cmd_lower: str) -> bool:
        """Intercept send/cancel commands for the pending reply.

        Returns True if the command was consumed, False otherwise.
        """
        SEND_PHRASES   = {"send it", "send reply", "yes send", "confirm send", "send now"}
        CANCEL_PHRASES = {"cancel", "don't send", "discard", "no don't send", "cancel reply"}

        # Expiry check — clear stale pending reply before acting
        with cls._lock:
            if cls._pending_reply is not None:
                if time.time() - cls._pending_timestamp > cls.REPLY_EXPIRY_SECS:
                    cls._pending_reply = None
                    jarvis_say(
                        "The reply suggestion expired. Ask me again if you want to respond.",
                        Colors.YELLOW
                    )

        if cmd_lower in SEND_PHRASES:
            with cls._lock:
                reply = cls._pending_reply
                cls._pending_reply = None
            if reply:
                success, feedback = WhatsAppMessenger.send(reply["name"], reply["message"])
                if success:
                    jarvis_say("Message sent, Boss.", Colors.GREEN)
                else:
                    jarvis_say(f"Could not send — {feedback}", Colors.RED)
                return True   # consumed — had a pending reply
            else:
                # No pending reply — don't consume the command, let it fall through
                return False

        if cmd_lower in CANCEL_PHRASES:
            with cls._lock:
                had_reply = cls._pending_reply is not None
                cls._pending_reply = None
            if had_reply:
                jarvis_say("Reply cancelled, Boss.", Colors.YELLOW)
                return True   # consumed
            else:
                return False  # nothing to cancel — let it fall through

        return False

    # ── Background monitor ────────────────────────────────────────────────────

    def monitor_loop(self):
        """Background thread: primary = Windows Notification Listener (winsdk).
        Falls back to Chrome title polling (2s interval) if winsdk is
        unavailable or access is denied.

        Primary path (winsdk):
        - Polls get_notifications_async every 1 second.
        - Reads sender name + full message text directly from the toast.
        - Works with WhatsApp Desktop (Store app) even when minimised.
        - Deduplicates by notification ID and (sender, message) content.

        Fallback path (Chrome title polling):
        - Reads Chrome window title every 2 seconds.
        - Detects count increases only — no duplicate alerts.
        - Resets cleanly when user reads messages.
        - Works with WhatsApp Web in Chrome.
        """
        # ── Primary: Windows Notification Listener ────────────────────────────
        try:
            import asyncio
            from modules.whatsapp_listener import monitor_loop

            logging.debug("WhatsAppIntelligence: starting external notification listener.")
            
            # Run the user's updated monitor loop
            asyncio.run(monitor_loop())
            return

        except Exception as e:
            logging.debug(f"WhatsAppIntelligence: external listener failed: {e}")

        # ── Fallback: Chrome title polling ────────────────────────────────────
        self.last_unread_count: int = 0
        self.last_title: str = ""

        logging.debug(
            "WhatsAppIntelligence: using title-polling fallback (2s interval)."
        )

        while True:
            try:
                title = self._get_wa_window_title()

                if not title or "WhatsApp" not in title:
                    self.last_unread_count = 0
                    self.last_title = ""
                    time.sleep(self.POLL_INTERVAL_SECS)
                    continue

                if title != self.last_title:
                    logging.debug(f"[WA] Title changed: {title!r}")

                current_count = self._extract_unread_count(title)

                if current_count > self.last_unread_count:
                    new_msgs = current_count - self.last_unread_count
                    sender   = self._extract_sender(title)
                    logging.debug(
                        f"[WA] +{new_msgs} new message(s) from {sender!r} "
                        f"(total unread: {current_count})"
                    )
                    self.handle_new_message(sender, new_msgs)

                elif current_count == 0 and self.last_unread_count > 0:
                    logging.debug("[WA] All messages read — resetting count.")

                self.last_unread_count = current_count
                self.last_title = title

            except Exception as e:
                logging.debug(f"WhatsAppIntelligence monitor error: {e}")

            time.sleep(self.POLL_INTERVAL_SECS)

    # ── Window title detection ────────────────────────────────────────────────

    @staticmethod
    def _get_wa_window_title() -> str:
        """Return the Chrome window title that contains 'WhatsApp', or ''."""
        try:
            titles = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    t = win32gui.GetWindowText(hwnd)
                    if "WhatsApp" in t:
                        titles.append(t)
            win32gui.EnumWindows(cb, None)
            return titles[0] if titles else ""
        except Exception as e:
            logging.debug(f"WhatsAppIntelligence: window scan failed: {e}")
            return ""

    @staticmethod
    def _parse_unread_title(title: str):
        """Parse Chrome WA Web title for unread badge.

        WhatsApp Web sets the tab title to:
          "(3) WhatsApp"  — 3 unread messages
          "WhatsApp"      — no unread
          "Adish - WhatsApp" — chat open (no badge)

        Returns (unread_count: int, contact: str | None).
        """
        # Pattern: "(N) WhatsApp" or "(N) <contact> - WhatsApp"
        m = re.match(r'^\((\d+)\)\s*(.*?)(?:\s*-\s*WhatsApp)?$', title)
        if m:
            count = int(m.group(1))
            contact = m.group(2).strip() or None
            return count, contact
        return 0, None

    # ── Unread chat scraping ──────────────────────────────────────────────────


class JarvisEngine:
    """Coordinating engine for JARVIS."""

    def __init__(self):
        # ── STARTUP GUARD: Install FIRST — before anything can call jarvis_say() ──
        # Intercepts all jarvis_say() calls during __init__ and defers them
        # to the StartupOrchestrator queue. Prevents race conditions where
        # BehaviorTracker, persistent_memory, and proactive_intelligence all
        # speak simultaneously before the boot greeting has even finished.
        from core.startup_guard import install_guard
        install_guard()

        self.memory = JarvisMemory()
        # NEW: Set global rate limiter for static AI classes
        global rate_limiter
        rate_limiter = RateLimiter(self.memory)
        self.rate_limiter = rate_limiter
        self.current_context = "General"
        self.running = False
        self.routine_engine = RoutineEngine()  # # NEW
        # Task reminder — pending deletion confirmation state
        self._pending_task_delete: Optional[dict] = None  # {"id": int, "text": str}
        # Conversation history for context-aware AI responses (last 10 turns)
        self._conversation_history: List[Dict[str, str]] = []
        # Seed history with startup resume suggestion if one was shown
        global _startup_resume_suggestion
        if _startup_resume_suggestion:
            self._conversation_history.append({
                "user": "",
                "jarvis": _startup_resume_suggestion,
            })
            _startup_resume_suggestion = ""  # consume it
        # Vision agent — lazy-initialised on first "vision ..." command
        self._vision_agent = None

        # FRIDAY agent — lazy-initialised on first "friday ..." command
        self._friday_agent = None

        # # NEW: Build local app cache at startup (runs once, non-blocking, silent)
        threading.Thread(target=LocalAppCache.build, daemon=True).start()

        # # NEW: Build file opener cache at startup (runs once, non-blocking, silent)
        threading.Thread(target=FileOpener.build, daemon=True).start()

        # WhatsApp Message Intelligence — instantiated here, but the monitor
        # thread is started by StartupOrchestrator._stage_background() AFTER
        # boot completes so it never speaks during the startup sequence.
        self.whatsapp_intelligence = WhatsAppIntelligence()

        # Persistent HUD — start once, stays open for the session
        shared_hud.show_persistent()
        shared_hud.set_command_callback(self.handle_command)

        # Context Engine — world model, starts background polling (silent during boot)
        # Alert callbacks are gated by startup_orchestrator.is_boot_complete()
        context_engine.start()
        self._wire_context_alerts()

        # Persistent Memory — loads silently; resume suggestion delivered by
        # StartupOrchestrator in Phase 9 (proactive suggestions), not here.
        # We still call on_startup() for the event wiring side-effect,
        # but pass a no-op say function so it cannot speak during boot.
        def _silent_say(text, color=""):
            pass  # suppress all speech during silent load phase
        threading.Thread(
            target=persistent_memory.on_startup,
            args=(_silent_say, self.memory),
            daemon=True
        ).start()

        # Proactive Intelligence — starts silently; speech gated by
        # startup_orchestrator.is_boot_complete() via _tick() check.
        threading.Thread(
            target=proactive_intelligence.start,
            args=(jarvis_say, self.memory),
            daemon=True
        ).start()

        # Self-Healing Infrastructure — starts monitoring after boot completes.
        # Registers all background services with the watchdog via event subscription.
        threading.Thread(
            target=self_healing.start,
            args=(self,),
            daemon=True,
        ).start()

        # NOTE: BehaviorTracker.handle_daily_start() is intentionally NOT called
        # here. It is called by StartupOrchestrator in Phase 9 (proactive
        # suggestions) so its jarvis_say() output appears in the correct order.

    def _wire_context_alerts(self):
        """Subscribe to context engine events and drive proactive JARVIS alerts.

        All callbacks check startup_orchestrator.is_boot_complete() before
        speaking. This prevents context alerts from firing during the boot
        sequence and overlapping with the greeting or briefing.
        Battery critical alerts are the only exception — they always fire.
        """
        from core.startup_orchestrator import startup_orchestrator as _so

        def on_battery_low(event, data):
            # Battery LOW: always fire — too important to defer
            pct = data.get("battery", 0) if data else 0
            jarvis_say(f"Sir, battery is at {pct}%. Consider plugging in.", Colors.YELLOW)

        def on_battery_crit(event, data):
            # Battery CRITICAL: always fire immediately
            pct = data.get("battery", 0) if data else 0
            jarvis_say(f"Sir, battery critically low — {pct}%. Plug in now.", Colors.RED)

        def on_user_idle(event, data):
            # Gate: do not fire during startup
            if not _so.is_boot_complete():
                return
            if not proactive_intelligence.allows_interrupt(proactive_intelligence.Priority.MEDIUM):
                return
            mins = int((data.get("seconds", 0) if data else 0) // 60)
            if mins >= 5:
                jarvis_say(f"You've been idle for {mins} minutes, Boss.", Colors.CYAN)

        def on_workflow_changed(event, data):
            # Silent during boot — just log
            new_wf = data.get("to", "") if data else ""
            if new_wf and new_wf != "idle":
                logging.debug(f"ContextEngine: workflow -> {new_wf}")

        def on_coding_streak(event, data):
            # Gate: do not fire during startup
            if not _so.is_boot_complete():
                return
            if not proactive_intelligence.allows_interrupt(proactive_intelligence.Priority.MEDIUM):
                return
            mins = data.get("minutes", 0) if data else 0
            hrs  = mins // 60
            rem  = mins % 60
            msg  = f"You've been coding for {hrs} hour{'s' if hrs != 1 else ''}"
            if rem:
                msg += f" and {rem} minutes"
            jarvis_say(f"{msg}. Take a break, Boss.", Colors.CYAN)

        def on_distraction(event, data):
            # Gate: do not fire during startup
            if not _so.is_boot_complete():
                return
            if not proactive_intelligence.allows_interrupt(proactive_intelligence.Priority.MEDIUM):
                return
            sw = data.get("switches", 0) if data else 0
            jarvis_say(f"You seem distracted, Boss — {sw} app switches in the last minute.", Colors.YELLOW)

        def on_adaptive_response(event, data):
            if not _so.is_boot_complete():
                return
            text = (data or {}).get("text", "")
            mode = (data or {}).get("mode", "hud")
            
            if not text:
                return
                
            if mode == "hud":
                shared_hud.activate(query="JARVIS Awareness", platforms=["Environment"])
                shared_hud.update_answer(text)
                shared_hud.mark_success()
            else:
                jarvis_say(text, Colors.CYAN)

        context_engine.bus.subscribe("BatteryLow",       on_battery_low)
        context_engine.bus.subscribe("BatteryCritical",  on_battery_crit)
        context_engine.bus.subscribe("UserIdle",         on_user_idle)
        context_engine.bus.subscribe("WorkflowChanged",  on_workflow_changed)
        context_engine.bus.subscribe("CodingStreak",     on_coding_streak)
        context_engine.bus.subscribe("DistractionAlert", on_distraction)
        context_engine.bus.subscribe("adaptive_response_suggested", on_adaptive_response)

        # Keep action_ctx session context in sync with live system state
        def on_app_changed(event, data):
            new_app = (data or {}).get("to", "")
            if new_app:
                action_ctx.update_ctx(active_app=new_app)

        def on_browser_tab_changed(event, data):
            tab = (data or {}).get("tab", "")
            if tab:
                action_ctx.update_ctx(active_browser_tab=tab)

        context_engine.bus.subscribe("AppChanged",         on_app_changed)
        context_engine.bus.subscribe("BrowserTabChanged",  on_browser_tab_changed)

    def _build_ai_context(self, recent_events: str = "") -> Dict:
        """Build context dict for AI calls: conversation history + memory summary."""
        mem_summary = persistent_memory.get_memory_summary()
        # Also include pending tasks count for awareness
        pending = TaskReminder.get_pending_tasks(self.memory)
        if pending:
            task_strs = [f"{i+1}. {t['text']}" for i, t in enumerate(pending)]
            mem_summary += f" | Pending tasks: {', '.join(task_strs)}"
        return {
            "history": list(self._conversation_history),
            "memory_summary": mem_summary,
            "recent_events": recent_events,
        }

    def _record_turn(self, user_input: str, jarvis_response: str) -> None:
        """Append a turn to conversation history, keeping last 10 turns."""
        self._conversation_history.append({"user": user_input, "jarvis": jarvis_response})
        if len(self._conversation_history) > 10:
            self._conversation_history = self._conversation_history[-10:]

    def handle_command(self, command: str):
        """# UPDATED: Intent-First Routing with AI → Confidence Check → Rule Fallback → Execution."""
        cmd_lower = command.lower().strip()

        # =======================================================================
        # LAYER -0: VISION INTERCEPT  ← ABSOLUTE FIRST CHECK
        # Any command starting with "vision" is routed directly to
        # the VISION agent and returns immediately — no JARVIS logic runs at all.
        # =======================================================================
        _VISION_PREFIXES = ("vision ", "vision,")
        _VISION_EXACT    = ("vision",)

        if cmd_lower in _VISION_EXACT:
            jarvis_say("Vision system online. What should I do, Boss?", Colors.CYAN)
            return

        if any(cmd_lower.startswith(p) for p in _VISION_PREFIXES):
            # Strip the "vision" prefix, preserve original casing for task
            for p in _VISION_PREFIXES:
                if cmd_lower.startswith(p):
                    task = command[len(p):].strip()
                    break
            else:
                task = command[7:].strip()

            if not task:
                jarvis_say("Vision system online. What should I do, Boss?", Colors.CYAN)
                return
            try:
                # Add VISION/ subfolder to sys.path so `from VISION.xxx import`
                # resolves correctly when running jarvis.py from the project root.
                import sys as _sys, os as _os
                _vision_dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "VISION")
                if _vision_dir not in _sys.path:
                    _sys.path.insert(0, _vision_dir)
                from VISION.agent import VisionAgent
                if self._vision_agent is None:
                    self._vision_agent = VisionAgent(voice_enabled=False)
                    self._vision_agent.start()
                    jarvis_say("Vision system activated.", Colors.CYAN)
                self._vision_agent.run_task(task)
            except Exception as e:
                jarvis_say(f"Vision error: {e}", Colors.RED)
                logging.error(f"Vision dispatch error: {e}")
            return

        # =======================================================================
        # LAYER -0B: FRIDAY INTERCEPT  ← RUNS RIGHT AFTER VISION
        # Any command starting with "friday" is routed directly to the FRIDAY
        # agent (mobile execution) and returns immediately — no JARVIS desktop
        # logic runs at all.
        # =======================================================================
        _FRIDAY_PREFIXES = ("friday ", "friday,")
        _FRIDAY_EXACT    = ("friday",)

        if cmd_lower in _FRIDAY_EXACT:
            jarvis_say("FRIDAY online. What should I do on your phone, Boss?", Colors.CYAN)
            return

        if any(cmd_lower.startswith(p) for p in _FRIDAY_PREFIXES):
            # Strip the "friday" prefix, preserve original casing for task
            for p in _FRIDAY_PREFIXES:
                if cmd_lower.startswith(p):
                    task = command[len(p):].strip()
                    break
            else:
                task = command[7:].strip()

            if not task:
                jarvis_say("FRIDAY online. What should I do on your phone, Boss?", Colors.CYAN)
                return
            try:
                # Add FRIDAY/ to sys.path so friday_core package resolves correctly
                # when running jarvis.py from the project root.
                import sys as _sys, os as _os
                _friday_dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "FRIDAY")
                if _friday_dir not in _sys.path:
                    _sys.path.insert(0, _friday_dir)
                from friday_core.agent import FridayAgent
                if self._friday_agent is None:
                    self._friday_agent = FridayAgent()
                    self._friday_agent.start_sync()
                    jarvis_say("FRIDAY system activated.", Colors.CYAN)
                # Log the raw task before dispatch so it appears in JARVIS logs
                logging.info(f"[FRIDAY] task={task!r}")
                self._friday_agent.run_task_sync(task)
            except Exception as e:
                jarvis_say(f"FRIDAY error: {e}", Colors.RED)
                logging.error(f"[FRIDAY] dispatch error: {e}", exc_info=True)
            return

        # =======================================================================
        # LAYER -1A: ACTION CONTEXT RESOLUTION  ← runs before everything else
        # Resolves vague follow-up commands ("send it", "open it", "play that",
        # "reply to him", "close it") against structured pending actions and
        # session context — NO AI call needed, high-confidence direct execution.
        # =======================================================================
        _ctx_resolved = action_ctx.resolve(cmd_lower)
        if _ctx_resolved:
            _category, _action, _confidence = _ctx_resolved

            if _category == "confirm":
                # Execute the pending action directly
                success, feedback = _action.execute()
                action_ctx.clear_pending()
                # Also clear the legacy _pending_task_delete if it was a task confirmation
                if _action.type == ActionType.TASK_CONFIRMATION:
                    self._pending_task_delete = None
                if success:
                    jarvis_say(feedback or "Done, Boss.", Colors.GREEN)
                    self._record_turn(command, feedback or "Done.")
                else:
                    jarvis_say(feedback or "That didn't work, Boss.", Colors.RED)
                    self._record_turn(command, feedback or "Failed.")
                return

            elif _category == "cancel":
                action_ctx.clear_pending()
                # Also clear legacy pending task delete
                self._pending_task_delete = None
                jarvis_say("Alright, cancelled, Boss.", Colors.YELLOW)
                self._record_turn(command, "Cancelled.")
                return

            elif _category == "play_it":
                # Play last media — use URL if available, else re-search by name
                url  = _action.payload.get("url", "")
                name = _action.target
                if url:
                    SystemActions.open_url(url, browser_name="brave")
                    resp = f"Playing '{name}', Boss." if name else "Playing, Boss."
                    jarvis_say(resp, Colors.CYAN)
                    self._record_turn(command, resp)
                    return
                elif name:
                    # Re-search for the song by name
                    platform = self.memory.last_platform if self.memory else "youtube"
                    browser  = self.memory.last_browser  if self.memory else "brave"
                    resp = f"Playing '{name}' again, Boss."
                    jarvis_say(resp, Colors.CYAN)
                    MediaSearcher.play_song(name, platform=platform, browser_exec=browser)
                    self._record_turn(command, resp)
                    return
                # Fall through to normal routing if nothing to play

            elif _category == "open_it":
                # Re-open last entity
                if _action.type == ActionType.BROWSER_TARGET:
                    SystemActions.open_url(_action.target)
                    resp = f"Opening {_action.target}, Boss."
                    jarvis_say(resp, Colors.CYAN)
                    self._record_turn(command, resp)
                    return
                elif _action.type == ActionType.FILE_OPEN:
                    try:
                        import os as _os
                        _os.startfile(_action.target)
                        resp = f"Opening {_action.target}, Boss."
                        jarvis_say(resp, Colors.CYAN)
                        self._record_turn(command, resp)
                        return
                    except Exception:
                        pass
                elif _action.type == ActionType.APP_LAUNCH and _action.target:
                    SystemActions.open_app(_action.target)
                    resp = f"Opening {_action.target.capitalize()}, Boss."
                    jarvis_say(resp, Colors.CYAN)
                    self._record_turn(command, resp)
                    return

            elif _category == "close_it":
                target = _action.target or None
                success, result = SystemActions.close_app(target)
                resp = (f"Closed {target or 'current app'}, Boss."
                        if success else f"Couldn't close {target or 'that'}, Boss.")
                jarvis_say(resp, Colors.GREEN if success else Colors.RED)
                self._record_turn(command, resp)
                return

            elif _category == "reply_it":
                # User said "reply to him/her" — prompt for message
                sender = _action.target
                jarvis_say(
                    f"What would you like to say to {sender}, Boss?",
                    Colors.CYAN
                )
                self._record_turn(command, f"Asking for reply message to {sender}.")
                return

        # =======================================================================
        # LAYER -1: WHATSAPP REPLY CONFIRMATION (must intercept before everything)
        # =======================================================================
        if WhatsAppIntelligence.handle_confirmation(cmd_lower):
            return

        # =======================================================================
        # LAYER -1c: TASK DELETION CONFIRMATION
        # =======================================================================
        if self._pending_task_delete is not None:
            if cmd_lower in ("yes", "yeah", "yep", "confirm", "do it", "sure"):
                task = self._pending_task_delete
                TaskReminder.delete_task_by_id(self.memory, task["id"])
                self._pending_task_delete = None
                action_ctx.clear_pending()
                resp = "Task deleted successfully, Boss."
                jarvis_say(resp, Colors.GREEN)
                self._record_turn(command, resp)
                JarvisLogger.log_action({"intent": "delete_task", "task_id": task["id"], "success": True})
                return
            elif cmd_lower in ("no", "nope", "cancel", "keep it", "don't", "dont"):
                self._pending_task_delete = None
                action_ctx.clear_pending()
                resp = "Alright, task kept, Boss."
                jarvis_say(resp, Colors.YELLOW)
                self._record_turn(command, resp)
                return
            # Any other input — fall through and clear the pending state
            self._pending_task_delete = None
            action_ctx.clear_pending()

        # =======================================================================
        # LAYER -1b: YOUTUBE "PLAY IT" (intercept before everything)
        # =======================================================================
        if YouTubeSubscriptions.handle_play_it(cmd_lower):
            return
        
        # =======================================================================
        # LAYER 0: SPECIAL COMMANDS (Immediate intercept — no AI needed)
        # =======================================================================
        
        # # NEW: Check for logout command (behavior tracking)
        if BehaviorTracker.is_logout_command(cmd_lower):
            BehaviorTracker.handle_daily_end(self.memory)
            persistent_memory.on_shutdown(self.memory)
            jarvis_say("System going offline, good night Boss.", Colors.GREEN)
            self.running = False
            return
        
        # # NEW: Track command frequency (behavior tracking)
        BehaviorTracker.track_command(self.memory, command)
        
        # # NEW: Update last command in memory
        if self.memory:
            self.memory.last_command = command
            self.memory.save_memory()

        # Context Engine: log command + resolve vague/contextual references
        context_engine.log_command(command)
        proactive_intelligence.notify_command(command)

        # ── Contextual Intent Resolution Pipeline ────────────────────────────
        # Run BEFORE Layer 1 manual detection so contextual commands like
        # "open my last used app" or "continue coding" never reach open_app()
        # and fall through to Google search.
        _ctx_plan = context_engine.resolve_with_plan(cmd_lower)

        if _ctx_plan["intent"] != "passthrough":
            # This is a contextual command — handle it here, never fall through
            _resolved   = _ctx_plan["resolved"]
            _confidence = _ctx_plan["confidence"]
            _clarify    = _ctx_plan["clarify"]
            _fallback   = _ctx_plan["fallback"]

            # If context engine couldn't resolve, try persistent memory
            if (_fallback or not _resolved) and _ctx_plan["intent"] in ("workflow_restore", "contextual_open"):
                _pm_plan = persistent_memory.get_resume_plan()
                if _pm_plan.get("resolved") and not _pm_plan.get("fallback"):
                    _resolved   = _pm_plan["resolved"]
                    _confidence = _pm_plan["confidence"]
                    _fallback   = False
                    _clarify    = _pm_plan.get("clarify", [])

            if _fallback or not _resolved:
                # Low confidence or unresolvable — ask for clarification
                if _clarify:
                    opts = "\n".join(f"  {i+1}. {c}" for i, c in enumerate(_clarify))
                    jarvis_say(
                        f"I found a few recent sessions, Boss. Which one?\n{opts}",
                        Colors.CYAN
                    )
                else:
                    jarvis_say(
                        "I couldn't find a recent session to restore, Boss.",
                        Colors.YELLOW
                    )
                return

            if _confidence >= 0.8:
                # High confidence — execute directly
                snap = context_engine.get_context()
                ctx_hint = f" (from {_ctx_plan['source']})" if _ctx_plan.get("source") not in ("none", "keyword") else ""
                jarvis_say(f"Got it, Boss{ctx_hint}.", Colors.CYAN)
                command   = _resolved
                cmd_lower = _resolved.lower().strip()
                # Fall through to normal execution with the resolved command
            else:
                # Medium confidence — confirm before executing
                jarvis_say(
                    f"I think you mean '{_resolved}', Boss. Executing now.",
                    Colors.CYAN
                )
                command   = _resolved
                cmd_lower = _resolved.lower().strip()

        # -- Open / Launch / Start intercept ----------------------------------
        # Catches all "open X", "open X in browser", "launch X", "start X"
        # before the AI router — zero latency, no API call needed.
        if cmd_lower.startswith(("open ", "launch ", "start ")):
            _parsed     = CommandParser.parse_open(command)
            _target     = _parsed["app"]
            _browser    = _parsed["browser"]
            _is_browser = _parsed["force_browser"]
            _skip_files = _parsed["skip_files"]
            if _target:
                try:
                    from modules.launcher import LauncherOrchestrator
                    _result = LauncherOrchestrator.launch(
                        raw_command  = command,
                        target       = _target,
                        force_browser= _is_browser,
                        browser_name = _browser,
                        skip_files   = _skip_files,
                        memory       = self.memory,
                    )
                    jarvis_say(_result["feedback"], Colors.CYAN)
                    try:
                        shared_hud.mark_success() if _result["success"] else shared_hud.mark_error()
                    except Exception:
                        pass
                except Exception as _e:
                    logging.warning(f"Open intercept failed, falling back to AI: {_e}")
                    # Fall through to AI routing below
                else:
                    if self.memory:
                        if _browser:
                            BehaviorTracker.track_browser(self.memory, _browser)
                        if not SystemActions.is_url(_target):
                            BehaviorTracker.track_app(self.memory, _target)
                        self.memory.last_app = _target
                        self.memory.save_memory()
                    JarvisLogger.log_action({
                        "command": command, "intent": "open_app",
                        "success": True, "app": _target, "browser": _browser,
                    })
                    return

        # -- Media Control Intercept ------------------------------------------
        # Catches: pause, resume, play (as control), skip, next, previous
        # Must run BEFORE AI routing so these never reach the LLM.
        # Also handles context-resolved commands like "resume music" → "resume".
        _media_actions = ("pause", "resume", "skip", "next", "previous", "prev")
        if cmd_lower in _media_actions or any(
            cmd_lower.startswith(a + " ") for a in _media_actions
        ):
            _action = cmd_lower.split()[0]
            _success, _msg = MediaController.execute_control(_action, memory=self.memory)
            _feedback_map = {
                "pause":    "Pausing playback, Boss.",
                "resume":   "Resuming playback, Boss.",
                "skip":     "Skipping to next track, Boss.",
                "next":     "Skipping to next track, Boss.",
                "previous": "Going back to previous track, Boss.",
                "prev":     "Going back to previous track, Boss.",
            }
            if _success:
                jarvis_say(_feedback_map.get(_action, f"{_action.capitalize()} executed, Boss."), Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "media_control",
                                         "action": _action, "success": True})
            else:
                if "already" in _msg.lower():
                    jarvis_say(_msg, Colors.YELLOW)
                elif "no active media" in _msg.lower():
                    jarvis_say("No active media detected, Boss.", Colors.YELLOW)
                else:
                    jarvis_say(f"Could not {_action}: {_msg}", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "media_control",
                                         "action": _action, "success": False, "error": _msg})
            return

        # -- System Query Intercept -------------------------------------------
        # Catches common system/context questions before they reach the AI.
        # Uses live data from context_engine and psutil — zero latency, no API.

        # Active app / window
        _active_app_triggers = (
            "which app is open", "what app is open", "what is open",
            "what's open", "whats open", "which app is running",
            "what app is running", "what is running", "whats running",
            "what's running", "current app", "current application",
            "which app", "what app", "active app", "active window",
            "what window is open", "which window is open",
            "what are you showing", "what's on screen", "whats on screen",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _active_app_triggers):
            _snap = context_engine.get_context()
            if _snap and _snap.active_app:
                _app = _snap.active_app.replace(".exe", "").title()
                if _snap.browser_tab:
                    jarvis_say(f"{_app} is open — currently on '{_snap.browser_tab}'.", Colors.CYAN)
                elif _snap.active_window:
                    jarvis_say(f"{_app} is open — '{_snap.active_window}'.", Colors.CYAN)
                else:
                    jarvis_say(f"{_app} is the active application.", Colors.CYAN)
            else:
                jarvis_say("I can't detect the active window right now.", Colors.YELLOW)
            return

        # Time
        _time_triggers = (
            "what time is it", "what's the time", "whats the time",
            "current time", "tell me the time", "time please", "time?",
            "what time", "the time",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _time_triggers):
            jarvis_say(SystemActions.get_time_info("time"), Colors.CYAN)
            return

        # System health / self-healing status
        _health_triggers = (
            "system health", "system status", "health status",
            "service status", "show health", "diagnostics",
            "self healing status", "watchdog status",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _health_triggers):
            try:
                status = self_healing.get_status()
                services = status.get("services", {})
                res = status.get("resources", {})
                lines = [
                    f"System: {'SAFE MODE' if status['safe_mode'] else 'NORMAL'}",
                    f"CPU: {res.get('cpu', 0)}%  RAM: {res.get('ram', 0)}%",
                ]
                for svc, h in services.items():
                    lines.append(
                        f"{svc}: {h['status'].upper()} "
                        f"(restarts: {h['restart_count']})"
                    )
                jarvis_say("\n".join(lines), Colors.CYAN)
            except Exception as _e:
                jarvis_say(f"Could not retrieve health status: {_e}", Colors.RED)
            return

        # Action context status
        if cmd_lower in ("context status", "action context", "pending action", "what's pending"):
            st = action_ctx.status()
            p  = st["pending"]
            c  = st["context"]
            lines = []
            if p["type"]:
                lines.append(f"Pending: {p['type']} → {p['target']} ({p['age_seconds']}s old)")
            else:
                lines.append("No pending action.")
            if c["active_app"]:
                lines.append(f"Active app: {c['active_app']}")
            if c["active_media"]:
                lines.append(f"Active media: {c['active_media']}")
            if c["last_sender"]:
                lines.append(f"Last sender: {c['last_sender']}")
            jarvis_say("\n".join(lines), Colors.CYAN)
            return

        # Date
        _date_triggers = (
            "what's the date", "whats the date", "what date is it",
            "today's date", "todays date", "current date", "what day is it",
            "what day", "today is", "what is today",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _date_triggers):
            jarvis_say(SystemActions.get_time_info("date"), Colors.CYAN)
            return

        # Battery
        _battery_triggers = (
            "battery", "battery level", "battery status", "how much battery",
            "battery percentage", "battery percent", "charge level",
            "how charged", "is it charging", "charging status",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _battery_triggers):
            _snap = context_engine.get_context()
            if _snap and _snap.battery is not None:
                _chg = " (charging)" if _snap.charging else ""
                jarvis_say(f"Battery is at {_snap.battery}%{_chg}.", Colors.CYAN)
            else:
                try:
                    import psutil as _ps
                    _b = _ps.sensors_battery()
                    if _b:
                        _chg = " (charging)" if _b.power_plugged else ""
                        jarvis_say(f"Battery is at {int(_b.percent)}%{_chg}.", Colors.CYAN)
                    else:
                        jarvis_say("Battery info not available.", Colors.YELLOW)
                except Exception:
                    jarvis_say("Battery info not available.", Colors.YELLOW)
            return

        # CPU / RAM
        _cpu_triggers = (
            "cpu usage", "cpu load", "processor usage", "how much cpu",
            "cpu percent", "cpu status",
        )
        _ram_triggers = (
            "ram usage", "memory usage", "how much ram", "ram status",
            "memory status", "ram percent",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _cpu_triggers):
            _snap = context_engine.get_context()
            _cpu = _snap.cpu if _snap and _snap.cpu is not None else None
            if _cpu is None:
                try:
                    import psutil as _ps
                    _cpu = _ps.cpu_percent(interval=0.5)
                except Exception:
                    pass
            if _cpu is not None:
                jarvis_say(f"CPU is at {_cpu}%.", Colors.CYAN)
            else:
                jarvis_say("CPU info not available.", Colors.YELLOW)
            return

        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _ram_triggers):
            _snap = context_engine.get_context()
            _ram = _snap.ram if _snap and _snap.ram is not None else None
            if _ram is None:
                try:
                    import psutil as _ps
                    _ram = _ps.virtual_memory().percent
                except Exception:
                    pass
            if _ram is not None:
                jarvis_say(f"RAM usage is at {_ram}%.", Colors.CYAN)
            else:
                jarvis_say("RAM info not available.", Colors.YELLOW)
            return

        # What song is playing
        _song_triggers = (
            "what song is playing", "what's playing", "whats playing",
            "current song", "which song", "what music is playing",
            "what's on", "whats on", "now playing",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _song_triggers):
            _snap = context_engine.get_context()
            if _snap and _snap.media_playing and _snap.media_title:
                jarvis_say(f"Currently playing: {_snap.media_title}.", Colors.CYAN)
            elif _snap and _snap.media_title:
                jarvis_say(f"Last track: {_snap.media_title} (paused).", Colors.CYAN)
            else:
                jarvis_say("Nothing is playing right now.", Colors.YELLOW)
            return

        # -- Task Reminder System ----------------------------------------------

        # "set tasks for tomorrow / today / DD-MM-YYYY"
        _set_task_triggers = ("set tasks for", "set task for", "add tasks for", "add task for")
        if any(cmd_lower.startswith(t) for t in _set_task_triggers):
            # Extract date portion
            for trigger in _set_task_triggers:
                if cmd_lower.startswith(trigger):
                    raw_date = cmd_lower[len(trigger):].strip()
                    break
            date_str = TaskReminder.parse_date(raw_date)
            if not date_str:
                jarvis_say("Invalid date format, Boss. Try: set tasks for tomorrow, today, or DD-MM-YYYY.", Colors.RED)
                return

            # Human-readable label for feedback
            today_str = BehaviorTracker.get_today_date()
            from datetime import timedelta
            tomorrow_str = (datetime.strptime(today_str, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
            if date_str == today_str:
                date_label = "today"
            elif date_str == tomorrow_str:
                date_label = "tomorrow"
            else:
                # Display as DD-MM-YYYY
                d = datetime.strptime(date_str, "%Y-%m-%d")
                date_label = d.strftime("%d-%m-%Y")

            jarvis_say(f"Alright Boss. Enter tasks one by one. Say \"done\" when finished.", Colors.CYAN)

            tasks_text = []
            task_num = 1
            while True:
                raw = live_input(f"  {Colors.YELLOW}Task {task_num} > {Colors.END}").strip()
                if not raw:
                    continue
                if raw.lower() == "done":
                    break
                tasks_text.append(raw)
                print(f"  {Colors.GREEN}✓ Added: {raw}{Colors.END}")
                task_num += 1

            if tasks_text:
                count = TaskReminder.add_tasks(self.memory, tasks_text, date_str)
                jarvis_say(
                    f"Done Boss. {count} task{'s' if count != 1 else ''} scheduled for {date_label}. "
                    f"I will remind you {'tomorrow' if date_label == 'tomorrow' else 'on ' + date_label if date_label not in ('today',) else 'today'}.",
                    Colors.GREEN
                )
                JarvisLogger.log_action({"intent": "set_tasks", "date": date_str, "count": count, "success": True})
            else:
                jarvis_say("No tasks recorded, Boss.", Colors.YELLOW)
            return

        # "show tasks" / "list tasks" / "my tasks"
        if cmd_lower in ("show tasks", "list tasks", "my tasks", "show my tasks",
                         "pending tasks", "what are my tasks", "tasks"):
            pending = TaskReminder.get_pending_tasks(self.memory)
            if not pending:
                jarvis_say("No pending tasks for today, Boss.", Colors.CYAN)
            else:
                TaskReminder.announce_pending_tasks(self.memory)
            return

        # "task N is done" / "task-N is done" / "task N done" / "mark task N done"
        _task_done_match = re.match(
            r'(?:mark\s+)?task[\s\-](\d+)(?:\s+is)?\s+done', cmd_lower
        )
        if _task_done_match:
            idx = int(_task_done_match.group(1))
            pending = TaskReminder.get_pending_tasks(self.memory)
            if idx < 1 or idx > len(pending):
                jarvis_say("I couldn't find that task, Boss.", Colors.RED)
                return
            task = pending[idx - 1]
            # Ask for confirmation before deleting
            self._pending_task_delete = {"id": task["id"], "text": task["text"]}
            confirm_msg = f"So Boss, \"{task['text']}\" is done, right? Should I remove it from task reminders?"
            jarvis_say(confirm_msg, Colors.CYAN)
            self._record_turn(command, confirm_msg)

            # Register in action_ctx so "yes" / "confirm" resolves it
            _task_ref = task  # capture for closure
            def _task_delete_execute(action: PendingAction) -> tuple:
                TaskReminder.delete_task_by_id(self.memory, action.payload["task_id"])
                return True, f"Task '{action.target}' deleted, Boss."
            action_ctx.set_pending(PendingAction(
                type=ActionType.TASK_CONFIRMATION,
                target=task["text"],
                payload={"task_id": task["id"]},
                source="task_reminder",
                description=f"Delete task: {task['text']}",
                execute_fn=_task_delete_execute,
                confidence=0.97,
            ))
            return

        # -- Routine Engine ----------------------------------------------------
        if cmd_lower.startswith("set routine"):
            routine_name = cmd_lower.replace("set routine", "").strip()
            if not routine_name:
                jarvis_say("Please give the routine a name. Example: set routine work mode", Colors.YELLOW)
                return

            # Check if routine already exists
            if self.routine_engine.exists(routine_name):
                jarvis_say(f"Routine '{routine_name.title()}' already exists. Use 'update routine {routine_name}' to modify it.", Colors.YELLOW)
                return

            jarvis_say(f"Creating routine '{routine_name.title()}'. Enter commands one by one. Type done when finished.", Colors.CYAN)
            print(f"        Type {Colors.BOLD}'done'{Colors.END}{Colors.CYAN} when finished.{Colors.END}")

            steps = []
            step_num = 1
            while True:
                raw = live_input(f"  {Colors.YELLOW}Step {step_num} > {Colors.END}").strip()
                if not raw:
                    continue
                if raw.lower() == "done":
                    break
                steps.append({"cmd": raw, "delay": 1})
                print(f"  {Colors.GREEN}✓ Added: {raw}{Colors.END}")
                step_num += 1

            if steps:
                success, message = self.routine_engine.create(routine_name, steps, overwrite=False)
                if success:
                    jarvis_say(f"Routine '{routine_name.title()}' created with {len(steps)} step(s), Boss.", Colors.GREEN)
                    JarvisLogger.log_action({"intent": "set_routine", "name": routine_name, "steps": len(steps), "success": True})
                else:
                    jarvis_say(f"Could not create routine: {message}", Colors.RED)
            else:
                jarvis_say("No steps recorded. Routine not saved.", Colors.YELLOW)
            return

        if cmd_lower.startswith("activate"):
            routine_name = cmd_lower.replace("activate", "").strip()
            if not routine_name:
                names = self.routine_engine.list_routines()
                if names:
                    jarvis_say(f"Available routines: {', '.join(names)}", Colors.CYAN)
                else:
                    jarvis_say("No routines saved yet, Boss.", Colors.YELLOW)
                return

            found = self.routine_engine.execute(routine_name, engine=self, memory=self.memory)
            if not found:
                jarvis_say(f"No routine named '{routine_name.title()}' found, Boss.", Colors.RED)
                names = self.routine_engine.list_routines()
                if names:
                    jarvis_say(f"Available routines: {', '.join(names)}", Colors.CYAN)
            JarvisLogger.log_action({"intent": "activate_routine", "name": routine_name, "success": found})
            return

        if cmd_lower.startswith("list routines"):
            names = self.routine_engine.list_routines()
            if names:
                jarvis_say("Saved routines:", Colors.CYAN)
                for n in names:
                    routine = self.routine_engine.read(n)
                    if routine:
                        steps = routine.get("steps", [])
                        print(f"  {Colors.YELLOW}• {n}{Colors.END} — {len(steps)} step(s)")
            else:
                jarvis_say("No routines saved yet, Boss.", Colors.YELLOW)
            return

        if cmd_lower.startswith("delete routine") or cmd_lower.startswith("remove routine"):
            routine_name = cmd_lower.replace("delete routine", "").replace("remove routine", "").strip()
            if not routine_name:
                jarvis_say("Please specify which routine to delete.", Colors.YELLOW)
                return
            
            success, message = self.routine_engine.delete(routine_name)
            if success:
                jarvis_say(f"Routine '{message}' deleted successfully, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "delete_routine", "name": routine_name, "success": True})
            else:
                jarvis_say(f"No routine named '{routine_name.title()}' found, Boss.", Colors.RED)
                names = self.routine_engine.list_routines()
                if names:
                    jarvis_say(f"Available routines: {', '.join(names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "delete_routine", "name": routine_name, "success": False})
            return

        # -- Routine editing (fuzzy matching) ----------------------------------
        remove_pattern = r'remove\s+"([^"]+)"\s+from\s+(?:routine\s+)?(.+)'
        remove_match = re.search(remove_pattern, cmd_lower)
        if remove_match:
            query = remove_match.group(1).strip()
            routine_name = remove_match.group(2).strip()
            
            success, message = self.routine_engine.remove_step_by_text(routine_name, query)
            if success:
                jarvis_say(f"Removed step '{message}' from {routine_name.title()}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "remove_step", "routine": routine_name, "step": message, "success": True})
            else:
                jarvis_say(f"Could not remove step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.routine_engine.list_routines()
                    if names:
                        jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "remove_step", "routine": routine_name, "success": False})
            return

        update_pattern = r'update\s+"([^"]+)"\s+to\s+"([^"]+)"\s+in\s+(?:routine\s+)?(.+)'
        update_match = re.search(update_pattern, cmd_lower)
        if update_match:
            old_query = update_match.group(1).strip()
            new_cmd = update_match.group(2).strip()
            routine_name = update_match.group(3).strip()
            
            success, message = self.routine_engine.update_step_by_text(routine_name, old_query, new_cmd)
            if success:
                jarvis_say(f"Updated step to '{message}' in {routine_name.title()}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "update_step", "routine": routine_name, "new_cmd": message, "success": True})
            else:
                jarvis_say(f"Could not update step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.routine_engine.list_routines()
                    if names:
                        jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "update_step", "routine": routine_name, "success": False})
            return

        add_pattern = r'add\s+"([^"]+)"\s+to\s+(?:routine\s+)?(.+)'
        add_match = re.search(add_pattern, cmd_lower)
        if add_match:
            new_cmd = add_match.group(1).strip()
            routine_name = add_match.group(2).strip()
            
            success, message = self.routine_engine.add_step_by_text(routine_name, new_cmd)
            if success:
                jarvis_say(f"Added new step '{message}' to {routine_name.title()}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "add_step", "routine": routine_name, "step": message, "success": True})
            else:
                jarvis_say(f"Could not add step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.routine_engine.list_routines()
                    if names:
                        jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "add_step", "routine": routine_name, "success": False})
            return

        # -- Scheduler ---------------------------------------------------------
        if cmd_lower.startswith("schedule "):
            rest = command[len("schedule "):].strip()
            
            # # NEW: Use flexible parser that extracts task, day, and time regardless of order
            task_command, days_csv, day_keyword, time_str, original = SchedulerEngine._parse_schedule_flexible(rest)
            
            if not task_command or not time_str:
                jarvis_say("Usage: schedule <command> [day] [time] (flexible order)", Colors.YELLOW)
                jarvis_say("Examples:", Colors.YELLOW)
                jarvis_say("  • schedule youtube saturday at 12:15", Colors.CYAN)
                jarvis_say("  • schedule youtube at saturday 12:15", Colors.CYAN)
                jarvis_say("  • schedule youtube on saturday at 12:15", Colors.CYAN)
                jarvis_say("  • schedule youtube saturday 12:15", Colors.CYAN)
                jarvis_say("  • schedule play lofi everyday at 21:00", Colors.CYAN)
                return

            # Use first 40 chars of task as label
            task_label = task_command[:40]

            ok, result = SchedulerEngine.schedule(
                task_label, time_str, task_command,
                days=days_csv, day_keyword=day_keyword
            )

            if ok:
                parsed = SchedulerEngine._parse_time(time_str)
                if day_keyword in ("everyday", "every day", "daily"):
                    feedback = f"Scheduled daily at {parsed}, Boss."
                elif days_csv and day_keyword:
                    feedback = f"Scheduled for {day_keyword} at {parsed}, Boss."
                elif days_csv:
                    feedback = f"Scheduled for {days_csv.replace(',', ', ')} at {parsed}, Boss."
                else:
                    feedback = f"Task scheduled — '{task_command}' will run at {parsed}, Boss."
                jarvis_say(feedback, Colors.GREEN)
                JarvisLogger.log_action({
                    "intent": "schedule_task", "command": task_command,
                    "time": parsed, "days": days_csv or "once",
                    "task": result, "success": True
                })
            else:
                jarvis_say(f"Could not schedule task — {result}", Colors.RED)
                JarvisLogger.log_action({
                    "intent": "schedule_task", "command": task_command,
                    "time": time_str, "success": False, "error": result
                })
            return

        if cmd_lower.startswith("delete scheduled"):
            task_name = command[len("delete scheduled"):].strip()
            if not task_name:
                tasks = SchedulerEngine.list_tasks()
                if tasks:
                    jarvis_say("Scheduled tasks:", Colors.CYAN)
                    for t in tasks:
                        print(f"  {Colors.YELLOW}• {t}{Colors.END}")
                    jarvis_say("Usage: delete scheduled <name>", Colors.YELLOW)
                else:
                    jarvis_say("No scheduled tasks found, Boss.", Colors.YELLOW)
                return

            ok, result = SchedulerEngine.delete(task_name)
            if ok:
                jarvis_say(f"Scheduled task '{task_name}' deleted, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "delete_scheduled", "task": task_name, "success": True})
            else:
                jarvis_say(f"Could not delete task — {result}", Colors.RED)
                JarvisLogger.log_action({"intent": "delete_scheduled", "task": task_name,
                                         "success": False, "error": result})
            return

        if cmd_lower.startswith("list scheduled"):
            tasks = SchedulerEngine.list_tasks()
            if tasks:
                jarvis_say("Scheduled JARVIS tasks:", Colors.CYAN)
                for t in tasks:
                    print(f"  {Colors.YELLOW}• {t}{Colors.END}")
            else:
                jarvis_say("No scheduled tasks found, Boss.", Colors.YELLOW)
            return

            return

        # -- Weather intercept: catch weather queries before generic search -----
        if any(w in cmd_lower for w in ["weather", "temperature", "forecast", "humidity", "rain today", "sunny today"]):
            import re as _re
            loc_match = _re.search(r"(?:in|at|for)\s+([a-zA-Z\s]+?)(?:\s+today|\s+now|\s+tomorrow|$)", cmd_lower)
            location = loc_match.group(1).strip() if loc_match else os.getenv("DEFAULT_CITY", "")
            response = SystemActions.get_weather_info(location)
            jarvis_say(response, Colors.GREEN)
            return

        # -- Search intercept (only reached if NOT a manual/media command) -----
        if SearchManager.is_search_query(cmd_lower):
            # Run AI routing FIRST to check if this is a query that needs URL automation
            ai_data_pre = IntentRouter.route(command)
            if QueryAutomation.should_automate(ai_data_pre):
                # Let it fall through to LAYER 2 for QueryAutomation to handle
                pass
            else:
                jarvis_say("Searching the web, Boss...", Colors.CYAN)
                response = SearchManager.answer_with_realtime(command)
                jarvis_say(response, Colors.MAGENTA)
                action_ctx.update_ctx(last_search_query=command)
                JarvisLogger.log_action({"command": command, "intent": "web_search", "success": True})
                return

        # =======================================================================
        # LAYER 2: AI ROUTING (ONLY IF NOT A MANUAL COMMAND)
        # =======================================================================
        
        # For everything else: AI Intent Router
        response = None
        action_to_take = None
        query_to_automate = None
        
        with LoadingAnimation():
            ai_data = IntentRouter.route(command)
            
            # # NEW: Query Automation - Check if this is an information query
            if QueryAutomation.should_automate(ai_data):
                query_to_automate = ai_data
            elif ai_data.get("type") == "command" and ai_data.get("confidence", 0) > 60:
                action_to_take = ai_data
            elif ai_data.get("type") == "chat":
                response = ChatManager.generate_ai_response(command, self._build_ai_context())
            else:
                fast = ChatManager.get_fast_response(command)
                response = fast if fast else ChatManager.generate_ai_response(command, self._build_ai_context())
        
        # # NEW: Execute query automation (opens relevant platforms)
        if query_to_automate:
            entities   = query_to_automate.get("entities", {})
            query_text = entities.get("query_text", command)
            intent_type_q = query_to_automate.get("intent_type", "").lower()
            domain_q = QueryAutomation._detect_domain(query_text)

            jarvis_say("Let me get that for you, Boss...", Colors.CYAN)

            # Always fetch live data — never fall back to AI guessing for
            # real-time queries (sports, weather, news, finance, politics).
            live_response = SearchManager.answer_with_realtime(query_text)

            if live_response and "INSUFFICIENT_DATA" not in live_response:
                jarvis_say(live_response, Colors.GREEN)
                shared_hud.update_answer(live_response)
            else:
                # Live data unavailable — tell the user and open sources anyway
                jarvis_say(
                    "Couldn't verify live data right now, Boss. Opening sources for you.",
                    Colors.YELLOW
                )
                shared_hud.update_answer("Live data unavailable.")

            # Always open platforms for real-time domains so the user has a
            # trusted source even when the AI answer was insufficient.
            should_open = query_to_automate.get("open_platforms", True)
            if intent_type_q == "real_time":
                should_open = True   # override — real-time always opens

            if should_open:
                time.sleep(0.8)
                QueryAutomation.execute_automation(query_to_automate, memory=self.memory)

            JarvisLogger.log_action({
                "command":      command,
                "intent":       "query_automation_with_answer",
                "intent_type":  intent_type_q,
                "domain":       domain_q,
                "live_data_ok": bool(live_response and "INSUFFICIENT_DATA" not in live_response),
                "success":      True,
            })
        elif action_to_take:
            ActionExecutor.execute(self.current_context, command, ai_data=action_to_take, memory=self.memory)
        elif response:
            jarvis_say(response)
            self._record_turn(command, response)
            if ai_data.get("type") == "chat":
                JarvisLogger.log_action({"command": command, "intent": "chat", "success": True})
            try:
                shared_hud.mark_success()
            except Exception:
                pass
        else:
            # Final fallback — check if this needs real-time data even though
            # it didn't hit the search intercept (e.g. "bitcoin price", "ipl score")
            if SearchManager.needs_realtime(command):
                jarvis_say("Fetching that for you, Boss...", Colors.CYAN)
                rt_response = SearchManager.answer_with_realtime(command)
                if rt_response and "INSUFFICIENT_DATA" not in rt_response:
                    jarvis_say(rt_response, Colors.GREEN)
                    self._record_turn(command, rt_response)
                else:
                    jarvis_say(
                        "Couldn't verify live data right now, Boss. Try searching directly.",
                        Colors.YELLOW
                    )
                JarvisLogger.log_action({"command": command, "intent": "realtime_answer", "success": True})
            else:
                fallback = ChatManager.generate_ai_response(command, self._build_ai_context())
                jarvis_say(fallback)
                self._record_turn(command, fallback)
                JarvisLogger.log_action({"command": command, "intent": "chat_fallback", "success": True})

        # Post-execution suggestion (AI-routed commands)
        if action_to_take or query_to_automate:
            _ai_intent = ai_data.get("intent", "none") if ai_data else "none"
            _ai_entities = ai_data.get("entities", {}) if ai_data else {}
            _suggestion = SuggestionEngine.generate(self.memory, _ai_intent, _ai_entities)
            if _suggestion:
                jarvis_say(format_suggestion(_suggestion), Colors.MAGENTA)

        JarvisLearner.update_preferences_from_logs(self.memory)

    def start(self):
        self.running = True
        logging.debug("Hybrid Engine online (Privacy Mode).")

    def stop(self):
        self.running = False

def live_input(prompt):
    """# UPDATED: Custom Windows input with live syntax highlighting and Voice Support."""
    input_str = ""
    
    def redraw():
        color = Colors.MAGENTA
        # Highlight based on manual keywords
        if any(input_str.lower().startswith(kw) for kw in ActionExecutor.MANUAL_KEYWORDS):
            color = Colors.BLUE
        elif input_str.lower() in ['exit', 'quit']:
            color = Colors.ORANGE
        
        # Clear line and redraw with prompt and colored input
        sys.stdout.write('\r' + ' ' * (len(prompt) + len(input_str) + 30) + '\r')
        sys.stdout.write(prompt + color + input_str + Colors.END)
        sys.stdout.flush()

    redraw() # Show initial prompt
    
    while True:
        char = msvcrt.getch()
        
        if char == b'\r': # Enter
            if input_str.lower().strip() == "voice":
                from modules.voice_input import voice_manager
                voice_text = voice_manager.capture_blocking()
                sys.stdout.write('\r' + ' ' * 100 + '\r' + prompt)
                if voice_text:
                    input_str = voice_text
                    redraw()
                    continue
                else:
                    input_str = ""
                    redraw()
                    continue
            
            sys.stdout.write('\n')
            return input_str
            
        elif char == b'\x0c': # Ctrl+L for Voice
            from modules.voice_input import voice_manager
            voice_text = voice_manager.capture_blocking()
            sys.stdout.write('\r' + ' ' * 100 + '\r' + prompt)
            if voice_text: input_str = voice_text
            redraw()
            continue

        elif char == b'\x1b': # ESC to clear
            sys.stdout.write('\r' + ' ' * (len(prompt) + len(input_str) + 20) + '\r' + prompt)
            input_str = ""
            sys.stdout.flush()
            continue

        elif char == b'\x08': # Backspace
            if len(input_str) > 0:
                input_str = input_str[:-1]
                redraw()
        elif char == b'\x03': # Ctrl+C
            raise KeyboardInterrupt
        else:
            try:
                input_str += char.decode('utf-8')
                redraw()
            except: pass

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="J.A.R.V.I.S. Hybrid AI Engine")
    parser.add_argument(
        "--run",
        metavar="COMMAND",
        help="Execute a single JARVIS command and exit (used by scheduled tasks)."
    )
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Disable voice output (silent / headless mode)."
    )
    args = parser.parse_args()

    # # NEW: Silence voice in headless/scheduled mode or when explicitly disabled
    if args.no_voice or args.run:
        _tts_state["enabled"] = False

    # # NEW: Headless / scheduled mode — execute one command and exit immediately.
    #         Windows Task Scheduler invokes this path; no terminal UI is needed.
    if args.run:
        logging.debug(f"Scheduled execution: '{args.run}'")
        _jarvis = JarvisEngine()
        _jarvis.start()
        try:
            _jarvis.handle_command(args.run)
        except Exception as e:
            logging.error(f"Scheduled command failed: {e}")
        sys.exit(0)

    # -- Interactive mode (normal launch) -------------------------------------
    jarvis = JarvisEngine()
    jarvis.start()

    # ── Centralized Startup Orchestration Pipeline ────────────────────────────
    # Replaces the old ad-hoc startup_sequence() / run_briefing() calls.
    # Executes all 13 startup phases in strict order with completion-aware
    # synchronization, speech locking, and deferred output delivery.
    # Removes all race conditions between boot greeting, briefing, behavior
    # tracking, persistent memory, proactive intelligence, and context alerts.
    from core.startup_orchestrator import startup_orchestrator
    from core.startup_guard import remove_guard
    startup_orchestrator.run(jarvis)
    remove_guard()   # restore original jarvis_say() — zero overhead from here on
    
    try:
        while True:
            user_input = live_input(f"{Colors.BOLD}INPUT > {Colors.END}").strip()
            if user_input.lower() in ['exit', 'quit']:
                farewell = "System going offline, have a great day ahead Boss."
                print("\n" + "="*50)
                print(f"  {Colors.RED}{Colors.BOLD}{farewell}{Colors.END}")
                print("="*50 + "\n")
                persistent_memory.on_shutdown(jarvis.memory)
                speak(farewell)
                # Wait for farewell to finish speaking before exit
                time.sleep(4)
                break
            if user_input: 
                jarvis.handle_command(user_input)
                # Check if logout command was issued (e.g., "goodnight jarvis")
                if not jarvis.running:
                    # Logout command already displayed its message, just exit
                    time.sleep(2)  # Brief pause for voice to finish
                    break
    except KeyboardInterrupt:
        jarvis.stop()
