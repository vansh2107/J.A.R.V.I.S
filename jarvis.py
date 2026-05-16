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
from interfaces.loading_animation import LoadingAnimation

# # NEW: Memory System
from memory.persistent_memory import JarvisMemory

# # NEW: Logging System
from utilities.logger import JarvisLogger

# # NEW: Basic Learning System
from awareness.learner import JarvisLearner


# # NEW: Behavior & Habit Tracking Module
from awareness.behavior_tracker import BehaviorTracker


# Context classes removed per user request

# ==============================================================================
# TASK REMINDER SYSTEM
# ==============================================================================

from awareness.reminders import TaskReminder


# ==============================================================================
# POST-EXECUTION SUGGESTION ENGINE
# ==============================================================================

from orchestration.suggestion_engine import SuggestionEngine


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

from integrations.translator import TranslationEngine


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


from cognition.data_analyzer import DataAnalyzer


# # NEW: Rate Limiting System
from trust.rate_limiter import RateLimiter

# # NEW: Grok AI Intent Router
from cognition.intent_router import IntentRouter


# # NEW: Query Automation System
from execution.query_automation import QueryAutomation

# # NEW: Real-Time Search & News System
from integrations.search_api import SearchManager

from interfaces.chat_manager import ChatManager


# # NEW: Voice Input System
from interfaces.voice_manager import VoiceManager

from execution.media_search import MediaSearcher

from memory.app_cache import LocalAppCache


from execution.file_opener import FileOpener


from execution.system_actions import SystemActions


# ============================================================
# COMMAND PARSER — Clean Intent Extraction
# ============================================================

from cognition.command_parser import CommandParser


# ==============================================================================
# WHATSAPP MESSENGER — Web-based reliable messaging via WhatsApp Web
# ==============================================================================

from execution.whatsapp_messenger import WhatsAppMessenger



from execution.media_controller import MediaController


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


from execution.action_executor import ActionExecutor





# # NEW: Routine Engine — define and execute multi-step command sequences
from orchestration.routine_engine import RoutineEngine


# # NEW: Scheduler Engine — delegates to Windows Task Scheduler (schtasks)
#         JARVIS does NOT need to stay running for scheduled tasks to fire.
from orchestration.scheduler import SchedulerEngine


# ==============================================================================
# DAILY BRIEFING — runs once per day on first launch
# ==============================================================================

# ==============================================================================
# YOUTUBE SUBSCRIPTION UPDATES
# ==============================================================================

from awareness.youtube_subscriptions import YouTubeSubscriptions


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

from awareness.whatsapp_intelligence import WhatsAppIntelligence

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