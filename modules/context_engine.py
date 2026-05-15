from __future__ import annotations
import asyncio, ctypes, logging, re, threading, time
from collections import deque
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.event_bus import EventPriority as _EventPriority
from core.event_bus import bus as _ecosystem_bus
from core.ecosystem_events import Subsystem as _Subsystem
from environment_awareness import EnvTopics

_POLL_INTERVAL  = 2.0
_IDLE_THRESHOLD = 120
_HISTORY_LEN    = 40
_BATTERY_LOW    = 20
_BATTERY_CRIT   = 10
_COOLDOWN: Dict[str, float] = {
    "BatteryLow": 300.0, "BatteryCritical": 60.0,
    "UserIdle": 180.0, "WorkflowChanged": 30.0,
    "CodingStreak": 600.0, "DistractionAlert": 120.0,
}

_WORKFLOW_RULES: List[tuple] = [
    (["code","vscode","vs code","kiro","pycharm","intellij","sublime","atom","vim","neovim","terminal","cmd","powershell","bash","git","github","stackoverflow","localhost","127.0.0.1","debugger","compiler","python","javascript","typescript","react","node"], "coding"),
    (["figma","canva","photoshop","illustrator","xd","sketch","blender","inkscape","gimp","design","wireframe","prototype"], "designing"),
    (["word","docs","notion","obsidian","typora","notepad","writing","essay","document","draft"], "writing"),
    (["excel","sheets","tableau","powerbi","data","jupyter","notebook","pandas","analysis","csv"], "data work"),
    (["zoom","meet","teams","webex","discord","call","meeting","conference","gmeet"], "meeting"),
    (["youtube","netflix","hotstar","primevideo","vlc","mpv","episode","movie","twitch","stream","jiohotstar"], "watching"),
    (["spotify","music","soundcloud","gaana","jiosaavn","listening"], "listening"),
    (["valorant","minecraft","steam","epic games","fortnite","pubg","gta","game","gaming","battlenet","origin","roblox"], "gaming"),
    (["udemy","coursera","khan","lecture","study","learn","tutorial","course","classroom","edx","nptel","byju"], "studying"),
    (["instagram","twitter","facebook","reddit","snapchat","tiktok","social","feed","reels"], "browsing social"),
    (["gmail","outlook","mail","inbox","email","compose"], "email"),
    (["whatsapp","telegram","messenger","chat","message"], "messaging"),
]

_NEUTRAL_APPS = {"explorer","taskbar","desktop","start","jarvis","hud","context_engine","searchhost","shellexperiencehost","startmenuexperiencehost","applicationframehost","systemsettings"}


def _ctx_publish(event_type: str, data: Any, priority: _EventPriority = _EventPriority.MEDIUM) -> None:
    """Publish to the centralized ecosystem bus (non-blocking)."""
    payload = data if isinstance(data, dict) else {"value": data}
    _ecosystem_bus.publish(
        event_type,
        payload,
        priority=priority,
        source="context_engine",
        subsystem=_Subsystem.JARVIS.value,
    )


class ContextSnapshot:
    """Unified snapshot of the current world state."""
    __slots__ = (
        "timestamp", "active_app", "active_window", "browser_tab",
        "media_playing", "media_source", "media_title", "media_status",
        "cpu", "ram", "battery", "charging", "network",
        "idle", "idle_seconds", "workflow", "workflow_confidence",
        "recent_actions", "session_memory",
    )
    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__slots__}
    def __repr__(self) -> str:
        return f"<Context app={self.active_app!r} workflow={self.workflow!r} media={self.media_title!r} idle={self.idle}>"

class _ActivityTracker:
    """Tracks foreground app, window title, browser tab, idle seconds."""
    def get_active_window_info(self) -> Tuple[str, str, str]:
        app_name = win_title = browser_tab = ""
        try:
            import win32gui, win32process, psutil
            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return app_name, win_title, browser_tab
            win_title = win32gui.GetWindowText(hwnd) or ""
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            try:
                app_name = psutil.Process(pid).name().lower().replace(".exe", "")
            except Exception:
                pass
            for b in ("chrome","brave","edge","firefox","opera"):
                if b in app_name or b in win_title.lower():
                    parts = re.split(r"\s[-–]\s", win_title)
                    if len(parts) >= 2:
                        browser_tab = parts[0].strip()
                    break
        except Exception as exc:
            logging.debug(f"ActivityTracker: {exc}")
        return app_name, win_title, browser_tab

    def get_idle_seconds(self) -> float:
        try:
            class _LII(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            lii = _LII()
            lii.cbSize = ctypes.sizeof(lii)
            ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
            millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
            return max(millis / 1000.0, 0.0)
        except Exception:
            return 0.0

class _MediaIntelligence:
    """Reads media state from Windows SMTC (Spotify, YouTube, VLC, etc.)."""
    def get_media_state(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {"playing": False, "source": "", "title": "", "status": "nothing"}
        try:
            from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as _MM
            async def _fetch() -> Dict[str, Any]:
                mgr = await _MM.request_async()
                session = mgr.get_current_session()
                if session is None:
                    return result
                pb = session.get_playback_info()
                status = {4: "playing", 5: "paused", 3: "stopped"}.get(pb.playback_status if pb else 0, "nothing")
                title = ""
                try:
                    props = await session.try_get_media_properties_async()
                    t = (props.title or "").strip()
                    a = (props.artist or "").strip()
                    title = f"{a} - {t}" if a else t
                except Exception:
                    pass
                source = ""
                try:
                    raw = (session.source_app_user_model_id or "").lower()
                    for name in ("spotify","chrome","brave","edge","vlc","firefox"):
                        if name in raw:
                            source = name.capitalize()
                            break
                    if not source:
                        source = raw.split("!")[-1].split(".")[0].capitalize()
                except Exception:
                    pass
                return {"playing": status == "playing", "source": source, "title": title, "status": status}
            result = asyncio.run(_fetch())
        except Exception as exc:
            logging.debug(f"MediaIntelligence: {exc}")
        return result

class _SystemMonitor:
    """Tracks CPU, RAM, battery, network via psutil."""
    def get_system_state(self) -> Dict[str, Any]:
        state: Dict[str, Any] = {"cpu": 0.0, "ram": 0.0, "battery": 100.0, "charging": True, "network": True}
        try:
            import psutil
            state["cpu"] = round(psutil.cpu_percent(interval=None), 1)
            state["ram"] = round(psutil.virtual_memory().percent, 1)
            batt = psutil.sensors_battery()
            if batt:
                state["battery"] = round(batt.percent, 1)
                state["charging"] = bool(batt.power_plugged)
            net = psutil.net_io_counters()
            state["network"] = (net.bytes_sent + net.bytes_recv) > 0
        except Exception as exc:
            logging.debug(f"SystemMonitor: {exc}")
        return state

class _WorkflowDetector:
    """Infers user workflow from app + window + browser tab + media state."""
    def __init__(self):
        self._recent: deque = deque(maxlen=8)
    def infer(self, app: str, window: str, tab: str, media: Dict[str, Any]) -> Tuple[str, float]:
        if app.lower() in _NEUTRAL_APPS:
            return "idle", 0.0
        haystack = f"{app} {window} {tab}".lower()
        scores: Dict[str, float] = {}
        for keywords, label in _WORKFLOW_RULES:
            hits = sum(1 for kw in keywords if kw in haystack)
            if hits:
                scores[label] = hits / max(len(keywords), 1)
        if media.get("playing"):
            src = (media.get("source") or "").lower()
            if "spotify" in src or "music" in haystack:
                scores["listening"] = scores.get("listening", 0.0) + 0.5
            if "youtube" in haystack or "netflix" in haystack:
                scores["watching"] = scores.get("watching", 0.0) + 0.5
        if not scores:
            return "idle", 0.0
        best = max(scores, key=scores.__getitem__)
        conf = min(scores[best] * 4.0, 1.0)
        self._recent.append(best)
        if len(self._recent) >= 3 and list(self._recent)[-3:] == [best, best, best]:
            conf = min(conf + 0.2, 1.0)
        return best, round(conf, 2)

class _SessionMemory:
    """Short-term session state: recent actions, commands, workflow log."""
    def __init__(self):
        self.recent_actions:  deque = deque(maxlen=_HISTORY_LEN)
        self.recent_commands: deque = deque(maxlen=20)
        self.workflow_log:    deque = deque(maxlen=120)
        self.app_history:     deque = deque(maxlen=30)
        self.session_start          = datetime.now().isoformat()
        self._lock                  = threading.Lock()
    def add_action(self, action: str) -> None:
        with self._lock:
            self.recent_actions.append({"time": datetime.now().strftime("%H:%M:%S"), "action": action})
    def add_command(self, command: str) -> None:
        with self._lock:
            self.recent_commands.append({"time": datetime.now().strftime("%H:%M:%S"), "command": command})
    def add_workflow(self, workflow: str) -> None:
        with self._lock:
            self.workflow_log.append({"time": datetime.now().strftime("%H:%M:%S"), "workflow": workflow})
    def add_app(self, app: str) -> None:
        with self._lock:
            if not self.app_history or self.app_history[-1] != app:
                self.app_history.append(app)
    def get_last_workflow(self) -> str:
        with self._lock:
            return self.workflow_log[-1]["workflow"] if self.workflow_log else ""
    def get_workflow_minutes(self, workflow: str) -> int:
        with self._lock:
            count = sum(1 for e in self.workflow_log if e["workflow"] == workflow)
        return max(int(count * _POLL_INTERVAL / 60), 0)
    def get_last_command(self) -> str:
        with self._lock:
            return self.recent_commands[-1]["command"] if self.recent_commands else ""
    def to_dict(self) -> dict:
        with self._lock:
            return {"session_start": self.session_start, "recent_actions": list(self.recent_actions)[-10:], "recent_commands": list(self.recent_commands)[-5:], "app_history": list(self.app_history)[-10:]}
    def count_app_switches(self, window_seconds: int = 60) -> int:
        with self._lock:
            recent = list(self.workflow_log)[-int(window_seconds / _POLL_INTERVAL):]
        if len(recent) < 2:
            return 0
        return sum(1 for i in range(1, len(recent)) if recent[i]["workflow"] != recent[i-1]["workflow"])

class ContextEngine:
    """
    Central brain. Merges all context streams, fires events,
    resolves vague commands, and drives proactive alerts.
    """

    def __init__(self):
        self._activity      = _ActivityTracker()
        self._media         = _MediaIntelligence()
        self._system        = _SystemMonitor()
        self._workflow      = _WorkflowDetector()
        self._memory        = _SessionMemory()
        self._snapshot: Optional[ContextSnapshot] = None
        self._lock          = threading.Lock()
        self._stop_evt      = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_alert: Dict[str, float] = {}
        # Previous state for change detection
        self._prev_app      = ""
        self._prev_tab      = ""
        self._prev_media_title = ""
        self._prev_media_status = "nothing"
        self._prev_workflow = ""
        self._prev_idle     = False
        self._prev_battery  = 100.0

    def _wire_foundation(self):
        """Subscribe to foundation events."""
        _ecosystem_bus.subscribe(EnvTopics.STATE_UPDATED, self._on_foundation_state)
        # Note: We can also subscribe to specific classification events if needed

    def _on_foundation_state(self, event):
        """Update internal snapshot from foundation state."""
        state = event.payload
        now = datetime.now().isoformat()
        
        # Build snapshot from foundation state
        snap = ContextSnapshot(
            timestamp           = now,
            active_app          = state.get("active_app"),
            active_window       = state.get("active_window"),
            browser_tab         = state.get("browser_domain"), # Mapping domain to tab for now
            media_playing       = state.get("media_playing"),
            media_source        = state.get("media_source"),
            media_title         = state.get("media_title"),
            media_status        = "playing" if state.get("media_playing") else "nothing",
            cpu                 = state.get("cpu_usage"),
            ram                 = state.get("ram_usage"),
            battery             = state.get("battery", 100),
            charging            = state.get("charging", True),
            network             = True, # Placeholder
            idle                = state.get("idle"),
            idle_seconds        = state.get("idle_seconds"),
            workflow            = state.get("current_activity"),
            workflow_confidence = state.get("activity_confidence"),
            recent_actions      = list(self._memory.recent_actions)[-5:],
            session_memory      = self._memory.to_dict(),
        )

        with self._lock:
            self._snapshot = snap
            
        # Feed session memory (duplicated for now to maintain history)
        self._memory.add_workflow(snap.workflow)
        self._memory.add_app(snap.active_app)

        # Fire legacy change events
        self._detect_changes(snap)

    # ── Lifecycle ────────────────────────────────────────────────────────────
    def start(self) -> None:
        """Start the background polling loop."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._wire_foundation() # Wire foundation events
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ContextEngine")
        self._thread.start()
        logging.debug("ContextEngine: started (Event-Driven mode)")

    def stop(self) -> None:
        """Graceful shutdown."""
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)
        logging.debug("ContextEngine: stopped")

    # ── Main poll loop ───────────────────────────────────────────────────────
    def _loop(self) -> None:
        """Passive loop, just waiting for stop signal as logic is now event-driven."""
        while not self._stop_evt.is_set():
            # Signal liveness to self-healing watchdog
            try:
                from core import self_healing as _sh
                _sh.heartbeat("ContextEngine")
            except Exception:
                pass
            self._stop_evt.wait(5.0) # Long wait

    def _refresh(self) -> None:
        now = datetime.now().isoformat()
        app, window, tab = self._activity.get_active_window_info()
        idle_secs        = self._activity.get_idle_seconds()
        media            = self._media.get_media_state()
        sys_state        = self._system.get_system_state()
        workflow, conf   = self._workflow.infer(app, window, tab, media)

        idle = idle_secs >= _IDLE_THRESHOLD

        snap = ContextSnapshot(
            timestamp          = now,
            active_app         = app,
            active_window      = window,
            browser_tab        = tab,
            media_playing      = media["playing"],
            media_source       = media["source"],
            media_title        = media["title"],
            media_status       = media["status"],
            cpu                = sys_state["cpu"],
            ram                = sys_state["ram"],
            battery            = sys_state["battery"],
            charging           = sys_state["charging"],
            network            = sys_state["network"],
            idle               = idle,
            idle_seconds       = idle_secs,
            workflow           = workflow,
            workflow_confidence= conf,
            recent_actions     = list(self._memory.recent_actions)[-5:],
            session_memory     = self._memory.to_dict(),
        )

        with self._lock:
            self._snapshot = snap

        # Feed session memory
        self._memory.add_workflow(workflow)
        self._memory.add_app(app)

        # Fire change events
        self._detect_changes(snap)

    def _detect_changes(self, snap: ContextSnapshot) -> None:
        # App changed
        if snap.active_app and snap.active_app != self._prev_app:
            _ctx_publish("AppChanged", {"from": self._prev_app, "to": snap.active_app})
            self._prev_app = snap.active_app

        # Browser tab changed
        if snap.browser_tab and snap.browser_tab != self._prev_tab:
            _ctx_publish("BrowserTabChanged", {"tab": snap.browser_tab})
            self._prev_tab = snap.browser_tab

        # Media events
        if snap.media_title != self._prev_media_title or snap.media_status != self._prev_media_status:
            if snap.media_status == "playing" and self._prev_media_status != "playing":
                _ctx_publish("MediaStarted", {"title": snap.media_title, "source": snap.media_source})
            elif snap.media_status == "paused" and self._prev_media_status == "playing":
                _ctx_publish("MediaPaused", {"title": snap.media_title})
            elif snap.media_status == "nothing" and self._prev_media_status in ("playing","paused"):
                _ctx_publish("MediaStopped", {})
            self._prev_media_title  = snap.media_title
            self._prev_media_status = snap.media_status

        # Workflow changed
        if snap.workflow != self._prev_workflow and snap.workflow != "idle":
            _ctx_publish("WorkflowChanged", {"from": self._prev_workflow, "to": snap.workflow})
            self._prev_workflow = snap.workflow

        # Idle state changed
        if snap.idle and not self._prev_idle:
            _ctx_publish("UserIdle", {"seconds": snap.idle_seconds})
        elif not snap.idle and self._prev_idle:
            _ctx_publish("UserActive", {})
        self._prev_idle = snap.idle

        # Battery alerts
        if not snap.charging:
            if snap.battery <= _BATTERY_CRIT:
                self._fire_alert("BatteryCritical", {"battery": snap.battery})
            elif snap.battery <= _BATTERY_LOW:
                self._fire_alert("BatteryLow", {"battery": snap.battery})
        self._prev_battery = snap.battery

        # Distraction detection: many workflow switches in 60s
        switches = self._memory.count_app_switches(60)
        if switches >= 10:
            self._fire_alert("DistractionAlert", {"switches": switches})

        # Coding streak alert
        coding_mins = self._memory.get_workflow_minutes("coding")
        if coding_mins >= 180:
            self._fire_alert("CodingStreak", {"minutes": coding_mins})

    def _fire_alert(self, event: str, data: Any) -> None:
        """Publish event only if cooldown has passed."""
        now = time.time()
        cooldown = _COOLDOWN.get(event, 60.0)
        if now - self._last_alert.get(event, 0.0) >= cooldown:
            self._last_alert[event] = now
            pri = (
                _EventPriority.HIGH
                if event in ("BatteryCritical", "BatteryLow")
                else _EventPriority.MEDIUM
            )
            _ctx_publish(event, data, priority=pri)

    # ── Public API ───────────────────────────────────────────────────────────
    def get_context(self) -> Optional[ContextSnapshot]:
        """Return the latest context snapshot (thread-safe)."""
        with self._lock:
            return self._snapshot

    def get_summary(self) -> str:
        """Human-readable one-liner of current state for JARVIS responses."""
        snap = self.get_context()
        if snap is None:
            return "Context not yet available."
        parts = []
        if snap.workflow and snap.workflow != "idle":
            parts.append(f"You are currently {snap.workflow}")
        if snap.active_app:
            parts.append(f"{snap.active_app} is active")
        if snap.browser_tab:
            parts.append(f"browsing '{snap.browser_tab}'")
        if snap.media_playing and snap.media_title:
            parts.append(f"playing '{snap.media_title}' on {snap.media_source}")
        elif snap.media_status == "paused" and snap.media_title:
            parts.append(f"'{snap.media_title}' is paused")
        if snap.idle:
            mins = int(snap.idle_seconds // 60)
            parts.append(f"idle for {mins} min")
        if not snap.charging and snap.battery <= 30:
            parts.append(f"battery at {snap.battery}%")
        return ". ".join(parts) + "." if parts else "System is idle."

    def log_command(self, command: str) -> None:
        """Feed a JARVIS command into session memory."""
        self._memory.add_command(command)
        self._memory.add_action(f"command: {command}")

    def log_action(self, action: str) -> None:
        """Feed an arbitrary action into session memory."""
        self._memory.add_action(action)

    # Phrases that are ALWAYS contextual — must never reach web search
    _CONTEXTUAL_TRIGGERS = (
        "last used", "last app", "previous app", "last opened",
        "what i was", "what was i", "where i left", "left off",
        "my work", "my session", "my project", "my last",
        "continue coding", "continue working", "continue designing",
        "continue writing", "continue studying", "resume work",
        "resume session", "resume coding", "go back to",
        "reopen", "restore session", "previous session",
        "open it again", "open that again",
    )

    # Workflow → best app to restore
    _WORKFLOW_APP_MAP = {
        "coding":          "vscode",
        "designing":       "figma",
        "writing":         "word",
        "data work":       "excel",
        "studying":        "chrome",
        "email":           "gmail",
        "meeting":         "zoom",
        "gaming":          None,   # can't restore a game generically
        "watching":        "youtube",
        "listening":       "spotify",
        "messaging":       "whatsapp",
        "browsing social": "chrome",
    }

    def is_contextual(self, command: str) -> bool:
        """
        Returns True if the command is a contextual/memory reference that must
        NEVER be routed to web search or generic app launch.
        """
        cmd = command.lower().strip()
        return any(t in cmd for t in self._CONTEXTUAL_TRIGGERS)

    def resolve_with_plan(self, command: str) -> Dict[str, Any]:
        """
        Full intent resolution pipeline. Returns an execution plan dict:
        {
            "resolved":    str,    # concrete command to execute
            "intent":      str,    # contextual_open | media_control | workflow_restore | ...
            "source":      str,    # what data source was used
            "confidence":  float,  # 0.0 - 1.0
            "fallback":    bool,   # True if we couldn't resolve confidently
            "clarify":     list,   # options to present if confidence is medium
        }
        """
        snap = self.get_context()
        cmd  = command.lower().strip()

        # ── 1. Media controls ────────────────────────────────────────────────
        if cmd in ("pause this", "pause it", "pause that"):
            if snap and snap.media_playing:
                return {"resolved": "pause", "intent": "media_control",
                        "source": "media_state", "confidence": 1.0,
                        "fallback": False, "clarify": []}
        if cmd in ("resume music", "resume that", "resume it",
                   "play it", "continue music", "unpause"):
            return {"resolved": "resume", "intent": "media_control",
                    "source": "media_state", "confidence": 1.0,
                    "fallback": False, "clarify": []}

        # ── 2. Last used app ─────────────────────────────────────────────────
        _last_app_phrases = (
            "open my last used app", "open last used app",
            "open last app", "open previous app",
            "open my last app", "reopen last app",
            "open it again", "open that again",
        )
        if any(p in cmd for p in _last_app_phrases):
            with self._memory._lock:
                history = [a for a in list(self._memory.app_history)
                           if a and a not in _NEUTRAL_APPS]
            if history:
                # Most recent app that isn't the current one
                current = snap.active_app if snap else ""
                candidates = [a for a in reversed(history) if a != current]
                if candidates:
                    app = candidates[0]
                    return {"resolved": f"open {app}", "intent": "contextual_open",
                            "source": "app_history", "confidence": 0.95,
                            "fallback": False, "clarify": []}
                # Only one app in history
                return {"resolved": f"open {history[-1]}", "intent": "contextual_open",
                        "source": "app_history", "confidence": 0.85,
                        "fallback": False, "clarify": []}
            return {"resolved": "", "intent": "contextual_open",
                    "source": "app_history", "confidence": 0.0,
                    "fallback": True,
                    "clarify": ["No recent app history found."]}

        # ── 3. Workflow restore / "continue where I left off" ────────────────
        _restore_phrases = (
            "open what i was working on", "continue where i left off",
            "continue my session", "reopen my work", "go back to work",
            "open my last project", "what was i doing", "restore session",
            "resume my work", "resume session", "resume previous session",
            "continue working", "pick up where i left off",
        )
        if any(p in cmd for p in _restore_phrases):
            wf = (snap.workflow if snap else "") or self._memory.get_last_workflow()
            app = self._WORKFLOW_APP_MAP.get(wf)
            if app:
                return {"resolved": f"open {app}", "intent": "workflow_restore",
                        "source": f"workflow:{wf}", "confidence": 0.9,
                        "fallback": False, "clarify": []}
            # Fallback: use active app from history
            with self._memory._lock:
                history = [a for a in list(self._memory.app_history)
                           if a and a not in _NEUTRAL_APPS]
            if history:
                candidates = list(dict.fromkeys(reversed(history)))[:3]
                if len(candidates) == 1:
                    return {"resolved": f"open {candidates[0]}",
                            "intent": "workflow_restore",
                            "source": "app_history", "confidence": 0.75,
                            "fallback": False, "clarify": []}
                return {"resolved": "", "intent": "workflow_restore",
                        "source": "app_history", "confidence": 0.5,
                        "fallback": False,
                        "clarify": candidates}
            return {"resolved": "", "intent": "workflow_restore",
                    "source": "none", "confidence": 0.0,
                    "fallback": True, "clarify": []}

        # ── 4. Workflow-specific continue ────────────────────────────────────
        _workflow_continue = {
            "coding":    ("coding session", "continue coding", "resume coding",
                          "back to coding", "continue code"),
            "designing": ("designing session", "continue designing",
                          "resume designing", "back to design"),
            "writing":   ("writing session", "continue writing",
                          "resume writing", "back to writing"),
            "studying":  ("study session", "continue studying",
                          "resume studying", "back to studying"),
        }
        for wf, phrases in _workflow_continue.items():
            if any(p in cmd for p in phrases):
                app = self._WORKFLOW_APP_MAP.get(wf)
                if app:
                    return {"resolved": f"open {app}",
                            "intent": "workflow_restore",
                            "source": f"explicit:{wf}", "confidence": 0.95,
                            "fallback": False, "clarify": []}

        # ── 5. Mute notifications ────────────────────────────────────────────
        if "mute notifications" in cmd or "silence notifications" in cmd:
            return {"resolved": "mute", "intent": "system_command",
                    "source": "keyword", "confidence": 1.0,
                    "fallback": False, "clarify": []}

        # ── 6. Reply to him/her ──────────────────────────────────────────────
        if cmd in ("reply to him", "reply to her", "reply to them"):
            last_cmd = self._memory.get_last_command()
            m = re.search(r"reply to (\w+)", last_cmd)
            if m:
                return {"resolved": f"reply to {m.group(1)}",
                        "intent": "messaging", "source": "command_history",
                        "confidence": 0.85, "fallback": False, "clarify": []}

        # ── 7. Generic "last" / "previous" safety net ───────────────────────
        if self.is_contextual(cmd):
            # We know it's contextual but couldn't resolve specifically.
            # Return fallback=True so caller can ask for clarification
            # instead of sending to Google.
            with self._memory._lock:
                history = [a for a in list(self._memory.app_history)
                           if a and a not in _NEUTRAL_APPS]
            candidates = list(dict.fromkeys(reversed(history)))[:3]
            return {"resolved": "", "intent": "contextual_open",
                    "source": "app_history", "confidence": 0.4,
                    "fallback": True,
                    "clarify": candidates if candidates else []}

        # ── Not a contextual command ─────────────────────────────────────────
        return {"resolved": command, "intent": "passthrough",
                "source": "none", "confidence": 1.0,
                "fallback": False, "clarify": []}

    def resolve(self, command: str) -> str:
        """
        Lightweight resolve — returns a concrete command string or the original.
        For full execution plan use resolve_with_plan().
        """
        plan = self.resolve_with_plan(command)
        return plan["resolved"] if plan["resolved"] else command

    def what_am_i_doing(self) -> str:
        """Answer: what is the user currently doing?"""
        return self.get_summary()

    def get_workflow(self) -> str:
        """Return current workflow label."""
        snap = self.get_context()
        return snap.workflow if snap else "unknown"

    def is_media_playing(self) -> bool:
        snap = self.get_context()
        return bool(snap and snap.media_playing)

    def get_active_app(self) -> str:
        snap = self.get_context()
        return snap.active_app if snap else ""


# ── Module-level singleton ───────────────────────────────────────────────────
_engine = ContextEngine()

def start() -> None:
    """Start the context engine background service."""
    _engine.start()

def stop() -> None:
    """Stop the context engine."""
    _engine.stop()

def get_context() -> Optional[ContextSnapshot]:
    """Return the latest ContextSnapshot."""
    return _engine.get_context()

def get_summary() -> str:
    """Return a human-readable summary of current state."""
    return _engine.get_summary()

def resolve(command: str) -> str:
    """Resolve a vague command using live context."""
    return _engine.resolve(command)

def is_contextual(command: str) -> bool:
    """Return True if command is a contextual/memory reference (must never go to web search)."""
    return _engine.is_contextual(command)

def resolve_with_plan(command: str) -> Dict[str, Any]:
    """Full intent resolution pipeline — returns execution plan dict."""
    return _engine.resolve_with_plan(command)

def log_command(command: str) -> None:
    """Feed a command into session memory."""
    _engine.log_command(command)

def log_action(action: str) -> None:
    """Feed an action into session memory."""
    _engine.log_action(action)

bus = _ecosystem_bus

