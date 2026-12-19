"""
persistent_memory.py - J.A.R.V.I.S Long-Term Persistent Memory System

Adds what the existing systems lack:
  1. WorkflowSnapshot  - saves active apps+workflow on session end, restores on start
  2. HabitAnalyzer     - mines logs.json for co-occurrence patterns (kiro+brave+spotify)
  3. ProjectMemory     - named project sessions ("jarvis project", "remonk")
  4. TimePatternMemory - time-of-day workflow patterns (codes at night, etc.)
  5. PersistentMemoryEngine - orchestrates all layers, hooks into event bus

Storage: sessions.json (new file, separate from memory.json)
Reuses:  JarvisMemory, JarvisLogger, context_engine.bus, BehaviorTracker patterns
Does NOT duplicate: app_usage, command_frequency, music_preferences, tasks, routines
"""

from __future__ import annotations
from memory.persistent_memory import JarvisMemory
import json, logging, os, re, threading, time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

_SESSIONS_FILE = "logs/sessions.json"
_MAX_SNAPSHOTS = 30       # keep last 30 session snapshots
_MAX_PROJECTS  = 50       # keep last 50 named projects
_DECAY_DAYS    = 30       # habits older than 30 days get lower weight
_MIN_CO_COUNT  = 2        # minimum co-occurrences to form a habit
_PROACTIVE_COOLDOWN = 86400  # 24h between same proactive suggestion


class WorkflowSnapshot:
    __slots__ = ("timestamp","workflow","active_apps","media_title",
                 "media_source","browser_tab","label","confidence")
    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k, ""))
    def to_dict(self):
        return {k: getattr(self, k) for k in self.__slots__}
    @classmethod
    def from_dict(cls, d):
        return cls(**d)
    def age_hours(self):
        try:
            from utilities.day_boundary import DayBoundaryManager
            ts = DayBoundaryManager.parse_to_aware_datetime(self.timestamp)
            now = DayBoundaryManager.get_now_aware()
            return (now - ts).total_seconds() / 3600
        except Exception:
            return 9999.0
    def is_recent(self, hours=20.0):
        return self.age_hours() <= hours


class HabitAnalyzer:
    _LOG_FILE = "logs/logs.json"
    _SKIP_APPS = {"my last used","it","morning","routine project mode",
                  "youtube on friday at 16:27","youtube in brave and pl"}

    @staticmethod
    def _load_logs():
        import json, os
        try:
            if not os.path.exists(HabitAnalyzer._LOG_FILE):
                return []
            with open(HabitAnalyzer._LOG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    @staticmethod
    def get_frequent_apps(top_n=5):
        from collections import Counter
        logs = HabitAnalyzer._load_logs()
        counts = Counter()
        for e in logs:
            if e.get("intent") == "open_app" and e.get("success"):
                app = (e.get("app") or "").strip().lower()
                if app and app not in HabitAnalyzer._SKIP_APPS and len(app) > 1:
                    counts[app] += 1
        return counts.most_common(top_n)

    @staticmethod
    def get_app_cooccurrence(window_minutes=30):
        from collections import Counter, defaultdict
        from datetime import datetime
        logs = HabitAnalyzer._load_logs()
        open_logs = [e for e in logs
                     if e.get("intent") == "open_app" and e.get("success") and e.get("app")]
        pairs = Counter()
        for i, entry in enumerate(open_logs):
            try:
                t1 = datetime.strptime(entry["timestamp"], "%Y-%m-%d %H:%M:%S")
            except Exception:
                continue
            app1 = entry["app"].strip().lower()
            for j in range(i + 1, len(open_logs)):
                other = open_logs[j]
                try:
                    t2 = datetime.strptime(other["timestamp"], "%Y-%m-%d %H:%M:%S")
                except Exception:
                    continue
                if (t2 - t1).total_seconds() > window_minutes * 60:
                    break
                app2 = other["app"].strip().lower()
                if app1 != app2:
                    key = tuple(sorted([app1, app2]))
                    pairs[key] += 1
        result = defaultdict(list)
        for (a, b), count in pairs.items():
            if count >= _MIN_CO_COUNT:
                if b not in result[a]: result[a].append(b)
                if a not in result[b]: result[b].append(a)
        return dict(result)

    @staticmethod
    def get_time_patterns():
        from collections import Counter
        from datetime import datetime
        logs = HabitAnalyzer._load_logs()
        buckets = {"morning": Counter(), "afternoon": Counter(),
                   "evening": Counter(), "night": Counter()}
        for entry in logs:
            if entry.get("intent") != "open_app" or not entry.get("success"):
                continue
            try:
                ts = datetime.strptime(entry["timestamp"], "%Y-%m-%d %H:%M:%S")
                h = ts.hour
            except Exception:
                continue
            app = (entry.get("app") or "").lower()
            wf = "general"
            if any(k in app for k in ["kiro","vscode","code","jarvis"]):
                wf = "coding"
            elif any(k in app for k in ["instagram","snapchat","whatsapp","discord"]):
                wf = "social"
            elif any(k in app for k in ["youtube","netflix","crex","hotstar"]):
                wf = "entertainment"
            elif any(k in app for k in ["word","notion","docs"]):
                wf = "writing"
            if 6 <= h < 12:    buckets["morning"][wf] += 1
            elif 12 <= h < 18: buckets["afternoon"][wf] += 1
            elif 18 <= h < 22: buckets["evening"][wf] += 1
            else:               buckets["night"][wf] += 1
        result = {}
        for bucket, counter in buckets.items():
            if counter:
                result[bucket] = counter.most_common(1)[0][0]
        return result

    @staticmethod
    def get_preferred_browser():
        from collections import Counter
        logs = HabitAnalyzer._load_logs()
        counts = Counter()
        for entry in logs:
            b = entry.get("browser")
            if b and isinstance(b, str) and b.strip():
                counts[b.strip().lower()] += 1
        return counts.most_common(1)[0][0] if counts else None


class ProjectMemory:
    """
    Named project/session memory.
    A project is a named collection of apps + workflow + optional notes.
    Stored in sessions.json under 'projects' key.
    """

    def __init__(self, store: "_SessionStore"):
        self._store = store

    def save_project(self, name: str, apps: list, workflow: str,
                     notes: str = "") -> None:
        """Save or update a named project."""
        projects = self._store.data.setdefault("projects", {})
        key = name.lower().strip()
        projects[key] = {
            "name":      name,
            "apps":      apps,
            "workflow":  workflow,
            "notes":     notes,
            "updated":   datetime.now().isoformat(),
            "use_count": projects.get(key, {}).get("use_count", 0) + 1,
        }
        # Trim to max
        if len(projects) > _MAX_PROJECTS:
            oldest = sorted(projects.items(), key=lambda x: x[1].get("updated",""))[0][0]
            del projects[oldest]
        self._store.save()

    def get_project(self, name: str) -> Optional[dict]:
        """Get a project by exact or fuzzy name."""
        import difflib
        projects = self._store.data.get("projects", {})
        key = name.lower().strip()
        if key in projects:
            return projects[key]
        matches = difflib.get_close_matches(key, list(projects.keys()), n=1, cutoff=0.6)
        return projects[matches[0]] if matches else None

    def list_projects(self) -> List[dict]:
        """Return all projects sorted by recency."""
        projects = self._store.data.get("projects", {})
        return sorted(projects.values(), key=lambda x: x.get("updated",""), reverse=True)

    def get_most_recent(self) -> Optional[dict]:
        """Return the most recently used project."""
        projects = self.list_projects()
        return projects[0] if projects else None

    def auto_detect_and_save(self, snapshot: WorkflowSnapshot) -> Optional[str]:
        """
        Auto-detect project name from active window title and save.
        Returns project name if saved, None otherwise.
        """
        title = (snapshot.browser_tab or "").lower()
        apps  = snapshot.active_apps if isinstance(snapshot.active_apps, list) else []

        # Try to extract project name from window title
        # e.g. "context_engine.py - J.A.R.V.I.S - Kiro" -> "J.A.R.V.I.S"
        patterns = [
            r"[-|] ([A-Z][A-Za-z0-9 .]+) [-|]",  # "- ProjectName -"
            r"([A-Za-z0-9_]+\.py)",               # Python file
            r"([A-Za-z0-9_-]+)\.docx",            # Word doc
        ]
        name = None
        for pat in patterns:
            m = re.search(pat, snapshot.browser_tab or "")
            if m:
                name = m.group(1).strip()
                break

        if name and len(name) > 2:
            self.save_project(name, apps, snapshot.workflow)
            return name
        return None


class _SessionStore:
    """
    Lightweight JSON store for sessions.json.
    Handles load/save with corruption safety.
    """

    def __init__(self, path: str = _SESSIONS_FILE):
        self.path = path
        self.data: dict = {}
        self._lock = threading.Lock()
        self.load()

    def load(self) -> None:
        with self._lock:
            try:
                if os.path.exists(self.path):
                    with open(self.path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        self.data = loaded
                        return
            except Exception as exc:
                logging.warning(f"SessionStore: load failed ({exc}), starting fresh")
            self.data = {}

    def save(self) -> None:
        with self._lock:
            try:
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2)
                
                # Robust replace for Windows (handles temp locks from AV or other threads)
                max_retries = 5
                for i in range(max_retries):
                    try:
                        if os.path.exists(self.path):
                            os.replace(tmp, self.path)
                        else:
                            os.rename(tmp, self.path)
                        break
                    except OSError as e:
                        if i == max_retries - 1:
                            raise e
                        time.sleep(0.1 * (i + 1))
            except Exception as exc:
                logging.error(f"SessionStore: save failed: {exc}")

    def get_snapshots(self) -> List[dict]:
        return self.data.get("snapshots", [])

    def add_snapshot(self, snap: WorkflowSnapshot) -> None:
        snaps = self.data.setdefault("snapshots", [])
        snaps.append(snap.to_dict())
        if len(snaps) > _MAX_SNAPSHOTS:
            snaps[:] = snaps[-_MAX_SNAPSHOTS:]
        self.save()

    def get_last_snapshot(self) -> Optional[WorkflowSnapshot]:
        snaps = self.get_snapshots()
        if not snaps:
            return None
        return WorkflowSnapshot.from_dict(snaps[-1])

    def get_snapshots_by_workflow(self, workflow: str) -> List[WorkflowSnapshot]:
        return [WorkflowSnapshot.from_dict(s) for s in self.get_snapshots()
                if s.get("workflow") == workflow]


class PersistentMemoryEngine:
    """
    Orchestrates all persistent memory layers.
    Hooks into context_engine.bus for event-driven updates.
    Called by JarvisEngine on startup and shutdown.
    """

    def __init__(self):
        self._store    = _SessionStore()
        self.projects  = ProjectMemory(self._store)
        self._lock     = threading.Lock()
        self._last_proactive: Dict[str, float] = {}
        self._habits_cache: Optional[dict] = None
        self._habits_ts: float = 0.0

    # ── Startup ──────────────────────────────────────────────────────────────

    def on_startup(self, jarvis_say_fn, memory) -> None:
        """
        Called once when JARVIS starts.
        1. Check if there is a recent session snapshot to restore
        2. Show proactive resume suggestion if appropriate
        3. Wire event bus subscriptions
        """
        self._wire_events()
        self._check_resume_suggestion(jarvis_say_fn, memory)

    def _wire_events(self) -> None:
        """Subscribe to context_engine events for automatic memory updates."""
        try:
            from modules import context_engine
            context_engine.bus.subscribe("WorkflowChanged", self._on_workflow_changed)
            context_engine.bus.subscribe("AppChanged",      self._on_app_changed)
        except Exception as exc:
            logging.debug(f"PersistentMemory: event wire failed: {exc}")

    def _on_workflow_changed(self, event: str, data: dict) -> None:
        """Auto-save snapshot when workflow changes."""
        try:
            from modules import context_engine
            snap = context_engine.get_context()
            if snap and snap.workflow and snap.workflow != "idle":
                self._save_snapshot_from_context(snap)
        except Exception as exc:
            logging.debug(f"PersistentMemory._on_workflow_changed: {exc}")

    def _on_app_changed(self, event: str, data: dict) -> None:
        """Track app transitions for co-occurrence learning (no-op, HabitAnalyzer reads logs)."""
        pass

    # ── Shutdown ─────────────────────────────────────────────────────────────

    def on_shutdown(self, memory=None) -> None:
        """
        Called when JARVIS shuts down (goodnight / exit).
        Saves a final session snapshot.
        """
        try:
            from modules import context_engine
            snap = context_engine.get_context()
            if snap:
                self._save_snapshot_from_context(snap)
                logging.debug("PersistentMemory: shutdown snapshot saved")
        except Exception as exc:
            logging.debug(f"PersistentMemory.on_shutdown: {exc}")

    def _save_snapshot_from_context(self, snap) -> None:
        """Build and store a WorkflowSnapshot from a ContextSnapshot."""
        ws = WorkflowSnapshot(
            timestamp   = datetime.now().isoformat(),
            workflow    = snap.workflow or "idle",
            active_apps = [snap.active_app] if snap.active_app else [],
            media_title = snap.media_title or "",
            media_source= snap.media_source or "",
            browser_tab = snap.browser_tab or "",
            label       = snap.active_window or "",
            confidence  = str(snap.workflow_confidence or 0),
        )
        self._store.add_snapshot(ws)
        # Auto-detect and save project
        self.projects.auto_detect_and_save(ws)

    # ── Resume suggestion ────────────────────────────────────────────────────

    def _check_resume_suggestion(self, jarvis_say_fn, memory) -> None:
        """
        On startup, check if there is a recent session worth resuming.
        Only fires if last snapshot is < 20 hours old and workflow is meaningful.
        """
        last = self._store.get_last_snapshot()
        if not last:
            return
        if not last.is_recent(hours=20):
            return
        wf = last.workflow
        if not wf or wf in ("idle", "general"):
            return
        # Cooldown: don't suggest same workflow twice in 24h
        key = f"resume_{wf}"
        now = time.time()
        if now - self._last_proactive.get(key, 0) < _PROACTIVE_COOLDOWN:
            return
        self._last_proactive[key] = now

        age_h = last.age_hours()
        if age_h < 1:
            time_str = "a few minutes ago"
        elif age_h < 2:
            time_str = "about an hour ago"
        else:
            time_str = f"about {int(age_h)} hours ago"

        msg = f"You were {wf} {time_str}, Boss. Want to resume?"
        if last.browser_tab:
            msg = f"You were {wf} ({last.browser_tab}) {time_str}. Resume?"
        jarvis_say_fn(msg, "\033[96m")  # Colors.CYAN equivalent

        # Register a pending action for the resume suggestion
        try:
            from modules.action_context import action_ctx, PendingAction, ActionType
            from core.dialogue_continuity import continuity_engine, ConversationProposal
            
            def _confirm_resume(action: PendingAction):
                try:
                    import jarvis as _j
                    if getattr(_j, "_engine_instance", None):
                        plan = self.get_resume_plan()
                        resolved = plan.get("resolved")
                        if resolved:
                            _j.jarvis_say(f"Opening your session now, Boss.", "\033[92m")
                            import threading
                            threading.Thread(
                                target=_j._engine_instance.handle_command,
                                args=(resolved,),
                                daemon=True
                            ).start()
                            return True, "Restoring session."
                    return False, "Engine not loaded yet."
                except Exception as e:
                    return False, str(e)

            def _cancel_resume(action: PendingAction):
                import random
                responses = [
                    "Understood, Sir.",
                    "Very well. Standing by.",
                    "Alright. I won't reopen the session."
                ]
                return True, random.choice(responses)

            # 1. Register in action context
            action_ctx.set_pending(PendingAction(
                type=ActionType.TASK_CONFIRMATION,
                target="proactive_resume",
                payload={"workflow": wf},
                source="persistent_memory",
                description=f"Resume your recent {wf} session",
                execute_fn=_confirm_resume,
                cancel_fn=_cancel_resume,
            ))

            # 2. Register in dialogue continuity engine
            def _confirm_proposal(prop: ConversationProposal):
                success, msg = _confirm_resume(None)
                return success, msg

            def _reject_proposal(prop: ConversationProposal):
                _, msg = _cancel_resume(None)
                return True, msg

            continuity_engine.set_proposal(ConversationProposal(
                id="proactive_resume",
                text=msg,
                intent="workflow_restore",
                payload={"workflow": wf},
                on_accept=_confirm_proposal,
                on_reject=_reject_proposal,
            ))
        except Exception as e:
            logging.debug(f"PersistentMemory: failed to register pending resume action: {e}")

    # ── Public retrieval API ─────────────────────────────────────────────────

    def get_last_session(self) -> Optional[WorkflowSnapshot]:
        """Return the most recent session snapshot."""
        return self._store.get_last_snapshot()

    def get_last_workflow_session(self, workflow: str) -> Optional[WorkflowSnapshot]:
        """Return the most recent snapshot for a specific workflow."""
        snaps = self._store.get_snapshots_by_workflow(workflow)
        return snaps[-1] if snaps else None

    def get_resume_plan(self) -> Dict[str, Any]:
        """
        Build a resume plan from the last session.
        Returns dict compatible with context_engine.resolve_with_plan() format.
        """
        last = self._store.get_last_snapshot()
        if not last or not last.is_recent(hours=48):
            return {"resolved": "", "intent": "workflow_restore",
                    "source": "none", "confidence": 0.0,
                    "fallback": True, "clarify": []}

        wf = last.workflow
        _wf_app_map = {
            "coding":    "vscode", "designing": "figma",
            "writing":   "word",   "data work":  "excel",
            "studying":  "chrome", "email":      "gmail",
            "watching":  "youtube","listening":  "spotify",
        }
        app = _wf_app_map.get(wf)
        if app:
            return {"resolved": f"open {app}", "intent": "workflow_restore",
                    "source": f"session_snapshot:{wf}",
                    "confidence": 0.88, "fallback": False, "clarify": []}

        apps = last.active_apps if isinstance(last.active_apps, list) else []
        if apps:
            return {"resolved": f"open {apps[0]}", "intent": "workflow_restore",
                    "source": "session_snapshot", "confidence": 0.75,
                    "fallback": False, "clarify": apps[:3]}

        return {"resolved": "", "intent": "workflow_restore",
                "source": "none", "confidence": 0.0,
                "fallback": True, "clarify": []}

    def get_habit_insights(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Return cached habit analysis. Refreshes every 10 minutes.
        """
        now = time.time()
        if force_refresh or (now - self._habits_ts > 600) or self._habits_cache is None:
            self._habits_cache = {
                "frequent_apps":   HabitAnalyzer.get_frequent_apps(5),
                "cooccurrence":    HabitAnalyzer.get_app_cooccurrence(30),
                "time_patterns":   HabitAnalyzer.get_time_patterns(),
                "preferred_browser": HabitAnalyzer.get_preferred_browser(),
            }
            self._habits_ts = now
        return self._habits_cache

    def get_coworkers_for_app(self, app: str) -> List[str]:
        """Return apps frequently opened alongside the given app."""
        habits = self.get_habit_insights()
        return habits["cooccurrence"].get(app.lower().strip(), [])

    def get_current_time_bucket(self) -> str:
        """Return current time bucket: morning/afternoon/evening/night."""
        from utilities.day_boundary import DayBoundaryManager
        h = DayBoundaryManager.get_now_aware().hour
        if 6 <= h < 12:    return "morning"
        elif 12 <= h < 18: return "afternoon"
        elif 18 <= h < 22: return "evening"
        else:               return "night"

    def get_expected_workflow(self) -> Optional[str]:
        """Return the workflow typically done at this time of day."""
        habits = self.get_habit_insights()
        bucket = self.get_current_time_bucket()
        return habits["time_patterns"].get(bucket)

    def suggest_companion_apps(self, app: str) -> List[str]:
        """
        Suggest apps to open alongside the given app based on co-occurrence habits.
        Returns list of app names (max 3).
        """
        companions = self.get_coworkers_for_app(app)
        return companions[:3]

    def get_memory_summary(self) -> str:
        """Human-readable summary of persistent memory state."""
        last = self._store.get_last_snapshot()
        habits = self.get_habit_insights()
        parts = []
        if last and last.is_recent(48):
            parts.append(f"Last session: {last.workflow} ({last.age_hours():.0f}h ago)")
        top_apps = habits["frequent_apps"]
        if top_apps:
            apps_str = ", ".join(a for a, _ in top_apps[:3])
            parts.append(f"Top apps: {apps_str}")
        expected = self.get_expected_workflow()
        if expected:
            bucket = self.get_current_time_bucket()
            parts.append(f"Typical {bucket} activity: {expected}")
        proj = self.projects.get_most_recent()
        if proj:
            parts.append(f"Recent project: {proj['name']}")
        return " | ".join(parts) if parts else "No persistent memory yet."


# ── Module-level singleton ────────────────────────────────────────────────────
_engine = PersistentMemoryEngine()

def on_startup(jarvis_say_fn, memory=None) -> None:
    """Call on JARVIS startup to check for resume suggestions."""
    _engine.on_startup(jarvis_say_fn, memory)

def on_shutdown(memory=None) -> None:
    """Call on JARVIS shutdown to save session snapshot."""
    _engine.on_shutdown(memory)

def get_last_session() -> Optional[WorkflowSnapshot]:
    return _engine.get_last_session()

def get_resume_plan() -> Dict[str, Any]:
    return _engine.get_resume_plan()

def get_habit_insights(force_refresh: bool = False) -> Dict[str, Any]:
    return _engine.get_habit_insights(force_refresh)

def suggest_companion_apps(app: str) -> List[str]:
    return _engine.suggest_companion_apps(app)

def get_expected_workflow() -> Optional[str]:
    return _engine.get_expected_workflow()

def get_memory_summary() -> str:
    return _engine.get_memory_summary()

def save_project(name: str, apps: list, workflow: str, notes: str = "") -> None:
    _engine.projects.save_project(name, apps, workflow, notes)

def get_project(name: str) -> Optional[dict]:
    return _engine.projects.get_project(name)

