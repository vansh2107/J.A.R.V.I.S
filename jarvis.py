import pygetwindow as gw
import psutil
import pyautogui
import time
import logging
import os
import re
import urllib.parse
import threading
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
from integrations.google.service import google_services as _gservices
from integrations.google.commands import google_command_layer as _google_command_layer
from modules.action_context import action_ctx, ActionType, PendingAction
from core import self_healing
from datetime import datetime
from typing import Optional, Tuple, Dict, List
from dotenv import load_dotenv

from jarvis_hud import JarvisHUD
from config import Config
shared_hud = JarvisHUD()
_engine_instance = None
rate_limiter = None

# Suppress all Python warnings
warnings.filterwarnings("ignore")

# Load environment variables
load_dotenv()

try:
    import sys as _sys
    _sys.stdout.reconfigure(encoding='utf-8')
    _sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

# ==============================================================================
# MODULE-LEVEL CONSTANTS
# ==============================================================================

# Supported browsers and platforms (single source of truth)
SUPPORTED_BROWSERS  = Config.SUPPORTED_BROWSERS
SUPPORTED_PLATFORMS = Config.SUPPORTED_PLATFORMS
WEB_APPS = Config.WEB_APPS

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

import core.speech_engine as _se

_tts_state = _se._tts_state
_speech_queue = _se._speech_queue
_active_speech_process = _se._active_speech_process

# Startup resume suggestion — set by StartupOrchestrator._deliver_resume_context()
# so JarvisEngine can seed conversation history with it.
_startup_resume_suggestion: str = ""


def speak(text: str, voice: str = "male"):
    """Enqueue text for sequential speech via Windows SAPI (PowerShell)."""
    clean = re.sub(r'\x1b\[[0-9;]*m', '', text).strip()
    if not clean:
        return

    if len(clean) > 1500:
        clean = clean[:1500] + "..."

    _se.speak(clean, voice)


def speak_female(text: str):
    """Shorthand to enqueue a female voice speech sentence."""
    _se.speak(text, voice="female")


def mute_voice():
    """Instantly mute all speech and clear the pending queue."""
    _se.mute_voice()


def unmute_voice():
    """Restore speech output."""
    _se.unmute_voice()


def _norm_phrase(text: str) -> str:
    """Canonical form of a short command/reply for confirmation-phrase matching
    (lowercase, punctuation collapsed, whitespace squeezed). Shared vocabulary
    lives in utilities.confirm_phrases so every confirmation channel agrees."""
    from utilities.confirm_phrases import normalize
    return normalize(text)


# ── Terminal vs. dashboard split ─────────────────────────────────────────────
# By default the terminal is for LOGS only: the conversation (what the user and
# JARVIS say) lives on the web dashboard. Set JARVIS_TERMINAL_ECHO=1 to restore
# printing the conversation to the terminal too (useful for headless runs).
_TERMINAL_ECHO = os.getenv("JARVIS_TERMINAL_ECHO", "").strip().lower() in ("1", "true", "yes")


def _print_conversation(prefix: str, text: str, color: str = "") -> None:
    """Emit one conversation line. Always mirrors to the dashboard bus; prints
    to the terminal only when JARVIS_TERMINAL_ECHO is enabled."""
    try:
        from core.conversation_bus import conversation_bus as _conv_bus
        if prefix == "JARVIS":
            _conv_bus.publish_jarvis(text)
        else:
            _conv_bus.publish_user(text)
    except Exception:
        pass
    if _TERMINAL_ECHO:
        print(f"{prefix}: {color}{text}{Colors.END if color else ''}")


def jarvis_say(text: str, color: str = "", voice: str = "male"):
    """Single entry-point for all JARVIS user-facing responses.
    Sends the reply to the web dashboard's conversation channel and speaks it.
    The terminal shows only logs by default (see JARVIS_TERMINAL_ECHO).
    Unicode text (Chinese, Japanese, Hindi, etc.) is preserved as-is;
    any character the terminal truly cannot render is replaced with '?'
    rather than raising an exception.
    """
    # Normalise to str — guard against accidental non-str input
    safe_text = str(text)
    _print_conversation("JARVIS", safe_text, color)
    # The reply is out, so the "typing" indicator can be cleared.
    try:
        from core.conversation_bus import conversation_bus as _conv_bus
        _conv_bus.publish_typing(False)
    except Exception:
        pass
    speak(safe_text, voice)


class JarvisOutputSink:
    """Concrete OutputSink owned by the jarvis.py composition root."""

    def say(self, text: str, color: str = "", *, voice: str = "male") -> None:
        jarvis_say(text, color, voice=voice)

    def say_sync(self, text: str, color: str = "", *, voice: str = "male") -> None:
        jarvis_say_sync(text, color, voice=voice)


# Default OutputSink instance for JarvisEngine to inject into subsystems.
default_output_sink = JarvisOutputSink()


def _wait_for_tts_drain(timeout: float = 90.0) -> None:
    """Block the calling thread until the speech queue is empty and TTS is idle."""
    _se.wait_for_tts_drain(timeout)


def jarvis_say_sync(text: str, color: str = "", voice: str = "male") -> None:
    """Like jarvis_say() but BLOCKS until TTS finishes before returning."""
    safe_text = str(text)
    _print_conversation("JARVIS", safe_text, color)
    speak(safe_text, voice)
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

# Add FRIDAY/ to sys.path so friday_core package resolves correctly
import sys as _sys, os as _os
_friday_dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "FRIDAY")
if _friday_dir not in _sys.path:
    _sys.path.insert(0, _friday_dir)
from friday_core.agent import FridayAgent  # type: ignore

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


import core.briefing_engine as _be


def daily_briefing(memory: "JarvisMemory"):
    """Deliver the structured daily briefing in strict sequential order.

    Delegates to core/briefing_engine.py.
    """
    _be.daily_briefing(memory, jarvis_say_sync)


# ==============================================================================
# WHATSAPP MESSAGE INTELLIGENCE
# ==============================================================================

from awareness.whatsapp_intelligence import WhatsAppIntelligence

    # ── Unread chat scraping ──────────────────────────────────────────────────


class JarvisEngine:
    """Coordinating engine for JARVIS."""

    def __init__(self):
        global _engine_instance
        _engine_instance = self
        # ── STARTUP GUARD: Install FIRST — before anything can call jarvis_say() ──
        # Intercepts all jarvis_say() calls during __init__ and defers them
        # to the StartupOrchestrator queue. Prevents race conditions where
        # BehaviorTracker, persistent_memory, and proactive_intelligence all
        # speak simultaneously before the boot greeting has even finished.
        from core.startup_guard import install_guard
        install_guard()

        self.memory = JarvisMemory.get_instance()
        self.output_sink = default_output_sink
        # NEW: Set global rate limiter for static AI classes
        global rate_limiter
        rate_limiter = RateLimiter(self.memory)
        self.rate_limiter = rate_limiter
        from trust.rate_limiter import set_rate_limiter
        set_rate_limiter(rate_limiter)
        self.current_context = "General"
        self.running = False
        self.routine_engine = RoutineEngine()  # # NEW
        # Task reminder — pending deletion confirmation state
        self._pending_task_delete: Optional[dict] = None  # {"id": int, "text": str}
        # Initialize thread-safe Dialogue State
        from core.dialogue_state import dialogue_state
        # Seed history with startup resume suggestion if one was shown
        global _startup_resume_suggestion
        if _startup_resume_suggestion:
            dialogue_state.add_turn(user_input="")
            dialogue_state.update_last_response(_startup_resume_suggestion)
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

        def on_veronica_initiative(event, data):
            if not _so.is_boot_complete():
                return
            text = (data or {}).get("suggestion", "")
            cat = (data or {}).get("type", "cognition")
            if text:
                # Update visual HUD in real-time
                shared_hud.activate(query="VERONICA Suggestion", platforms=[cat.upper()])
                shared_hud.update_answer(text)
                shared_hud.mark_success()
                
                # Speak audibly via SAPI
                jarvis_say(text, Colors.MAGENTA)

        context_engine.bus.subscribe("BatteryLow",       on_battery_low)
        context_engine.bus.subscribe("BatteryCritical",  on_battery_crit)
        context_engine.bus.subscribe("UserIdle",         on_user_idle)
        context_engine.bus.subscribe("WorkflowChanged",  on_workflow_changed)
        context_engine.bus.subscribe("CodingStreak",     on_coding_streak)
        context_engine.bus.subscribe("DistractionAlert", on_distraction)
        context_engine.bus.subscribe("adaptive_response_suggested", on_adaptive_response)
        context_engine.bus.subscribe("veronica_initiative_fired", on_veronica_initiative)

        # Automation workflow halted at the confirmation gate — speak it so the
        # user hears the prompt (the manager also prints it, but speech is what
        # gets noticed). "yes"/"no" resolves it (see LAYER -1d in handle_command).
        def on_automation_confirmation(event, data):
            if not _so.is_boot_complete():
                return
            name = (data or {}).get("name", "A workflow")
            jarvis_say(f"'{name}' wants to run, Boss. Say yes to run it or no to skip.", Colors.CYAN)

        context_engine.bus.subscribe("automation_confirmation_requested", on_automation_confirmation)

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
        
        from core.dialogue_state import dialogue_state

        history_list: list = []
        assistant_only: list = []
        try:
            from core.dialogue_continuity import continuity_engine
            _hist = continuity_engine.recent_history(limit=16)
            if _hist:
                # continuity_engine is the single persisted source of truth
                # across restarts and proactive turns. Build ordered user/jarvis
                # pairs from it so _build_ai_context() never loses context when
                # in-memory dialogue_state.history is empty after a restart.
                pending_user = None
                for _spk, _txt in _hist:
                    if not (_txt or "").strip():
                        continue
                    if _spk == "user":
                        if pending_user is not None:
                            history_list.append({"user": pending_user, "jarvis": ""})
                        pending_user = _txt
                    elif _spk == "jarvis":
                        if pending_user is not None:
                            history_list.append({"user": pending_user, "jarvis": _txt})
                            pending_user = None
                        else:
                            assistant_only.append(_txt)
                if pending_user is not None:
                    history_list.append({"user": pending_user, "jarvis": ""})
        except Exception:
            pass

        if not history_list:
            history_list = [
                {"user": t.user_input, "jarvis": t.system_response or ""}
                for t in dialogue_state.history
            ]

        return {
            "history": history_list,
            "assistant_only": assistant_only,
            "memory_summary": mem_summary,
            "recent_events": recent_events,
        }

    def _record_turn(self, user_input: str, jarvis_response: str) -> None:
        """Append a turn to conversation history, keeping last 10 turns."""
        from core.dialogue_state import dialogue_state
        dialogue_state.add_turn(user_input=user_input)
        dialogue_state.update_last_response(jarvis_response)

        try:
            from core.dialogue_continuity import continuity_engine
            continuity_engine.record_turn("user", user_input)
            continuity_engine.record_turn("jarvis", jarvis_response)
            # Any handled user turn answers (or abandons) a pending open
            # question: clear it so a stale check-in never hijacks later
            # short replies.
            continuity_engine.clear_awaiting_input()
        except Exception:
            pass

    def _record_jarvis_line(self, jarvis_line: str) -> None:
        """Record an assistant-initiated line (no user turn) in conversation
        history, so the next short message can resolve against it."""
        try:
            from core.dialogue_continuity import continuity_engine
            continuity_engine.record_assistant_turn(jarvis_line)
        except Exception:
            pass

    def _handle_known_entity(self, cmd_lower: str) -> bool:
        """Answer a bare name JARVIS knows ("claude code") locally.

        Without this, "claude" then "claude code" is answered by the AI as if
        it were the first mention, because the conversation carries no
        subject: the user expected JARVIS to already know what Claude Code
        is. Returns True when handled.
        """
        _facts = {
            "claude code": (
                "Claude Code is Anthropic's agentic coding tool: it runs in your "
                "terminal, IDE or the desktop app and can read, edit and run code "
                "across a whole project on its own, Boss."
            ),
            "claude": (
                "Claude is the AI assistant family made by Anthropic, Boss. "
                "Say 'claude code' if you mean the coding tool."
            ),
        }
        _key = cmd_lower.strip().rstrip("?.!")
        _fact = _facts.get(_key)
        if not _fact:
            return False
        jarvis_say(_fact, Colors.CYAN)
        self._record_turn(_key, _fact)
        return True

    def _handle_model_question(self, cmd_lower: str) -> bool:
        """Answer 'which model should I use' from the models actually configured
        here, instead of sending it to the live-web-search path (which has no
        verified data for a local configuration and answered with a failure).

        Only the active text model is named: a provider may be in cooldown or
        out of quota, so claiming it as the one in use would be a guess.
        """
        _low = cmd_lower.strip().rstrip("?.!")
        # A question about another product's model or effort setting ("which
        # effort level should I use, ultracode or max", "should I use Fable or
        # Opus") is not about this machine's setup: answering it with my own
        # provider line tells the user nothing about what they asked.
        _mentions_other_product = any(
            w in _low for w in ("ultracode", "effort", "claude", "anthropic",
                                "opus", "sonnet", "haiku", "fable", "openai",
                                "gpt", "gemini", "llama")
        )
        if _mentions_other_product:
            return False
        # Only questions about THIS setup are answered locally; a general
        # "which model is best for coding" is a real question for the chat AI.
        _is_model_q = "model" in _low and any(
            c in _low for c in ("should i use", "am i using", "are you using",
                                "do you use", "you running", "you use", "to use")
        )
        if not _is_model_q:
            return False
        try:
            from core.ai_providers import available_providers
            _providers = available_providers()
        except Exception:
            _providers = []
        if not _providers:
            _msg = ("No AI provider is configured right now, Boss, so there is no "
                    "model to recommend until a key is set.")
        else:
            _pid, _key, _endpoint, _model = _providers[0]
            _others = [p[0] for p in _providers[1:]]
            _msg = (f"I'm running on {_model} via {_pid} right now, Boss.")
            if _others:
                _msg += f" {', '.join(_others)} {'is' if len(_others) == 1 else 'are'} configured as failover."
            _msg += (" For this machine's file and app work, the model matters less "
                     "than the deterministic command layer, which handles those "
                     "without any model at all.")
        jarvis_say(_msg, Colors.CYAN)
        self._record_turn(cmd_lower, _msg)
        return True

    def _handle_fix_yourself(self, cmd_lower: str) -> bool:
        """Handle "fix yourself" / "check yourself" / "diagnose yourself".

        Honesty rule: JARVIS must not pretend to repair itself. It runs the
        diagnostics that actually exist (the self-healing watchdog's health
        report) and reports the real state, including failures.
        """
        _low = cmd_lower.strip().rstrip("?.!")
        _triggers = ("fix yourself", "fix you", "check yourself", "diagnose yourself",
                     "self check", "self-check", "run diagnostics", "run a self check")
        if not any(_low == t or _low.startswith(t + " ") or _low.startswith(t + ",")
                   for t in _triggers):
            return False
        jarvis_say("Running my diagnostics, Boss...", Colors.CYAN)
        try:
            from core import self_healing
            status = self_healing.get_status()
        except Exception as exc:
            _msg = (f"I tried to run my diagnostics but the self-healing module "
                    f"errored: {exc}. I can't claim any fix without that data.")
            jarvis_say(_msg, Colors.RED)
            self._record_turn(cmd_lower, _msg)
            return True
        services = status.get("services") or {}
        resources = status.get("resources") or {}
        problems = []
        for name, info in services.items():
            st = (info or {}).get("status", "healthy")
            if st != "healthy":
                fails = (info or {}).get("consecutive_failures", 0)
                errs = (info or {}).get("error_log") or []
                problems.append(f"{name} ({st}, {fails} failures"
                                + (f", last: {errs[-1]}" if errs else "") + ")")
        if resources and not resources.get("safe", True):
            problems.append(f"resources degraded (cpu {resources.get('cpu')}%, "
                            f"ram {resources.get('ram')}%)")
        if status.get("safe_mode"):
            problems.append("safe mode is active")
        if problems:
            _msg = ("Diagnostics found issues, Boss: " + "; ".join(problems[:4])
                    + ". The watchdog auto-restarts failing services; if one keeps "
                    "cycling it needs a real fix — tell me which and I'll dig in.")
        else:
            _msg = ("Diagnostics are clean, Boss — all monitored services healthy"
                    + (f" and resources normal ({resources.get('cpu')}% cpu, "
                       f"{resources.get('ram')}% ram)." if resources.get("safe", True) else ".")
                    + " Nothing for me to fix right now.")
        jarvis_say(_msg, Colors.CYAN if not problems else Colors.YELLOW)
        self._record_turn(cmd_lower, _msg)
        JarvisLogger.log_action({"command": cmd_lower, "intent": "self_diagnostic",
                                 "problems": problems, "success": True})
        return True

    def _handle_private_or_local_request(self, command: str, cmd_lower: str) -> bool:
        """Dispatch private connected-account and local-diagnostics requests
        BEFORE the public web-search intercept claims them.

        Covers Google Contacts / Drive lookups, local system metrics
        ("check my CPU, RAM and disk usage"), and local system-health status.
        Every path goes through the existing execution services — no duplicate
        implementations, no public-search substitution for private data.
        Returns True when handled.
        """
        from cognition import capability_registry as _cap

        def _speak(msg: str, color=Colors.CYAN):
            jarvis_say(msg, color)
            self._record_turn(command, msg)

        # ── Local system metrics ────────────────────────────────────────────
        metrics = _cap.extract_metrics_from_text(cmd_lower)
        if metrics:
            res = _cap.dispatch_semantic_intent(
                {"type": "command", "intent": "get_system_info",
                 "entities": {"info_type": ", ".join(metrics)}, "confidence": 90},
                system_actions=SystemActions,
            )
            if res is not None:
                _speak(res.message, Colors.GREEN if res.ok else Colors.YELLOW)
                return True

        # ── Local system health / diagnostics ───────────────────────────────
        if re.search(r"\b(?:health|status|diagnostics?|performance)\b", cmd_lower) and \
           re.search(r"\b(?:system|computer|pc|machine|laptop|device)\b", cmd_lower):
            res = _cap.dispatch_semantic_intent(
                {"type": "command", "intent": "system_health",
                 "entities": {}, "confidence": 90},
                self_healing_mod=self_healing,
            )
            if res is not None:
                _speak(res.message)
                return True

        # ── Private Google lookups ──────────────────────────────────────────
        low = cmd_lower
        m = re.search(
            r"(?:find|search|look\s*up|look\s+up|check|get|show)\s+(.+?)\s+"
            r"(?:email|e-?mail|phone|number|contact)(?:\s+(?:address|id))?"
            r"\s*(?:in|from|on|of)\s+(?:my\s+|the\s+)?(?:google\s+)?"
            r"(?:contacts|address\s*book)", low)
        if m:
            q = re.sub(r"(?:'s|(?<=[a-z])s)$", "", m.group(1).strip()).strip()
            if not q:
                _speak("Who should I look up in your contacts, Boss?", Colors.YELLOW)
                return True
            _speak(_gservices.search_contacts(q))
            return True
        if re.match(r"^(?:check|search|look\s*up|look\s+up|find)\s+(?:my\s+)?(?:google\s+)?contacts\b", low):
            _speak("Who should I look up in your contacts, Boss?", Colors.YELLOW)
            return True

        m = re.search(
            r"(?:find|search|look\s*for|check|show|get)\s+(?:me\s+)?(?:an?\s+|the\s+|my\s+)?"
            r"(.+?)\s+(?:in|on|from)\s+(?:my\s+|the\s+)?(?:google\s+)?drive\b", low)
        if m:
            q = m.group(1).strip()
            if not q:
                _speak("Which file should I search for on Drive, Boss?", Colors.YELLOW)
                return True
            _speak(_gservices.find_drive_file(q))
            return True

        return False

    # Anaphoric determiners: "some examples", "a single-line example", "the
    # previous one". These carry no subject of their own — their referent only
    # exists in the conversation — so a history-less router always misreads
    # them (as a fresh command, a search, or a clarification question).
    _ANAPHOR_RE = re.compile(
        r"\b(some|any|those|these|it|them|ones?|examples?|previous|last|earlier|"
        r"same|more|other|others|second|third|former|latter|above|mentioned)\b",
        re.I,
    )
    # Words that make a request self-contained (a named target), even when an
    # anaphoric determiner is present ("show my tasks", "find the invoice").
    _SELF_CONTAINED_RE = re.compile(
        # Noun targets that make a request self-contained.
        r"\b(my|your|google|contacts?|emails?|calendar|tasks?|drive|cpu|ram|"
        r"memory|disk|weather|music|song|video|news|files?|folder)\b"
        # Leading imperative verbs: a real command never needs conversation.
        r"|^(?:open|launch|play|pause|mute|unmute|volume|set|take|close|scroll|"
        r"type|press|translate|schedule|remind|delete|lock|sleep|shutdown)\b",
        re.I,
    )

    def _is_contextual_followup(self, command: str, cmd_lower: str,
                                context: Optional[Dict] = None) -> bool:
        """True when the message is a conversational continuation that MUST be
        answered with the live conversation rather than routed as a fresh
        request.

        Conservative by design: only short, non-imperative messages that
        contain an anaphoric determiner ("some examples", "the previous one")
        and carry no self-contained target qualify. Genuine commands and
        informational questions fall through to the normal routing.
        """
        low = (cmd_lower or "").strip()
        if not low or len(low.split()) > 8:
            return False
        from cognition.command_intent import classify_command
        if classify_command(command) is not None:
            return False
        if not self._ANAPHOR_RE.search(low):
            return False
        if self._SELF_CONTAINED_RE.search(low):
            return False
        if context is None:
            context = self._build_ai_context()
        return bool((context.get("history") or []) or (context.get("assistant_only") or []))

    def _handle_contextual_reply(self, command: str, cmd_lower: str,
                                context: Optional[Dict] = None) -> bool:
        """Resolve short, context-dependent messages against the live thread.

        "you", "why", "how", "that", "do that", "explain", "continue" etc.
        are replies to JARVIS's most recent message (including a proactive
        line). Without this they hit the history-less intent router and come
        back as generic greetings. The AI layer answers them WITH history;
        only when the thread is genuinely empty do we decline and let the
        normal pipeline handle the input.

        ``context`` may be a pre-built ``_build_ai_context()`` dict; callers
        that already built it pass it through to avoid a second history read.
        """
        from utilities.confirm_phrases import normalize as _norm
        clean = _norm(cmd_lower)
        # Short dangling references only — never hijack a real command.
        _SHORT_REPLIES = {
            "you", "u", "why", "how", "what", "who", "when", "where",
            "that", "this", "it", "those", "why though", "how come",
            "what about that", "what about it", "do that", "done that",
            "explain", "explain that", "continue", "go on", "more",
            "what do you mean", "say more", "elaborate", "tell me more",
            "and", "so", "really", "oh", "hmm", "ok and",
        }
        if clean not in _SHORT_REPLIES:
            return False
        # Nothing to resolve against? Let the normal pipeline decide
        # (e.g. "why" with empty history is not conversation to answer).
        if context is None:
            try:
                from core.dialogue_continuity import continuity_engine
                history = continuity_engine.recent_history(limit=4)
            except Exception:
                history = []
            if not history:
                return False
            context = self._build_ai_context()
        elif not (context.get("history") or context.get("assistant_only")):
            return False
        try:
            response = ChatManager.generate_ai_response(command, context)
        except Exception as exc:
            logging.debug(f"contextual reply failed: {exc}")
            return False
        if not response:
            return False
        # Generic resets are exactly the failure mode being fixed: if the AI
        # could only produce boilerplate, prefer the normal pipeline over
        # replacing a contextual answer with a fake one.
        _generic = ("how can i assist", "what can i assist", "what are we tackling",
                    "how can i help", "i'm here and ready")
        if any(g in response.lower() for g in _generic):
            return False
        jarvis_say(response)
        self._record_turn(command, response)
        JarvisLogger.log_action({"command": command, "intent": "contextual_reply",
                                 "success": True})
        return True

    def _handle_google_command(self, command: str, cmd_lower: str) -> bool:
        """Route Google-integration voice/text commands. Returns True if the
        command was handled here (so handle_command can return early).

        Recognised prefixes:
          email / mail ...           → unread inbox summary or list
          calendar / my day ...      → upcoming events summary or list
          task(s) / to-do ...        → open tasks summary, list, or add
          contact(s) / who is ...    → search contacts
          find on drive ...          → Drive file search
          youtube channel / my channel → channel stats
        """
        import re as _re

        def _speak(msg: str):
            jarvis_say(msg, Colors.CYAN)
            self._record_turn(command, msg)

        # ── Gmail ────────────────────────────────────────────────────────────
        if _re.match(r"^(email|mail|inbox)\b", cmd_lower):
            if any(w in cmd_lower for w in ("list", "show", "open inbox", "read")):
                _speak(_gservices.list_unread())
            else:
                _speak(_gservices.unread_email_summary())
            return True

        # ── Calendar ─────────────────────────────────────────────────────────
        if _re.match(r"^(calendar|my calendar|my day|my schedule|what'?s on today)\b", cmd_lower):
            if any(w in cmd_lower for w in ("list", "show all", "detail")):
                _speak(_gservices.list_calendar())
            else:
                _speak(_gservices.calendar_summary())
            return True

        # ── Tasks ────────────────────────────────────────────────────────────
        if _re.match(
            r"^(?:(?:show|get|list|check|fetch|read)\s+)?(?:my\s+)?(?:google\s+)?(?:task|tasks|to-?do|to-?dos|todo)\b",
            cmd_lower,
        ):
            add_m = _re.match(r"^(?:add )?(?:task|to-?do|todo)\s+(?:to\s+)?(.+)$", cmd_lower)
            # "add task buy milk" / "task add buy milk"
            add_m2 = _re.match(r"^task\s+add\s+(.+)$", cmd_lower)
            title = None
            if add_m2:
                title = add_m2.group(1)
            elif add_m and not any(w in cmd_lower for w in ("list", "show", "complete", "done", "delete", "my tasks", "google tasks")):
                title = add_m.group(1)
            if title:
                _speak(_gservices.add_task(title.strip()))
            elif any(w in cmd_lower for w in ("list", "show", "detail", "get", "fetch", "check")):
                _speak(_gservices.list_tasks())
            else:
                _speak(_gservices.tasks_summary())
            return True

        # ── Contacts ─────────────────────────────────────────────────────────
        if _re.match(r"^(contact|contacts|find contact|search contact|who is|who's)\b", cmd_lower):
            q = _re.sub(r"^(find |search )?(contact|contacts|who is|who's)\s+", "", cmd_lower).strip()
            if not q:
                _speak("Who should I look up, Boss? Give me a name.")
            else:
                _speak(_gservices.search_contacts(q))
            return True

        # ── Drive ────────────────────────────────────────────────────────────
        if _re.match(r"^(find on drive|drive|search drive|google drive)\b", cmd_lower):
            q = _re.sub(r"^(find on drive|search drive|google drive|drive)\s+", "", cmd_lower).strip()
            if not q:
                _speak("What file should I look for on Drive, Boss?")
            else:
                _speak(_gservices.find_drive_file(q))
            return True

        # ── YouTube channel stats ─────────────────────────────────────────────
        if cmd_lower in ("youtube channel", "my channel", "youtube stats", "channel stats"):
            _speak(_gservices.youtube_channel())
            return True

        return False

    def _vision_approve(self, action_type: str, params: dict) -> bool:
        """
        Approval callback for privileged vision actions (fail-closed).

        Proposes the action through the continuity engine and waits for a
        spoken/typed yes or no. Returns False on timeout or any error.
        """
        try:
            from core.dialogue_continuity import continuity_engine
            decision = threading.Event()
            outcome = {"ok": False}

            def _on_accept(proposal):
                outcome["ok"] = True
                decision.set()
                return True, f"Vision '{action_type}' approved."

            continuity_engine.propose_action(
                text=f"Allow vision action '{action_type}' with {params}?",
                intent=f"vision_{action_type}",
                on_accept=_on_accept,
            )
            jarvis_say(
                f"Vision wants to run '{action_type}' — say yes or no, Boss.",
                Colors.YELLOW,
            )
            if not decision.wait(timeout=60):
                jarvis_say("Vision action timed out waiting for approval.", Colors.YELLOW)
                return False
            return bool(outcome["ok"])
        except Exception as exc:
            logging.warning(f"Vision approval flow failed (denying): {exc}")
            return False

    def handle_command(self, command: str):
        """# UPDATED: Intent-First Routing with AI → Confidence Check → Rule Fallback → Execution."""
        # Report command execution to context bus for VERONICA ingestion
        try:
            context_engine.bus.publish("UserCommand", {"command": command, "input": command, "timestamp": time.time()})
        except Exception:
            pass

        # Mirror the input to the web dashboard's conversation channel. Done
        # here, not only at the call sites, so spoken input from the HUD mic
        # and typed terminal input appear on the dashboard too. The chat
        # endpoint's own publish is de-duplicated against this one.
        try:
            from core.conversation_bus import conversation_bus as _conv_bus
            _conv_bus.publish_user(command)
            _conv_bus.publish_typing(True)
        except Exception:
            pass

        cmd_lower = command.lower().strip()

        # =======================================================================
        # LAYER -0: VISION INTERCEPT  ← ABSOLUTE FIRST CHECK
        # Any command starting with "vision" is routed directly to
        # the VISION agent and returns immediately — no JARVIS logic runs at all.
        # =======================================================================
        _VISION_PREFIXES = ("vision ", "vision,")
        _VISION_EXACT    = ("vision",)

        if cmd_lower in _VISION_EXACT:
            jarvis_say(
                "Vision system online. Try 'vision <task>', 'vision live' for real-time "
                "voice control, or 'stop vision' to shut it down, Boss.",
                Colors.CYAN,
            )
            return

        # "stop vision" is the primary stop command; "vision stop"/"vision off" are aliases
        if cmd_lower in ("stop vision", "vision stop", "vision off"):
            if self._vision_agent is not None:
                self._vision_agent.stop()
                self._vision_agent = None  # next vision command restarts a fresh agent
                jarvis_say("Vision stopped, Boss.", Colors.CYAN)
            else:
                jarvis_say("Vision system is not running.", Colors.CYAN)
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
                # Add project root to sys.path so `from vision.xxx import`
                # resolves correctly when running jarvis.py from any location.
                import sys as _sys, os as _os
                _root_dir = _os.path.dirname(_os.path.abspath(__file__))
                if _root_dir not in _sys.path:
                    _sys.path.insert(0, _root_dir)
                from vision.agent import VisionAgent
                if self._vision_agent is None:
                    self._vision_agent = VisionAgent(
                        voice_enabled=False, hud=shared_hud, approver=self._vision_approve
                    )
                    self._vision_agent.start()
                    jarvis_say("Vision system activated.", Colors.CYAN)
                # Route through handle_command so analysis triggers, live mode
                # and results all flow through the agent; results are spoken by
                # the agent itself, so just log them here.
                result = self._vision_agent.handle_command(task)
                if result:
                    logging.info(f"Vision result: {result}")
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
                if self._friday_agent is None:
                    self._friday_agent = FridayAgent(output=default_output_sink)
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
        # LAYER -1B: DIALOGUE CONTINUITY RESOLUTION  ← runs before action context
        # Resolves short replies ("no", "yes", "later", "sure", "stop") against
        # pending conversational proposals, generating rich contextual feedback.
        # =======================================================================
        try:
            from core.dialogue_continuity import continuity_engine
            _continuity_resolved = continuity_engine.resolve_and_execute(cmd_lower)
            if _continuity_resolved is not None:
                _success, _feedback = _continuity_resolved
                # Clear pending in action_ctx to keep them in sync
                action_ctx.clear_pending()
                
                # Print/Speak resolved dialogue response
                col = Colors.GREEN if _success else Colors.YELLOW
                jarvis_say(_feedback, col)
                self._record_turn(command, _feedback)
                return
        except Exception as e:
            logging.debug(f"DialogueContinuity: resolve_and_execute error: {e}")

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
                # Execute the cancel function if registered, otherwise fallback to generic response
                feedback = None
                if getattr(_action, "cancel_fn", None):
                    try:
                        success, feedback = _action.cancel_fn(_action)
                    except Exception as exc:
                        logging.error(f"PendingAction.cancel [{_action.type.name}]: {exc}")

                action_ctx.clear_pending()
                self._pending_task_delete = None
                
                resp = feedback or "Alright, cancelled, Boss."
                jarvis_say(resp, Colors.YELLOW)
                self._record_turn(command, resp)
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
                    MediaSearcher.play_song(name, platform=platform, browser_exec=browser, output=default_output_sink)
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
                        from core.sandbox import SecureExecutionSandbox
                        if not SecureExecutionSandbox.is_safe_path(_action.target):
                            logging.error(f"ActionType.FILE_OPEN: blocked unsafe file path {_action.target!r}")
                            jarvis_say("Access denied, Boss. The target file is outside whitelisted boundaries.", Colors.RED)
                            return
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
            from utilities.confirm_phrases import is_affirmative, is_negative
            _norm_cmd = _norm_phrase(cmd_lower)
            if _norm_cmd in ("yes", "yeah", "yep", "confirm", "do it", "sure") or is_affirmative(_norm_cmd):
                task = self._pending_task_delete
                TaskReminder.delete_task_by_id(self.memory, task["id"])
                self._pending_task_delete = None
                action_ctx.clear_pending()
                resp = "Task deleted successfully, Boss."
                jarvis_say(resp, Colors.GREEN)
                self._record_turn(command, resp)
                JarvisLogger.log_action({"intent": "delete_task", "task_id": task["id"], "success": True})
                return
            elif _norm_cmd in ("no", "nope", "cancel", "keep it", "don't", "dont") or is_negative(_norm_cmd):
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
        # LAYER -1d: AUTOMATION WORKFLOW CONFIRMATION
        # =======================================================================
        # Workflows with requires_confirmation halt at the gate and queue in
        # AutomationManager.pending_confirmations. "yes"/"no" resolves the most
        # recent pending one; "automation status" lists them.
        _am = getattr(self, "automation_engine", None)
        if _am is not None:
            from utilities.confirm_phrases import is_affirmative, is_negative
            _norm_cmd = _norm_phrase(cmd_lower)
            _pending = _am.list_pending()
            if cmd_lower in ("automation status", "pending automations", "what's pending"):
                if not _pending:
                    resp = "No automations are waiting on you, Boss."
                else:
                    resp = "Waiting on you: " + "; ".join(
                        f"'{p['name']}' — say yes or no" for p in _pending
                    )
                jarvis_say(resp, Colors.CYAN)
                self._record_turn(command, resp)
                return
            if _pending and (_norm_cmd in ("yes", "yeah", "yep", "confirm", "do it", "sure", "run it")
                             or is_affirmative(_norm_cmd)):
                target = _pending[-1]  # most recently queued
                ok, resp = _am.confirm_workflow(target["id"])
                jarvis_say(resp, Colors.GREEN if ok else Colors.YELLOW)
                self._record_turn(command, resp)
                return
            if _pending and (_norm_cmd in ("no", "nope", "cancel", "skip it", "don't", "dont")
                             or is_negative(_norm_cmd)):
                target = _pending[-1]
                ok, resp = _am.dismiss_workflow(target["id"])
                jarvis_say(resp, Colors.YELLOW)
                self._record_turn(command, resp)
                return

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
            BehaviorTracker.handle_daily_end(self.memory, output=default_output_sink)
            persistent_memory.on_shutdown(self.memory)
            jarvis_say("System going offline, good night Boss.", Colors.GREEN)
            self.running = False
            return

        # Voice muting / unmuting control
        if cmd_lower in ("mute yourself", "mute voice", "mute"):
            mute_voice()
            jarvis_say("Voice output muted, Boss.", Colors.GREEN)
            self._record_turn(command, "Voice output muted, Boss.")
            return

        if cmd_lower in ("unmute yourself", "unmute voice", "unmute"):
            unmute_voice()
            jarvis_say("Voice output restored, Boss.", Colors.GREEN)
            self._record_turn(command, "Voice output restored, Boss.")
            return

        # ── Proactive companion control ("stop pro" / "start pro") ─────────
        # "stop pro" silences the talking-buddy chatter; only necessary alerts
        # (breaks, battery, system risk) keep firing. "start pro" resumes it.
        _STOP_PRO = ("stop pro", "stop proactive", "proactive off", "stop pro mode", "be quiet pro")
        _START_PRO = ("start pro", "resume pro", "proactive on", "start proactive", "be proactive", "start pro mode")
        if cmd_lower in _STOP_PRO:
            proactive_intelligence.set_quiet()
            msg = "Understood, Boss. Going quiet — I'll only speak up when something needs you."
            jarvis_say(msg, Colors.CYAN)
            self._record_turn(command, msg)
            return
        if cmd_lower in _START_PRO:
            proactive_intelligence.set_proactive()
            msg = "Back to full proactive mode, Boss. I'll keep you company."
            jarvis_say(msg, Colors.GREEN)
            self._record_turn(command, msg)
            return
        if cmd_lower in ("pro status", "proactive status"):
            _st = proactive_intelligence.get_status()
            _mode = _st.get("mode", proactive_intelligence.get_mode())
            if _mode == "quiet":
                msg = "Proactive mode is currently OFF, Boss — only essential alerts will speak."
            else:
                msg = "Proactive mode is ON, Boss — I'll check in periodically."
            jarvis_say(msg, Colors.CYAN)
            self._record_turn(command, msg)
            return
        
        # ── Google integrations (Gmail / Calendar / Contacts / Tasks / Docs /
        #    Drive / YouTube). Deterministic prefixes; the facade returns a
        #    speakable string and never raises on auth/network failure. ──────
        # Multi-part requests must NOT be swallowed by a single-intent
        # handler here: "check my calendar, unread emails, Google Tasks and
        # CPU usage" must reach the executor, not just the emails branch.
        from cognition.execution_planner import is_multi_step_candidate as _is_multi
        if not _is_multi(command):
            if self._handle_google_command(command, cmd_lower):
                return

            # Natural-language Google actions ("read my emails", "draft a mail to
            # raj about the invoice", "schedule a meeting tomorrow at 3"). Runs
            # before the AI router so these are executed, never answered as chat.
            try:
                _g_handled, _g_msg = _google_command_layer.handle(command)
                if _g_handled:
                    jarvis_say(_g_msg, Colors.CYAN)
                    self._record_turn(command, _g_msg)
                    return
            except Exception as _e:
                logging.warning(f"Google command layer failed: {_e}")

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

        # -- Multi-step planner gate (BEFORE single-intent intercepts) --------
        # "open brave and maps", "open app brave and maps", "play a song and
        # increase the volume" etc. must be split and executed as a plan. The
        # WhatsApp / Play / Open / media intercepts below capture their whole
        # argument as one literal string, so running them first turned
        # multi-step requests into a single failed app launch. This gate runs
        # here (after context resolution, before every greedy intercept);
        # single-step requests are untouched.
        if _is_multi(command):
            from cognition.execution_planner import (
                ExecutionOrchestrator as _EarlyOrch,
                plan_multi_step as _early_plan,
            )
            _early_ctx = self._build_ai_context()
            _plan = _early_plan(
                command,
                history=_early_ctx.get("history"),
                assistant_only=_early_ctx.get("assistant_only"),
                memory_summary=_early_ctx.get("memory_summary", ""),
                task=cmd_lower or "",
            )
            if _plan is not None:
                _plan_res = _EarlyOrch.execute_plan(
                    _plan,
                    dispatch_kwargs={
                        "google_services": _gservices,
                        "system_actions": SystemActions,
                        "media_controller": MediaController,
                        "scheduler_engine": SchedulerEngine,
                        "self_healing_mod": self_healing,
                    },
                )
                _pcol = (
                    Colors.GREEN
                    if _plan_res.ok
                    else (
                        Colors.YELLOW
                        if _plan_res.status in ("partial", "needs_info", "pending")
                        else Colors.RED
                    )
                )
                jarvis_say(_plan_res.message, _pcol)
                self._record_turn(command, _plan_res.message)
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "multi_step_plan",
                    "status": _plan_res.status,
                    "success": _plan_res.ok,
                })
                return

        # -- WhatsApp Messaging Intercept --------------------------------------
        # Catches natural send/reply phrasings BEFORE the AI router, so they
        # never get misrouted to system_action (which the sandbox would then
        # reject with a scary security warning). Zero latency, no API call.
        #   "send hi on whatsapp"  → targetless: message="hi", recipient=last sender
        #   "reply vansh hi"       → target="vansh", message="hi"
        #   "send message to mom on whatsapp that reached home" (legacy forms)
        # "open whatsapp" must NOT match — that's an open command.
        _wa_parsed = (
            {"valid": False} if _is_multi(command)
            else CommandParser.parse_whatsapp(command)
        )
        if _wa_parsed["valid"]:
            _wa_target  = _wa_parsed["target"]
            _wa_message = _wa_parsed["message"]
            if not _wa_target:
                # Targetless send ("send hi on whatsapp"): use the last person
                # who messaged, else the last active chat.
                _snap_ctx = action_ctx.get_ctx()
                _wa_target = _snap_ctx.last_sender or _snap_ctx.active_chat
            if not _wa_target:
                jarvis_say(
                    "Who should I send it to, Boss? Name the contact, "
                    "or message me after they message you first.",
                    Colors.YELLOW
                )
                self._record_turn(command, "Asked for WhatsApp recipient.")
                return
            jarvis_say(f"Sending to {_wa_target}, Boss...", Colors.CYAN)
            _wa_ok, _wa_fb = WhatsAppMessenger.send(_wa_target, _wa_message)
            if _wa_ok:
                jarvis_say("Message sent, Boss.", Colors.GREEN)
            else:
                jarvis_say(f"I couldn't send that — {_wa_fb}", Colors.RED)
            JarvisLogger.log_action({
                "command": command, "intent": "whatsapp_send",
                "success": _wa_ok, "target": _wa_target,
            })
            self._record_turn(command, "Message sent." if _wa_ok else f"Send failed: {_wa_fb}")
            return

        # -- Play intercept ---------------------------------------------------
        # "play <song/artist/genre>" goes straight to the media layer. Without
        # this it depended on the AI returning intent=play_song; when the AI was
        # degraded it returned system_action and the sandbox rejected a no-op
        # privileged action instead of playing anything.
        # Excludes playback-control words ("play", "pause", "next"...) which the
        # media-control intercept below handles.
        if (
            not _is_multi(command)
            and cmd_lower.startswith("play ")
            and len(cmd_lower.split()) > 1
        ):
            _play_parsed = CommandParser.parse_play(command)
            _play_query  = _play_parsed.get("query", "").strip()
            # Only bare context references fall through: "play it/that/this"
            # are resolved earlier by the action-context layer, and with no
            # pending action there is nothing sensible to play for them.
            _play_ctrl   = {"it", "that", "this"}
            if _play_query and _play_query not in _play_ctrl:
                _platform = (_play_parsed.get("platform")
                             or (self.memory.last_platform if self.memory else None)
                             or "youtube")
                _browser  = (_play_parsed.get("browser")
                             or (self.memory.last_browser if self.memory else None)
                             or "brave")
                resp = f"Playing {_play_query}, Boss."
                jarvis_say(resp, Colors.CYAN)
                try:
                    MediaSearcher.play_song(_play_query, platform=_platform, browser_exec=_browser, output=default_output_sink)
                    if self.memory:
                        self.memory.last_platform = _platform
                        self.memory.last_browser  = _browser
                        self.memory.save_memory()
                except Exception as _e:
                    logging.warning(f"play intercept failed: {_e}")
                    jarvis_say("I couldn't start playback, Boss.", Colors.RED)
                JarvisLogger.log_action({
                    "command": command, "intent": "play_song",
                    "success": True, "query": _play_query, "platform": _platform,
                })
                self._record_turn(command, resp)
                return

        # -- Open / Launch / Start intercept ----------------------------------
        # Catches all "open X", "open X in browser", "launch X", "start X"
        # before the AI router — zero latency, no API call needed.
        if (
            not _is_multi(command)
            and cmd_lower.startswith(("open ", "launch ", "start "))
        ):
            _parsed     = CommandParser.parse_open(command)
            _target     = _parsed["app"]
            _browser    = _parsed["browser"]
            _is_browser = _parsed["force_browser"]
            _skip_files = _parsed["skip_files"]
            # Browser tab requests ("open 2nd tab", "open new tab") are not
            # apps: the launcher would search for an executable named "2nd tab".
            if _parsed["tab_action"]:
                _ok, _msg = SystemActions.control_browser(_parsed["tab_action"],
                                                         _parsed["tab_count"], _browser)
                jarvis_say(f"{_msg}, Boss.", Colors.GREEN if _ok else Colors.YELLOW)
                JarvisLogger.log_action({"command": command, "intent": "browser_tab",
                                         "action": _parsed["tab_action"], "success": _ok})
                self._record_turn(command, _msg)
                return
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
                        "success": bool(_result.get("success", False)), "app": _target, "browser": _browser,
                    })
                    return

        # -- Media Control Intercept ------------------------------------------
        # Catches: pause, resume, play (as control), skip, next, previous
        # Must run BEFORE AI routing so these never reach the LLM.
        # Also handles context-resolved commands like "resume music" → "resume".
        _media_actions = ("pause", "resume", "skip", "next", "previous", "prev")
        if not _is_multi(command) and (
            cmd_lower in _media_actions
            or any(cmd_lower.startswith(a + " ") for a in _media_actions)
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

        # -- Window / keyboard / file-lookup intercept -------------------------
        # Deterministic primitives: window management, literal typing, tab
        # navigation and local file search. Without these they fall to the AI
        # router, which can only answer about them, never do them.
        from cognition.command_intent import classify_command
        _quick = classify_command(command)
        if _quick and _quick.get("intent") in (
            "browser_tab", "window_manage", "type_text", "press_key", "scroll", "find_file",
        ):
            _q_intent = _quick["intent"]
            _q_ent    = _quick.get("entities", {})
            if _q_intent == "browser_tab":
                _ok, _msg = SystemActions.control_browser(
                    _q_ent.get("action", "new"), _q_ent.get("count", 1))
            elif _q_intent == "window_manage":
                _ok, _msg = SystemActions.manage_windows(_q_ent.get("action", "minimize"),
                                                         _q_ent.get("target"))
            elif _q_intent == "type_text":
                _ok, _msg = SystemActions.send_keys(_q_ent.get("text", ""))
            elif _q_intent == "press_key":
                pyautogui.press(_q_ent.get("key", "enter"))
                _ok, _msg = True, f"Pressed {_q_ent.get('key', 'enter')}"
            elif _q_intent == "scroll":
                _amount = 5 if _q_ent.get("direction") == "up" else -5
                pyautogui.scroll(_amount)
                _ok, _msg = True, f"Scrolled {_q_ent.get('direction', 'down')}"
            else:
                _ok, _msg = SystemActions.find_file(_q_ent.get("query", ""))
            jarvis_say(f"{_msg}, Boss.", Colors.GREEN if _ok else Colors.YELLOW)
            JarvisLogger.log_action({"command": command, "intent": _q_intent,
                                     "success": _ok, "entities": _q_ent})
            self._record_turn(command, _msg)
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
        if TaskReminder.handle_cli_command(command, self):
            return

        # -- Routine Engine ----------------------------------------------------
        if self.routine_engine.handle_cli_command(command, self):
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

        # -- Weather intercept: catch weather queries before generic search -----
        if not _is_multi(command) and any(
            w in cmd_lower
            for w in ["weather", "temperature", "forecast", "humidity", "rain today", "sunny today"]
        ):
            import re as _re
            loc_match = _re.search(r"(?:in|at|for)\s+([a-zA-Z\s]+?)(?:\s+today|\s+now|\s+tomorrow|$)", cmd_lower)
            location = loc_match.group(1).strip() if loc_match else os.getenv("DEFAULT_CITY", "")
            response = SystemActions.get_weather_info(location)
            jarvis_say(response, Colors.GREEN)
            return

        # -- Search intercept (only reached if NOT a manual/media command) -----
        # An unambiguous command ("find my file report.pdf", "open ...") must
        # not be turned into a web search just because it contains a search
        # keyword. Commands fall through to the AI/execution layer instead.
        from cognition.command_intent import classify_command as _classify
        _pre_classified = _classify(command)
        _is_cmd = _pre_classified is not None

        # -- Known-entity intercept: "claude code", "claude" -------------------
        # A bare name after an earlier mention has no subject in the AI prompt,
        # so it gets answered as if heard for the first time ("what is claude
        # code?"). Answer from local knowledge instead.
        if self._handle_known_entity(cmd_lower):
            return
        if self._handle_model_question(cmd_lower):
            return
        # -- Self-diagnostic intercept: "fix yourself", "check yourself" -------
        # When the user tells JARVIS to fix itself after discussing its own
        # problems, the honest response is to actually run the diagnostics
        # that exist (self-healing watchdog health report) and report the
        # real state — never to pretend a repair happened.
        if self._handle_fix_yourself(cmd_lower):
            return
        # -- Context-aware conversational layer ──────────────────────────────
        # Two failure modes this fixes:
        #  1. Short dangling replies ("you", "why", "do that") hitting the
        #     history-less intent router and coming back as generic greetings.
        #  2. Conversational follow-ups that the history-less router still
        #     misreads as commands or searches ("give me some examples",
        #     "give me a single-line example", "what example did you give
        #     recently"): the history is the disambiguator, so it runs BEFORE
        #     the router, not after it.
        _ai_ctx = self._build_ai_context()
        if self._handle_contextual_reply(command, cmd_lower, context=_ai_ctx):
            return
        if not _is_cmd and self._is_contextual_followup(command, cmd_lower, _ai_ctx):
            response = ChatManager.generate_ai_response(command, _ai_ctx)
            if response:
                jarvis_say(response)
                self._record_turn(command, response)
                JarvisLogger.log_action({"command": command,
                                         "intent": "contextual_followup", "success": True})
                return
        if _pre_classified and _pre_classified.get("intent") == "open_url":
            # Deterministic site navigation ("search crex", "search youtube for
            # X") bypasses the generic web-search live-data path and reaches the
            # same open_url sandbox below as other commands.
            pass
        elif not _is_cmd and SearchManager.is_search_query(cmd_lower):
            # ── Private-lookup / local-diagnostics guard ────────────────────
            # Public web search must never stand in for the user's own
            # connected accounts or this machine: "find Raj's email in my
            # contacts" is Google Contacts, "find an invoice on my Drive" is
            # Google Drive, and "look up my computer's health" / "check my
            # CPU and RAM" are local diagnostics — not Google Search queries.
            if self._handle_private_or_local_request(command, cmd_lower):
                return
            # Run AI routing FIRST to check if this is a query that needs URL automation
            ai_data_pre = IntentRouter.route(command, context=_ai_ctx)
            if QueryAutomation.should_automate(ai_data_pre):
                # Let it fall through to LAYER 2 for QueryAutomation to handle
                pass
            else:
                jarvis_say("Searching the web, Boss...", Colors.CYAN)
                response = SearchManager.answer_with_realtime(command)
                if response:
                    jarvis_say(response, Colors.MAGENTA)
                    # Keep the turn in history: without it the next message has
                    # no idea what was just said and the thread resets.
                    self._record_turn(command, response)
                    action_ctx.update_ctx(last_search_query=command)
                    JarvisLogger.log_action({"command": command, "intent": "web_search", "success": True})
                    return
                # No verified live data: do NOT dead-end on a search failure.
                # Fall through to the conversation layer, which can still give
                # a real answer (and "which model should I use" is not even a
                # live-data question).
                logging.debug(f"Web search found nothing for {command!r}; falling through to chat")

        # =======================================================================
        # LAYER 1.5: UNRESOLVED AFFIRMATIVE / NEGATIVE GUARD  ← anti-hallucination
        # =======================================================================
        # If we reach here, every deterministic channel has already had its
        # chance to resolve the command (dialogue continuity, action context,
        # WhatsApp, task deletion, automation confirmation). A bare "yes"/"no"/
        # "do it"/"send it" that survives all of that has NOTHING pending — so
        # there is nothing to confirm or deny. Sending it to the AI router would
        # let the LLM improvise an action (e.g. invent a YouTube link and a plan
        # when the user just said "yes" to a question JARVIS couldn't actually
        # fulfil). Instead, ask for clarification honestly.
        from utilities.confirm_phrases import is_affirmative, is_negative, is_soft_ack
        _norm_cmd = _norm_phrase(cmd_lower)
        _is_short_reply = (is_affirmative(_norm_cmd) or is_negative(_norm_cmd)
                           or is_soft_ack(_norm_cmd))
        if _is_short_reply:
            # If JARVIS asked an open-ended question (proactive check-in), a
            # short reply ("yes", "no", "good", "nothing") is conversation, not
            # a dangling confirmation or a fresh greeting.
            try:
                from core.dialogue_continuity import continuity_engine
                _awaiting_reply = continuity_engine.take_awaiting_reply(cmd_lower)
            except Exception:
                _awaiting_reply = None
            if _awaiting_reply:
                jarvis_say(_awaiting_reply, Colors.CYAN)
                self._record_turn(command, _awaiting_reply)
                return
            if is_soft_ack(_norm_cmd):
                # A soft acknowledgement with no question pending is not a
                # command: do not let a greeting handler answer it with
                # "Hello! How can I help you today?" as if the thread reset.
                msg = "Standing by, Boss. What would you like me to do?"
                jarvis_say(msg, Colors.CYAN)
                self._record_turn(command, msg)
                return
            _verb = "do" if is_affirmative(_norm_cmd) else "skip"
            msg = (f"I'm not sure what to {_verb} right now, Boss — "
                   "nothing is pending. What would you like me to do?")
            jarvis_say(msg, Colors.YELLOW)
            self._record_turn(command, msg)
            return

        # =======================================================================
        # LAYER 2: AI ROUTING (ONLY IF NOT A MANUAL COMMAND)
        # =======================================================================

        # For everything else: AI Intent Router
        response = None
        action_to_take = None
        query_to_automate = None

        with LoadingAnimation():
            from cognition.command_intent import (
                classify_command, is_actionable, is_executable,
            )
            from cognition.execution_planner import (
                ExecutionOrchestrator,
                is_multi_step_candidate,
                plan_multi_step,
            )
            # Multi-part requests take the planner FIRST. A request that
            # combines two independent operations ("check my Google Tasks and
            # tell me my CPU usage") must execute BOTH, never let the
            # single-intent classifier grab the one it recognises and drop
            # the rest. The planner never fires for truly single-step input.
            if is_multi_step_candidate(command):
                # The planner sees the live conversation so values already
                # established (a location, a name) are reused, not re-asked.
                # All three context axes built by _build_ai_context() are
                # forwarded; dropping assistant_only/memory_summary here
                # made the planner less context-aware than the chat layer.
                _plan = plan_multi_step(
                    command,
                    history=_ai_ctx.get("history"),
                    assistant_only=_ai_ctx.get("assistant_only"),
                    memory_summary=_ai_ctx.get("memory_summary", ""),
                    task=cmd_lower or "",
                )
                if _plan is not None:
                    _plan_res = ExecutionOrchestrator.execute_plan(
                        _plan,
                        dispatch_kwargs={
                            "google_services": _gservices,
                            "system_actions": SystemActions,
                            "media_controller": MediaController,
                            "scheduler_engine": SchedulerEngine,
                            "self_healing_mod": self_healing,
                        },
                    )
                    _pcol = (
                        Colors.GREEN
                        if _plan_res.ok
                        else (
                            Colors.YELLOW
                            if _plan_res.status in ("partial", "needs_info", "pending")
                            else Colors.RED
                        )
                    )
                    jarvis_say(_plan_res.message, _pcol)
                    self._record_turn(command, _plan_res.message)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "multi_step_plan",
                        "status": _plan_res.status,
                        "success": _plan_res.ok,
                    })
                    return
            # Parse BEFORE the AI. When the deterministic classifier fully
            # understands the command ("decrease the volume", "open brave"),
            # the AI is never called: it used to see the text first and could
            # answer with steps instead of the execution layer acting. The AI
            # router is only for input the parser cannot classify.
            _pre = classify_command(command)
            if _pre and is_executable(_pre):
                logging.debug(f"Pre-parsed as {_pre['intent']}; skipping AI router")
                ai_data = _pre
            else:
                ai_data = IntentRouter.route(command, context=_ai_ctx)

                # Safety net: when the AI answers "chat"/"fallback" for input
                # that is unambiguously a command, or routes it to an intent
                # the execution layer does not implement, reclassify it
                # deterministically so it reaches execution instead of being
                # answered as conversation.
                _rescued = _pre
                if _rescued and is_executable(_rescued):
                    logging.debug(
                        f"AI said {ai_data.get('type')}/{ai_data.get('intent')}; "
                        f"rescued as {_rescued['intent']}"
                    )
                    ai_data = _rescued
                elif not is_actionable(ai_data) or (
                    ai_data.get("type") == "command" and not is_executable(ai_data)
                ):
                    if _rescued:
                        ai_data = _rescued

            # # NEW: Query Automation - Check if this is an information query
            if QueryAutomation.should_automate(ai_data):
                query_to_automate = ai_data
            elif ai_data.get("type") == "query" and ai_data.get("intent") == "information_query":
                # The router understood it as an information question, but it
                # does not need live external data (conceptual, comparison,
                # opinion, stable knowledge). Answer with the AI layer —
                # never route it through live web search, which has no
                # verifiable data for reasoning questions and would force
                # unrelated browser tabs on the user.
                response = ChatManager.generate_ai_response(command, self._build_ai_context())
            elif ai_data.get("type") == "command" and ai_data.get("confidence", 0) > 60:
                action_to_take = ai_data
            elif ai_data.get("type") == "chat":
                response = ChatManager.generate_ai_response(command, self._build_ai_context())
            else:
                # get_fast_response is only consulted for input the AI router
                # did NOT understand as chat. A greeting there is fine, but
                # applying it to a real question ("which model should I use")
                # would answer with canned boilerplate: only use it when the
                # router's own output says the input is a plain greeting.
                fast = None
                if ai_data.get("type") in ("fallback", "none", None):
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
                # Live data unavailable. Do NOT announce "Opening sources"
                # here: whether any tab actually opens is decided below, by
                # execute_automation's verified result. Saying it first is the
                # lie this block used to tell.
                shared_hud.update_answer("Live data unavailable.")

            # Always open platforms for real-time domains so the user has a
            # trusted source even when the AI answer was insufficient.
            should_open = query_to_automate.get("open_platforms", True)
            if intent_type_q == "real_time":
                should_open = True   # override — real-time always opens

            platforms_result = {"opened": [], "failed": [], "skipped_reason": None}
            if should_open:
                time.sleep(0.8)
                try:
                    platforms_result = QueryAutomation.execute_automation(
                        query_to_automate, memory=self.memory
                    ) or platforms_result
                except Exception as exc:
                    logging.error(f"execute_automation dispatch failed: {exc}")
                    platforms_result = {"opened": [], "failed": [],
                                        "skipped_reason": f"dispatch error: {exc}"}

            # Truthful reporting: the outcome depends on what actually ran.
            live_ok = bool(live_response and "INSUFFICIENT_DATA" not in live_response)
            opened = platforms_result.get("opened") or []
            if not live_ok:
                if opened:
                    jarvis_say(
                        "Couldn't verify live data, Boss — but I've opened the sources.",
                        Colors.YELLOW,
                    )
                elif should_open:
                    # Nothing opened: say why instead of claiming sources.
                    reason = platforms_result.get("skipped_reason") or "launch failed"
                    jarvis_say(
                        f"Couldn't verify live data, Boss, and I couldn't open sources either ({reason}).",
                        Colors.YELLOW,
                    )
                else:
                    jarvis_say(
                        "Couldn't verify live data for that, Boss.",
                        Colors.YELLOW,
                    )

            self._record_turn(command, live_response if live_ok else
                              (f"Opened {' and '.join(opened)}" if opened else
                               "Live data unavailable."))

            JarvisLogger.log_action({
                "command":      command,
                "intent":       "query_automation_with_answer",
                "intent_type":  intent_type_q,
                "domain":       domain_q,
                "live_data_ok": live_ok,
                "platforms_opened": opened,
                "success":      live_ok or bool(opened),
            })
        elif action_to_take:
            from cognition.capability_registry import dispatch_semantic_intent
            _cap_res = dispatch_semantic_intent(
                action_to_take,
                google_services=_gservices,
                system_actions=SystemActions,
                media_controller=MediaController,
                scheduler_engine=SchedulerEngine,
                self_healing_mod=self_healing,
            )
            if _cap_res is not None:
                _col = Colors.GREEN if _cap_res.ok else (Colors.YELLOW if _cap_res.status == "needs_info" else Colors.RED)
                jarvis_say(_cap_res.message, _col)
                self._record_turn(command, _cap_res.message)
                JarvisLogger.log_action({
                    "command": command,
                    "intent": _cap_res.intent,
                    "capability": _cap_res.capability,
                    "status": _cap_res.status,
                    "success": _cap_res.ok,
                })
                return

            from core.sandbox import SecureExecutionSandbox

            # Default-deny fail-closed handler: privileged actions are never
            # silently auto-approved. Interactive confirmations use single-use
            # approval tokens via dialogue_continuity.propose_action().
            SecureExecutionSandbox.set_approval_handler(lambda act, p: False)
            SecureExecutionSandbox.set_screenshot_handler(_take_screenshot)
            SecureExecutionSandbox.set_output_sink(default_output_sink)

            # Compile dynamic intent to safe parameter dictionaries
            intent_name, clean_params = SecureExecutionSandbox.compile_intent(action_to_take)
            if intent_name != "none":
                if SecureExecutionSandbox.requires_approval(intent_name, clean_params):
                    desc = intent_name
                    if intent_name == "close_app" and clean_params.get("app"):
                        desc = f"close {clean_params['app']}"
                    elif intent_name == "system_action" and clean_params.get("action"):
                        desc = clean_params["action"].replace("_", " ")

                    if getattr(self, "_headless", False):
                        logging.warning(
                            f"Sandbox: Denied privileged action '{intent_name}' "
                            f"({clean_params}) in headless mode."
                        )
                        jarvis_say(
                            f"I cannot run '{desc}' in headless mode without approval, Boss.",
                            Colors.YELLOW,
                        )
                    else:
                        from core.dialogue_continuity import continuity_engine
                        token = SecureExecutionSandbox.issue_approval_token(
                            intent_name, clean_params
                        )

                        def _on_approve(_proposal, _act=intent_name, _p=dict(clean_params), _tok=token):
                            ok = SecureExecutionSandbox.execute_action(
                                _act, _p, approval_token=_tok
                            )
                            if ok:
                                try:
                                    shared_hud.mark_success()
                                except Exception:
                                    pass
                                return True, f"Confirmed — executed {desc}, Boss."
                            return False, f"Execution of '{desc}' was blocked or failed, Boss."

                        continuity_engine.propose_action(
                            text=f"Confirm {desc}",
                            intent=intent_name,
                            payload=dict(clean_params),
                            on_accept=_on_approve,
                        )
                        prompt_msg = f"Confirm {desc}, Boss? Say yes to proceed or no to cancel."
                        jarvis_say(prompt_msg, Colors.YELLOW)
                        self._record_turn(command, prompt_msg)
                else:
                    success = SecureExecutionSandbox.execute_action(intent_name, clean_params)
                    if success:
                        try:
                            shared_hud.mark_success()
                        except Exception:
                            pass
                    else:
                        jarvis_say("Execution blocked or failed in secure sandbox.", Colors.RED)
            else:
                # Fallback to general ActionExecutor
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
            rt_response = ""
            if SearchManager.needs_realtime(command):
                jarvis_say("Fetching that for you, Boss...", Colors.CYAN)
                rt_response = SearchManager.answer_with_realtime(command)
                if rt_response:
                    jarvis_say(rt_response, Colors.GREEN)
                    self._record_turn(command, rt_response)
                    JarvisLogger.log_action({"command": command, "intent": "realtime_answer", "success": True})
            # Either not a live-data query, or live data was unavailable: a
            # missing search result must never end the turn with a dead end.
            if not rt_response:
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

        JarvisLearner.update_preferences_from_logs(self.memory, output=default_output_sink)

    def start(self):
        self.running = True
        logging.debug("Hybrid Engine online (Privacy Mode).")

    def stop(self):
        self.running = False
        # Repeated shutdown calls are safe: the main loop's finally block and
        # a KeyboardInterrupt can both land here, and every step below must
        # happen exactly once.
        if getattr(self, "_stopped", False):
            return
        self._stopped = True
        # Stop the vision screen monitor if it was ever started, so screen
        # capture does not continue after shutdown.
        if self._vision_agent is not None:
            try:
                self._vision_agent.stop()
            except Exception as e:
                logging.error(f"Error stopping vision agent: {e}")

        # Shutdown order matters: producers first, then the event bus, then
        # anything that depends on the bus. Collectors and background loops
        # must be stopped before the executor is retired, otherwise they
        # publish into a dead pool ("cannot schedule new futures after
        # shutdown").
        env = getattr(self, "environment_awareness", None)
        if env is not None:
            try:
                env.stop()
            except Exception as e:
                logging.error(f"Error stopping environment awareness: {e}")

        # VERONICA runs on its own asyncio loop in a daemon thread. Stop that
        # loop (which shuts the orchestrator down) before the event bus goes,
        # so its queue worker cannot submit database writes after teardown.
        vloop = getattr(self, "_veronica_loop", None)
        if vloop is not None and vloop.is_running():
            try:
                vloop.call_soon_threadsafe(vloop.stop)
            except Exception as e:
                logging.error(f"Error stopping VERONICA loop: {e}")
        vthread = getattr(self, "_veronica_thread", None)
        if vthread is not None and vthread.is_alive():
            vthread.join(timeout=5.0)

        dash = getattr(self, "dashboard_manager", None)
        if dash is not None:
            try:
                dash.stop()
            except Exception as e:
                logging.error(f"Error stopping dashboard: {e}")

        try:
            from event_bus import bus as _bus
            _bus.shutdown(wait=False)
        except Exception as e:
            logging.error(f"Error shutting down event bus: {e}")

def live_input(prompt):
    """# UPDATED: Custom Windows input with live syntax highlighting and Voice Support."""
    import sys
    if not sys.stdin.isatty():
        sys.stdout.write(prompt)
        sys.stdout.flush()
        line = sys.stdin.readline()
        if not line:
            import time
            time.sleep(0.1)
            return ""
        return line.strip()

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
        logging.debug(f"Run: {args.run}")
        _jarvis = JarvisEngine()
        _jarvis._headless = True
        _jarvis.start()
        # Drop the startup speech guard.
        try:
            from core.startup_guard import remove_guard
            remove_guard()
        except Exception:
            pass
        try:
            _jarvis.handle_command(args.run)
        except Exception as e:
            logging.error(f"Run failed: {e}")
        finally:
            try:
                _jarvis.stop()
            except Exception:
                pass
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
                # Mirror the user's input to the web dashboard conversation channel
                # and show "JARVIS typing" while the command is processed.
                try:
                    from core.conversation_bus import conversation_bus as _conv_bus
                    _conv_bus.publish_user(user_input)
                    _conv_bus.publish_typing(True)
                except Exception:
                    pass
                try:
                    jarvis.handle_command(user_input)
                except Exception as e:
                    # One bad command must not kill the whole assistant.
                    logging.exception(f"Unhandled error in handle_command: {e}")
                    try:
                        jarvis_say(f"Hit an error processing that, Boss: {e}", Colors.RED)
                    except Exception:
                        pass
                    continue
                finally:
                    # Clear the typing indicator even if the command was silent.
                    try:
                        from core.conversation_bus import conversation_bus as _conv_bus
                        _conv_bus.publish_typing(False)
                    except Exception:
                        pass
                # Check if logout command was issued (e.g., "goodnight jarvis")
                if not jarvis.running:
                    # Logout command already displayed its message, just exit
                    time.sleep(2)  # Brief pause for voice to finish
                    break
    except KeyboardInterrupt:
        pass
    finally:
        # Every exit path must tear the background systems down in order
        # (collectors -> dashboard -> event bus), otherwise collector threads
        # keep publishing into an executor the interpreter already retired.
        try:
            jarvis.stop()
        except Exception as _e:
            logging.error(f"Error during shutdown: {_e}")