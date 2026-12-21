
"""
proactive_intelligence.py - J.A.R.V.I.S Proactive Intelligence System

Adds what the existing systems lack:
  1. AttentionManager   - tracks focus state, gates ALL proactive alerts
  2. FocusTracker       - measures sustained focus duration per workflow
  3. IgnoreTracker      - learns which suggestions user ignores, reduces frequency
  4. PredictiveEngine   - predicts likely next actions from habit patterns
  5. ProactiveScheduler - orchestrates all proactive behaviors with priority + cooldown

Reuses:
  - context_engine.bus (event bus)
  - persistent_memory.HabitAnalyzer (habit data)
  - context_engine.get_context() (live state)
  - existing _COOLDOWN system in context_engine

Does NOT duplicate:
  - Battery alerts (context_engine already handles)
  - Coding streak (context_engine already handles)
  - Distraction detection (context_engine already handles)
  - SuggestionEngine post-command suggestions (jarvis.py already handles)
  - Resume suggestion on startup (persistent_memory already handles)
  - Daily insight (BehaviorTracker already handles)
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# PRIORITY LEVELS
# ---------------------------------------------------------------------------

class Priority:
    CRITICAL = 0   # battery critical, system overheating
    HIGH     = 1   # important reminders, resource warnings
    MEDIUM   = 2   # workflow suggestions, break reminders
    LOW      = 3   # optional hints, companion app suggestions
    SILENT   = 4   # suppressed entirely


# ---------------------------------------------------------------------------
# PROACTIVE MODE  (toggled by the "stop pro" / "start pro" commands)
# ---------------------------------------------------------------------------
# "proactive" → the talking-buddy companion may speak ~every minute.
# "quiet"     → the companion is silent; only *necessary* alerts (breaks,
#               battery, system risk) still fire. This is the state "stop pro"
#               puts the scheduler into.
class Mode:
    PROACTIVE = "proactive"
    QUIET     = "quiet"


# ---------------------------------------------------------------------------
# ATTENTION STATE
# ---------------------------------------------------------------------------

class AttentionState:
    """
    Represents the user's current attention/focus state.
    Controls which priority levels are allowed to interrupt.
    """
    FOCUSED    = "focused"     # deep work — only CRITICAL allowed
    WORKING    = "working"     # normal work — HIGH+ allowed
    IDLE       = "idle"        # idle — all allowed
    GAMING     = "gaming"      # fullscreen game — only CRITICAL allowed
    MEETING    = "meeting"     # call/meeting — only CRITICAL allowed
    RELAXED    = "relaxed"     # browsing/social — all allowed

    # Minimum priority level allowed to interrupt each state
    _INTERRUPT_THRESHOLD: Dict[str, int] = {
        "focused":  Priority.CRITICAL,
        "working":  Priority.HIGH,
        "idle":     Priority.LOW,
        "gaming":   Priority.CRITICAL,
        "meeting":  Priority.CRITICAL,
        "relaxed":  Priority.LOW,
    }

    @staticmethod
    def min_priority_for(state: str) -> int:
        return AttentionState._INTERRUPT_THRESHOLD.get(state, Priority.MEDIUM)


# ---------------------------------------------------------------------------
# ATTENTION MANAGER
# ---------------------------------------------------------------------------

class AttentionManager:
    """
    Tracks the user's current attention state.
    Acts as the gating layer for ALL proactive alerts.
    Infers state from context_engine data — no new tracking.
    """

    def __init__(self):
        self._state = AttentionState.IDLE
        self._state_since = time.time()
        self._lock = threading.Lock()

    def update(self, snap) -> str:
        """
        Infer attention state from a ContextSnapshot.
        Returns the new state string.
        """
        if snap is None:
            return self._state

        wf  = (snap.workflow or "").lower()
        app = (snap.active_app or "").lower()
        win = (snap.active_window or "").lower()

        new_state = AttentionState.IDLE

        # Gaming: fullscreen game detected
        if wf == "gaming" or any(k in app for k in
                ("valorant","minecraft","steam","fortnite","pubg","gta","roblox")):
            new_state = AttentionState.GAMING

        # Meeting: video call detected
        elif wf == "meeting" or any(k in app for k in
                ("zoom","teams","meet","webex")):
            new_state = AttentionState.MEETING

        # Focused: deep coding/designing/writing with low idle
        elif wf in ("coding","designing","writing","data work") and                 (snap.idle_seconds or 0) < 30:
            new_state = AttentionState.FOCUSED

        # Working: any productive workflow
        elif wf in ("coding","designing","writing","data work","studying","email"):
            new_state = AttentionState.WORKING

        # Relaxed: social/entertainment
        elif wf in ("browsing social","watching","listening","gaming"):
            new_state = AttentionState.RELAXED

        # Idle
        elif snap.idle:
            new_state = AttentionState.IDLE

        else:
            new_state = AttentionState.WORKING

        with self._lock:
            if new_state != self._state:
                self._state = new_state
                self._state_since = time.time()

        return new_state

    def get_state(self) -> str:
        with self._lock:
            return self._state

    def state_duration_minutes(self) -> float:
        with self._lock:
            return (time.time() - self._state_since) / 60.0

    def allows(self, priority: int) -> bool:
        """Return True if the given priority level is allowed to interrupt."""
        threshold = AttentionState.min_priority_for(self._state)
        return priority <= threshold


# ---------------------------------------------------------------------------
# FOCUS TRACKER
# ---------------------------------------------------------------------------

class FocusTracker:
    """
    Tracks sustained focus duration per workflow.
    Fires break reminders for any workflow (not just coding).
    Coding streak is already handled by context_engine — this covers the rest.
    """

    # Minutes of sustained focus before suggesting a break (per workflow)
    _BREAK_THRESHOLDS: Dict[str, int] = {
        "coding":    120,   # context_engine handles 180min; we suggest at 120
        "designing": 90,
        "writing":   90,
        "studying":  60,
        "data work": 90,
    }

    # Cooldown between break suggestions per workflow (seconds)
    _BREAK_COOLDOWN = 3600  # 1 hour

    def __init__(self):
        self._focus_start: Dict[str, float] = {}
        self._last_break_suggestion: Dict[str, float] = {}
        self._current_workflow = ""

    def update(self, workflow: str) -> Optional[Tuple[str, int]]:
        """
        Update focus tracking. Returns (workflow, minutes) if break is due,
        else None.
        """
        if not workflow or workflow == "idle":
            self._focus_start.clear()
            self._current_workflow = ""
            return None

        now = time.time()

        # Workflow changed — reset timer for old workflow
        if workflow != self._current_workflow:
            self._current_workflow = workflow
            self._focus_start[workflow] = now
            return None

        # Check if break is due
        threshold_mins = self._BREAK_THRESHOLDS.get(workflow)
        if threshold_mins is None:
            return None

        start = self._focus_start.get(workflow, now)
        elapsed_mins = (now - start) / 60.0

        if elapsed_mins >= threshold_mins:
            # Check cooldown
            last = self._last_break_suggestion.get(workflow, 0.0)
            if now - last >= self._BREAK_COOLDOWN:
                self._last_break_suggestion[workflow] = now
                self._focus_start[workflow] = now  # reset timer
                return (workflow, int(elapsed_mins))

        return None


# ---------------------------------------------------------------------------
# IGNORE TRACKER
# ---------------------------------------------------------------------------

class IgnoreTracker:
    """
    Tracks which suggestion types the user ignores.
    Reduces frequency of ignored suggestions automatically.
    A suggestion is "ignored" if JARVIS fires it but no related command follows.
    """

    _IGNORE_THRESHOLD = 3    # after 3 ignores, halve frequency
    _MAX_IGNORE_MULT  = 8.0  # max multiplier on cooldown (8x = very rare)

    # Persisted under the project's logs dir so learning survives restarts.
    _STORE_PATH = "logs/proactive_learning.json"

    def __init__(self):
        self._ignore_counts: Dict[str, int] = defaultdict(int)
        self._accept_counts: Dict[str, int] = defaultdict(int)
        self._last_suggestion: Optional[str] = None
        self._last_suggestion_time: float = 0.0
        self._lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        try:
            import json, os
            if os.path.exists(self._STORE_PATH):
                with open(self._STORE_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._ignore_counts.update(data.get("ignore", {}))
                self._accept_counts.update(data.get("accept", {}))
        except Exception as exc:
            logging.debug(f"IgnoreTracker: load failed: {exc}")

    def _save(self) -> None:
        try:
            import json, os
            os.makedirs(os.path.dirname(self._STORE_PATH), exist_ok=True)
            with open(self._STORE_PATH, "w", encoding="utf-8") as f:
                json.dump({
                    "ignore": dict(self._ignore_counts),
                    "accept": dict(self._accept_counts),
                }, f)
        except Exception as exc:
            logging.debug(f"IgnoreTracker: save failed: {exc}")

    def record_suggestion(self, suggestion_key: str) -> None:
        with self._lock:
            self._last_suggestion = suggestion_key
            self._last_suggestion_time = time.time()

    def record_command(self, command: str) -> None:
        """Call after every user command to check if last suggestion was acted on."""
        with self._lock:
            if self._last_suggestion and                     (time.time() - self._last_suggestion_time) < 120:
                # User issued a command within 2 min of suggestion — accepted
                self._accept_counts[self._last_suggestion] += 1
                self._last_suggestion = None
            elif self._last_suggestion and                     (time.time() - self._last_suggestion_time) >= 120:
                # No related command — ignored
                self._ignore_counts[self._last_suggestion] += 1
                self._last_suggestion = None
        # Persist outside the lock (best-effort; a disk hiccup must not break us).
        self._save()

    def get_cooldown_multiplier(self, suggestion_key: str) -> float:
        """Return cooldown multiplier based on ignore history. 1.0 = normal."""
        with self._lock:
            ignores = self._ignore_counts.get(suggestion_key, 0)
            accepts = self._accept_counts.get(suggestion_key, 0)
            net = ignores - accepts
            if net <= 0:
                return 1.0
            mult = 2.0 ** min(net // self._IGNORE_THRESHOLD, 3)
            return min(mult, self._MAX_IGNORE_MULT)

    def is_suppressed(self, suggestion_key: str) -> bool:
        """Return True if this suggestion is effectively suppressed (8x cooldown)."""
        return self.get_cooldown_multiplier(suggestion_key) >= self._MAX_IGNORE_MULT


# ---------------------------------------------------------------------------
# PREDICTIVE ENGINE
# ---------------------------------------------------------------------------

class PredictiveEngine:
    """
    Predicts likely next actions from habit patterns.
    Uses persistent_memory.HabitAnalyzer — no new data collection.
    """

    def __init__(self):
        self._cache: Optional[Dict] = None
        self._cache_ts: float = 0.0

    def _get_habits(self) -> Dict:
        now = time.time()
        if self._cache is None or (now - self._cache_ts) > 600:
            try:
                from modules import persistent_memory
                self._cache = persistent_memory.get_habit_insights()
                self._cache_ts = now
            except Exception:
                self._cache = {}
        return self._cache or {}

    def predict_companion_apps(self, current_app: str) -> List[str]:
        """Return apps likely to be opened alongside current_app."""
        habits = self._get_habits()
        cooc = habits.get("cooccurrence", {})
        return cooc.get(current_app.lower().strip(), [])[:3]

    def predict_workflow_for_time(self) -> Optional[str]:
        """Return the workflow typically done at this time of day."""
        habits = self._get_habits()
        h = datetime.now().hour
        if 6 <= h < 12:    bucket = "morning"
        elif 12 <= h < 18: bucket = "afternoon"
        elif 18 <= h < 22: bucket = "evening"
        else:               bucket = "night"
        return habits.get("time_patterns", {}).get(bucket)

    def should_suggest_music(self, workflow: str) -> bool:
        """
        Return True if user habitually plays music during this workflow.
        Checks if any music app co-occurs with coding/designing/writing.
        """
        habits = self._get_habits()
        cooc = habits.get("cooccurrence", {})
        music_apps = {"spotify", "youtube", "gaana", "jiosaavn", "soundcloud"}
        # Check if any music app co-occurs with workflow-related apps
        wf_apps = {
            "coding":    ["kiro","vscode","code","jarvis"],
            "designing": ["figma","canva","photoshop"],
            "writing":   ["word","notion","docs"],
        }
        for app in wf_apps.get(workflow, []):
            companions = cooc.get(app, [])
            if any(m in companions for m in music_apps):
                return True
        return False

    def predict_system_risk(self, snap) -> Optional[Tuple[str, int]]:
        """
        Predict system resource risks.
        Returns (risk_type, severity) or None.
        """
        if snap is None:
            return None
        if not snap.charging and (snap.battery or 100) <= 15:
            return ("battery", Priority.HIGH)
        if (snap.cpu or 0) >= 90:
            return ("cpu", Priority.HIGH)
        if (snap.ram or 0) >= 90:
            return ("ram", Priority.MEDIUM)
        return None



# ---------------------------------------------------------------------------
# PROACTIVE SCHEDULER (Central Orchestrator)
# ---------------------------------------------------------------------------

class ProactiveScheduler:
    """
    Central orchestrator for all proactive intelligence.
    - Polls context every 10s (lightweight, not 2s like context_engine)
    - Gates all alerts through AttentionManager
    - Applies IgnoreTracker cooldown multipliers
    - Fires new proactive scenarios not covered by existing systems
    - Wires into context_engine.bus for event-driven triggers
    """

    _POLL_INTERVAL = 10.0  # seconds

    # Cooldowns for new scenarios (seconds)
    _COOLDOWNS: Dict[str, float] = {
        "break_reminder":       3600.0,   # 1h between break suggestions
        "music_suggestion":     7200.0,   # 2h between music hints
        "system_cpu":           300.0,    # 5min between CPU warnings
        "system_ram":           300.0,    # 5min between RAM warnings
        "late_night":           3600.0,   # 1h between late-night warnings
        "predicted_workflow":   86400.0,  # 24h between time-based predictions
        "companion_app":        1800.0,   # 30min between companion hints
        "companion_chat":       60.0,     # >=60s between talking-buddy lines
        "calendar_event":       900.0,    # per-event dedupe is primary; this bounds repeats
        "email_alert":          1800.0,   # 30min between mail triage pings
        "task_due":             3600.0,   # 1h between task nudges
        "disk_space":           21600.0,  # 6h between disk warnings
        "rain_warning":         21600.0,  # 6h between rain warnings
        "deferred_flush":       300.0,    # min gap between batched-alert flushes
    }

    def __init__(self, jarvis_say_fn: Callable, memory=None):
        # Wrap so EVERY spoken proactive line lands in conversation history:
        # without it, a user reply to a proactive line ("you", "yes") has no
        # assistant message to resolve against and gets a generic reset.
        self._say_raw     = jarvis_say_fn

        def _say(text, *args, **kwargs):
            self._record_spoken(text)
            return jarvis_say_fn(text, *args, **kwargs)

        self._say         = _say
        self._memory      = memory
        self._attention   = AttentionManager()
        self._focus       = FocusTracker()
        self._ignore      = IgnoreTracker()
        self._predictor   = PredictiveEngine()
        self._last_fired: Dict[str, float] = {}
        self._stop_evt    = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._wired       = False
        # Talking-buddy mode + companion chatter state
        self._mode        = Mode.PROACTIVE
        self._mode_lock   = threading.Lock()
        self._last_chat_context: str = ""   # avoids repeating the same prompt
        self._chat_recent: deque = deque(maxlen=8)  # recent companion lines

        # Anticipation state: dedupe sets so each event/mail/task is announced once.
        self._announced_events: deque = deque(maxlen=50)
        self._announced_mail: deque = deque(maxlen=200)
        self._announced_tasks: deque = deque(maxlen=200)
        # Medium-priority alerts deferred while the user is in deep focus.
        self._deferred: deque = deque(maxlen=20)

    # ── Lifecycle ─────────────────────────────────────────────────────────

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._wire_events()
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="ProactiveIntelligence"
        )
        self._thread.start()
        logging.debug("ProactiveIntelligence: started")

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)

    def notify_command(self, command: str) -> None:
        """Call after every user command for ignore tracking."""
        self._ignore.record_command(command)

    # ── Mode control (talking-buddy on/off) ────────────────────────────────

    def set_mode(self, mode: str) -> str:
        """Set proactive/quiet mode. Returns the new mode."""
        with self._mode_lock:
            self._mode = mode if mode in (Mode.PROACTIVE, Mode.QUIET) else Mode.PROACTIVE
        return self._mode

    def get_mode(self) -> str:
        with self._mode_lock:
            return self._mode

    # ── Event wiring ──────────────────────────────────────────────────────

    def _wire_events(self) -> None:
        if self._wired:
            return
        try:
            from modules import context_engine
            context_engine.bus.subscribe("UserActive", self._on_user_active)
            context_engine.bus.subscribe("AppChanged",  self._on_app_changed)
            self._wired = True
        except Exception as exc:
            logging.debug(f"ProactiveIntelligence: event wire failed: {exc}")

    def _on_user_active(self, event: str, data: Any) -> None:
        """When user returns from idle, check if a workflow prediction is useful."""
        try:
            predicted = self._predictor.predict_workflow_for_time()
            if not predicted or predicted in ("general", "idle"):
                return
            if not self._can_fire("predicted_workflow"):
                return
            from modules import context_engine
            snap = context_engine.get_context()
            if snap and snap.workflow and snap.workflow != "idle":
                return  # already in a workflow, no need to predict
            self._fire(
                "predicted_workflow",
                f"Based on your habits, you usually {predicted} around this time, Boss.",
                Priority.LOW
            )
        except Exception as exc:
            logging.debug(f"ProactiveIntelligence._on_user_active: {exc}")

    def _on_app_changed(self, event: str, data: Any) -> None:
        """When app changes, check for companion app suggestion."""
        try:
            new_app = (data or {}).get("to", "")
            if not new_app:
                return
            companions = self._predictor.predict_companion_apps(new_app)
            if not companions:
                return
            key = f"companion_app_{new_app}"
            if not self._can_fire(key):
                return
            if self._ignore.is_suppressed(key):
                return
            c = companions[0]
            self._fire(
                key,
                f"You usually open {c} alongside {new_app}, Boss.",
                Priority.LOW,
                suggestion_key=key
            )
        except Exception as exc:
            logging.debug(f"ProactiveIntelligence._on_app_changed: {exc}")

    # ── Main poll loop ─────────────────────────────────────────────────────

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            try:
                self._tick()
                # Signal liveness to self-healing watchdog
                try:
                    from core import self_healing as _sh
                    _sh.heartbeat("ProactiveIntelligence")
                except Exception:
                    pass
            except Exception as exc:
                logging.debug(f"ProactiveIntelligence._loop: {exc}")
            self._stop_evt.wait(self._POLL_INTERVAL)

    def _tick(self) -> None:
        # Gate: do not fire proactive alerts during startup boot sequence
        try:
            from core.startup_orchestrator import startup_orchestrator as _so
            if not _so.is_boot_complete():
                return
        except Exception:
            pass

        try:
            from modules import context_engine
            snap = context_engine.get_context()
        except Exception:
            return

        if snap is None:
            return

        # Update attention state
        self._attention.update(snap)

        # 1. Break reminder (any sustained focus workflow)
        wf = snap.workflow or "idle"
        break_due = self._focus.update(wf)
        if break_due:
            wf_name, elapsed = break_due
            # Skip if context_engine already handles coding streak at 180min
            if not (wf_name == "coding" and elapsed >= 180):
                self._fire(
                    "break_reminder",
                    f"You've been {wf_name} for {elapsed} minutes, Boss. Consider a short break.",
                    Priority.MEDIUM
                )

        # 2. Music suggestion during focused work (habit-based)
        if wf in ("coding","designing","writing") and                 not snap.media_playing and                 self._predictor.should_suggest_music(wf):
            self._fire(
                "music_suggestion",
                f"You usually play music while {wf}, Boss. Want me to start something?",
                Priority.LOW
            )

        # 3. System resource warnings (CPU/RAM — battery handled by context_engine)
        risk = self._predictor.predict_system_risk(snap)
        if risk:
            risk_type, priority = risk
            if risk_type == "cpu":
                self._fire("system_cpu",
                    f"CPU is at {snap.cpu}%, Boss. System is under heavy load.",
                    priority)
            elif risk_type == "ram":
                self._fire("system_ram",
                    f"RAM usage is at {snap.ram}%, Boss. Consider closing some apps.",
                    priority)

        # 4. Late-night check (BehaviorTracker.late_night_check is defined but never called)
        h = datetime.now().hour
        if 0 <= h < 4 and not snap.idle:
            self._fire(
                "late_night",
                "It's past midnight and you're still active, Boss. You should rest.",
                Priority.MEDIUM
            )

        # 5. Anticipation (calendar / mail / tasks / disk / weather). Each
        #    source is pull-throttled independently so the 10s tick never
        #    hammers a remote API; the dedupe sets ensure one announcement per
        #    event / message / task.
        self._tick_anticipation(snap)

        # 6. Talking-buddy companion chatter — only when in proactive mode,
        #    nothing more urgent fired this tick, and the user is free to chat.
        fired_this_tick = (
            (time.time() - self._last_fired.get("break_reminder", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("system_cpu", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("system_ram", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("late_night", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("music_suggestion", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("calendar_event", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("email_alert", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("task_due", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("disk_space", 0.0)) < 2.0
            or (time.time() - self._last_fired.get("rain_warning", 0.0)) < 2.0
        )
        if self.get_mode() == Mode.PROACTIVE and not fired_this_tick:
            self._maybe_companion_chat(snap)

        # 7. Flush any medium alerts deferred during deep focus, once focus ends.
        self._flush_deferred()

    # ── Anticipation ──────────────────────────────────────────────────────

    # How often each source is actually queried (seconds). Separate from the
    # speech cooldowns above: this throttles the *pull*, not the *speak*.
    _PULL_INTERVALS: Dict[str, float] = {
        "calendar": 60.0,     # cheap, and timing matters
        "mail":     300.0,    # 5 min
        "tasks":    600.0,    # 10 min
        "disk":     600.0,
        "weather":  3600.0,   # hourly
    }

    def _pull_due(self, key: str) -> bool:
        """True if `key`'s source may be queried now, and mark it pulled.

        The timestamp is recorded on every allowed pull, so a source that
        returned nothing still throttles to its interval instead of being
        re-queried on the very next tick.
        """
        now = time.time()
        last = self._last_fired.get(f"pull_{key}", 0.0)
        if now - last < self._PULL_INTERVALS.get(key, 600.0):
            return False
        self._last_fired[f"pull_{key}"] = now
        return True

    def _tick_anticipation(self, snap) -> None:
        """Pull anticipation sources (throttled) and speak what's newly relevant."""
        try:
            from modules import anticipation
        except Exception:
            return

        # Calendar events starting within 15 minutes (once per event).
        if self._pull_due("calendar"):
            nxt = anticipation.next_event_soon(within_minutes=15)
            if nxt:
                ev_id, summary, mins = nxt
                if ev_id not in self._announced_events:
                    self._announced_events.append(ev_id)
                    when = "now" if mins <= 0 else (f"in {mins} minute{'s' if mins != 1 else ''}")
                    self._fire(
                        "calendar_event",
                        f"Heads up, Boss: '{summary}' starts {when}.",
                        Priority.HIGH,
                    )

        # New unread mail (announce only the newest few, once each).
        if self._pull_due("mail"):
            msgs = anticipation.new_important_mail(max_results=10)
            fresh = [m for m in msgs if m.get("id") and m["id"] not in self._announced_mail]
            if fresh and self._can_fire("email_alert"):
                for m in fresh:
                    self._announced_mail.append(m["id"])
                newest = fresh[0]
                sender = (newest.get("from", "") or "someone").split("<")[0].strip()
                count = len(fresh)
                noun = "new email" if count == 1 else f"{count} new emails"
                self._fire(
                    "email_alert",
                    f"You have {noun}, Boss. Latest from {sender}: {newest.get('subject', '(no subject)')}",
                    Priority.MEDIUM,
                )

        # Tasks due today or overdue (once per task).
        if self._pull_due("tasks"):
            due = anticipation.tasks_due_today()
            fresh = [t for t in due if t.get("id") and t["id"] not in self._announced_tasks]
            if fresh:
                for t in fresh:
                    self._announced_tasks.append(t["id"])
                titles = ", ".join(t["title"] for t in fresh[:3])
                more = "" if len(fresh) <= 3 else f" (+{len(fresh)-3} more)"
                self._fire(
                    "task_due",
                    f"You have {len(fresh)} task{'s' if len(fresh) != 1 else ''} due, Boss: {titles}{more}.",
                    Priority.MEDIUM,
                )

        # Low disk space.
        if self._pull_due("disk"):
            low = anticipation.low_disk_space()
            if low:
                free_gb, drive = low
                self._fire(
                    "disk_space",
                    f"Disk space is low on {drive}: only {free_gb} GB free, Boss.",
                    Priority.HIGH,
                )

        # Rain in the configured city.
        if self._pull_due("weather"):
            rain = anticipation.rain_expected()
            if rain:
                self._fire("rain_warning", rain, Priority.LOW)

    # ── Focus batching ────────────────────────────────────────────────────

    def _maybe_defer(self, key: str, message: str, priority: int) -> bool:
        """If the user is in deep focus and this is a medium-priority alert,
        stash it for later instead of interrupting. Returns True if deferred."""
        if priority == Priority.MEDIUM and self._attention.get_state() == AttentionState.FOCUSED:
            self._deferred.append((key, message, priority))
            logging.debug(f"ProactiveIntelligence: deferred [{key}] during focus")
            return True
        return False

    def _flush_deferred(self) -> None:
        """Re-emit deferred alerts once the user leaves deep focus."""
        if not self._deferred:
            return
        if self._attention.get_state() == AttentionState.FOCUSED:
            return
        if not self._can_fire("deferred_flush"):
            return
        pending = list(self._deferred)
        self._deferred.clear()
        if not pending:
            return
        self._last_fired["deferred_flush"] = time.time()
        # Summarize rather than firing each one back-to-back. The alerts were
        # originally blocked by the focus gate, so re-firing them through _fire
        # would just hit the same gate again if the user re-enters focus; here we
        # speak the summary directly once focus has ended.
        if len(pending) == 1:
            _key, message, _priority = pending[0]
            summary = message
        else:
            summary = (f"While you were focused: {pending[0][1]} "
                       f"(and {len(pending) - 1} more.)")
        self._say(summary, "")
        self._ignore.record_suggestion("deferred_flush")

    # _record_spoken is invoked by the wrapped _say in __init__ for every
    # spoken line; no separate call needed at fire sites.

    # ── Talking-buddy companion ───────────────────────────────────────────

    # Offline fallback templates — used when the AI router is unavailable.
    # {app} / {wf} are filled from context; a random one is chosen.
    #
    # DESIGN RULE: these are social check-ins, NOT action promises. Companion
    # chatter fires as a bare spoken line with no executable proposal behind
    # it, so a line that asks "should I X?" invites a "yes" that has nothing to
    # resolve — which previously fell through to the AI router and produced a
    # hallucinated action. Keep these as open-ended conversation starters; any
    # genuinely actionable prompt must go through DialogueContinuityEngine
    # .propose_action() so a "yes" resolves to a real callback.
    _FALLBACK_LINES: List[str] = [
        "Still here, Boss. What are we tackling next?",
        "You've been on {app} for a bit — everything running smoothly?",
        "Quiet on my end. How's the {wf} going?",
        "All systems green, Boss. Just checking in.",
        "Ready when you are, Boss — what's the plan?",
    ]

    def _maybe_companion_chat(self, snap) -> None:
        """Fire a short conversational line, at most once per companion_chat
        cooldown, only when the user is in a chat-friendly attention state."""
        # Don't interrupt deep focus / gaming / meetings with small talk.
        state = self._attention.get_state()
        if state in (AttentionState.FOCUSED, AttentionState.GAMING, AttentionState.MEETING):
            return
        if not self._can_fire("companion_chat"):
            return
        # Do not nudge into an active conversation: if the user spoke recently
        # or JARVIS already has a question/proposal pending, a check-in would
        # hijack the thread (and "Still here, Boss..." right after a reply is
        # noise). The 60s cooldown alone still fired minutes into a chat.
        try:
            from core.dialogue_continuity import continuity_engine
            if continuity_engine.awaiting_input or continuity_engine.active_proposal:
                return
            # A turn (user or assistant) within the last 2 minutes means the
            # conversation is live: a check-in would hijack the thread.
            if continuity_engine.history:
                last_turn = continuity_engine.history[-1]
                if time.time() - last_turn.timestamp < 120.0:
                    logging.debug("ProactiveIntelligence: companion chat skipped — "
                                  "conversation active within the last 2 minutes")
                    return
        except Exception:
            pass
        line = self._compose_chat_line(snap)
        if not line:
            return
        # Companion chatter carries its own attention gating above (it already
        # excludes FOCUSED/GAMING/MEETING) and is intentionally low-volume, so it
        # must not be additionally suppressed by the WORKING priority threshold —
        # otherwise the buddy stays silent during all productive work, which is
        # exactly when a talking buddy should be present. bypass_attention lets it
        # through while still honoring the cooldown/ignore-tracker in _fire.
        # A check-in that asks a question opens a conversational thread: register
        # it so a short reply ("yes", "good", "nothing") is answered as chat
        # instead of hitting the dangling-yes guard or resetting to a generic
        # greeting. Registering before _fire would open the thread even when the
        # line is then suppressed by cooldown, so register only what was spoken:
        # decide by re-checking the cooldown exactly as _fire does.
        _will_speak = (self._can_fire("companion_chat")
                       and line.rstrip().endswith("?"))
        self._fire("companion_chat", line, Priority.LOW,
                   suggestion_key="companion_chat", bypass_attention=True)
        if _will_speak:
            try:
                from core.dialogue_continuity import continuity_engine
                continuity_engine.set_awaiting_input(line)
            except Exception:
                pass

    def _compose_chat_line(self, snap) -> Optional[str]:
        """Build a contextual one-liner. Tries the AI router first, then falls
        back to a rotating template so the buddy never goes silent offline."""
        app = (getattr(snap, "active_app", "") or "").strip()
        wf = (getattr(snap, "workflow", "") or "idle").strip()

        # Avoid generating the exact same context prompt twice in a row.
        context_key = f"{app}|{wf}"

        line = self._ai_chat_line(app, wf)
        if not line:
            line = self._template_line(app, wf)
        if line:
            self._chat_recent.append(line)
            self._last_chat_context = context_key
        return line

    def _ai_chat_line(self, app: str, wf: str) -> Optional[str]:
        """Ask the AI router for a short in-character line. Returns None on any
        failure (router handles provider failover / cooldown internally)."""
        try:
            from core.ai_providers import chat_completion
        except Exception:
            return None

        system = (
            "You are JARVIS, a witty, loyal British butler AI speaking to your "
            "boss. In ONE short sentence (max 18 words), say something natural, "
            "helpful or lightly charming appropriate to the situation. No quotes, "
            "no preamble, no emoji. Address the user as 'Boss'. "
            "Do NOT promise or offer to perform any specific action (no 'should "
            "I...', 'want me to...', 'shall I...') — this is a casual check-in, "
            "and any offer you make cannot be carried out. Keep it social."
        )
        situ = []
        if app:
            situ.append(f"The user is currently in {app}.")
        if wf and wf != "idle":
            situ.append(f"They seem to be {wf}.")
        if not situ:
            situ.append("The user seems to be idle.")
        user_prompt = " ".join(situ) + " Say one short line to check in."

        # Vary temperature so repeated calls don't produce identical phrasing.
        import random as _rnd
        try:
            resp = chat_completion(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.9,
                max_tokens=60,
                timeout=8.0,
            )
        except Exception:
            return None
        if not resp:
            return None
        try:
            choices = resp.get("choices") or []
            content = (choices[0].get("message", {}).get("content") or "").strip()
        except (AttributeError, IndexError, TypeError):
            content = ""
        # Sanity guards: reject empty / overly long / repeated lines.
        if not content or len(content) > 160:
            return None
        if content in self._chat_recent:
            return None
        # Strip surrounding quotes if the model added them.
        return content.strip().strip('"').strip("'")

    def _template_line(self, app: str, wf: str) -> Optional[str]:
        """Deterministic-ish offline fallback so the buddy still speaks."""
        import random as _rnd
        # Rotate through templates not recently used.
        recent = set(self._chat_recent)
        candidates = [t for t in self._FALLBACK_LINES if t.format(app=app or "your session", wf=wf) not in recent]
        if not candidates:
            candidates = self._FALLBACK_LINES
        line = _rnd.choice(candidates).format(app=app or "your session", wf=wf or "workflow")
        return line

    # ── Firing logic ──────────────────────────────────────────────────────

    def _can_fire(self, key: str) -> bool:
        """Check cooldown for a given alert key."""
        base_cooldown = self._COOLDOWNS.get(key, 300.0)
        # Apply ignore multiplier if applicable
        mult = self._ignore.get_cooldown_multiplier(key)
        cooldown = base_cooldown * mult
        now = time.time()
        return (now - self._last_fired.get(key, 0.0)) >= cooldown

    def _fire(self, key: str, message: str, priority: int,
              suggestion_key: Optional[str] = None,
              bypass_attention: bool = False) -> None:
        """
        Fire a proactive alert if:
        1. Cooldown has passed
        2. Attention state allows this priority (unless bypass_attention)
        3. Not suppressed by ignore tracker
        """
        if not self._can_fire(key):
            return
        if not bypass_attention and not self._attention.allows(priority):
            # Deep-focus protection: a medium alert blocked ONLY because the user
            # is heads-down gets stashed and replayed later instead of lost.
            # (Higher-priority alerts blocked here are still simply dropped, and
            # companion chatter bypasses the gate entirely.)
            if not (self._attention.get_state() == AttentionState.FOCUSED
                    and priority == Priority.MEDIUM
                    and self._maybe_defer(key, message, priority)):
                logging.debug(f"ProactiveIntelligence: suppressed [{key}] — attention={self._attention.get_state()}")
                return
            return

        self._last_fired[key] = time.time()

        # Track for ignore detection
        sk = suggestion_key or key
        self._ignore.record_suggestion(sk)

        # Color by priority
        try:
            from utilities.colors import Colors
            color_map = {
                Priority.CRITICAL: Colors.RED,
                Priority.HIGH:     Colors.YELLOW,
                Priority.MEDIUM:   Colors.CYAN,
                Priority.LOW:      Colors.MAGENTA,
            }
            color = color_map.get(priority, Colors.CYAN)
            self._say(message, color)
        except Exception:
            self._say(message, "")
        # (The wrapped _say already records every spoken line into
        # conversation history via _record_spoken — no duplicate here.)

    def _record_spoken(self, message: str) -> None:
        """Best-effort: put a spoken proactive line into conversation history
        and register open questions as pending input."""
        try:
            from core.dialogue_continuity import continuity_engine
            continuity_engine.record_assistant_turn(message, kind="proactive")
            if message.rstrip().endswith("?"):
                continuity_engine.set_awaiting_input(message)
        except Exception:
            pass

    def get_attention_state(self) -> str:
        return self._attention.get_state()

    def get_status(self) -> Dict[str, Any]:
        return {
            "mode":               self.get_mode(),
            "attention_state":    self._attention.get_state(),
            "attention_duration": round(self._attention.state_duration_minutes(), 1),
            "focus_workflow":     self._focus._current_workflow,
        }


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_scheduler: Optional[ProactiveScheduler] = None


def start(jarvis_say_fn: Callable, memory=None) -> None:
    """Initialize and start the proactive intelligence system."""
    global _scheduler
    _scheduler = ProactiveScheduler(jarvis_say_fn, memory)
    _scheduler.start()


def stop() -> None:
    global _scheduler
    if _scheduler:
        _scheduler.stop()


def notify_command(command: str) -> None:
    """Call after every user command for ignore tracking."""
    if _scheduler:
        _scheduler.notify_command(command)


def get_attention_state() -> str:
    """Return current attention state string."""
    if _scheduler:
        return _scheduler.get_attention_state()
    return AttentionState.IDLE


def get_status() -> Dict[str, Any]:
    """Return current proactive intelligence status."""
    if _scheduler:
        return _scheduler.get_status()
    return {}


def allows_interrupt(priority: int = Priority.MEDIUM) -> bool:
    """Return True if current attention state allows an interrupt at given priority."""
    if _scheduler:
        return _scheduler._attention.allows(priority)
    return True


def set_proactive() -> str:
    """Turn the talking-buddy companion ON (speak ~every minute)."""
    if _scheduler:
        return _scheduler.set_mode(Mode.PROACTIVE)
    return Mode.PROACTIVE


def set_quiet() -> str:
    """Turn the talking-buddy companion OFF — only necessary alerts remain."""
    if _scheduler:
        return _scheduler.set_mode(Mode.QUIET)
    return Mode.QUIET


def get_mode() -> str:
    """Return the current proactive mode ('proactive' or 'quiet')."""
    if _scheduler:
        return _scheduler.get_mode()
    return Mode.PROACTIVE

