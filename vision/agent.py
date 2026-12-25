"""
VISION Agent — main orchestrator.

Key behaviours:
  • Screen is captured every second in the background (ScreenMonitor)
  • Context is PERSISTENT across commands — agent remembers what's on screen
  • Uses the shared JarvisHUD (arc reactor widget) for status display
  • Uses JARVIS speak() and VoiceManager for all voice I/O
"""

import ctypes
import re
import threading
import time
from typing import Optional
from urllib.parse import quote_plus

from vision.actions import ActionExecutor
from vision.ai_brain import AIBrain
from vision.config import Config
from vision.monitor import ScreenMonitor

# Keywords that trigger screen analysis instead of task execution
ANALYSIS_TRIGGERS = [
    "what's on screen", "what is on screen",
    "translate this", "translate the screen",
    "read this", "read the screen",
    "what do you see", "describe the screen",
    "summarize this", "summarize the screen",
]

# Spoken phrases that stop live vision mode
_LIVE_STOP_PHRASES = ("stop vision", "vision stop", "vision off", "stop")

# Map state names → JarvisHUD status colours
_STATE_COLORS = {
    "idle":      "#00d4ff",
    "busy":      "#ffaa00",
    "done":      "#00ff99",
    "error":     "#ff4444",
    "listening": "#00aaff",
}

# ── Deterministic site-search / play routing ──────────────────────────────
_SITE_SEARCH_URLS = {
    "youtube": "https://www.youtube.com/results?search_query={}",
    "google": "https://www.google.com/search?q={}",
    "spotify": "https://open.spotify.com/search/{}",
    "github": "https://github.com/search?q={}",
    "reddit": "https://www.reddit.com/search/?q={}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={}",
    "amazon": "https://www.amazon.com/s?k={}",
    "netflix": "https://www.netflix.com/search?q={}",
}
_SITE_HOME_URLS = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "spotify": "https://open.spotify.com",
    "github": "https://github.com",
    "reddit": "https://www.reddit.com",
    "wikipedia": "https://en.wikipedia.org",
    "amazon": "https://www.amazon.com",
    "netflix": "https://www.netflix.com",
}
_SEARCH_RE = re.compile(
    r"^(?:search|look\s+up|find)\s+(?:on\s+|in\s+)?"
    r"(youtube|google|spotify|github|reddit|wikipedia|amazon|netflix)"
    r"(?:\s+for\s+(.+))?$",
    re.IGNORECASE,
)
_SEARCH_SITE = r"(youtube|google|spotify|github|reddit|wikipedia|amazon|netflix)"
_SEARCH_FOR_ON_RE = re.compile(
    rf"^search\s+for\s+(.+?)\s+(?:on|in)\s+{_SEARCH_SITE}\s*$", re.IGNORECASE
)
_LOOKUP_ON_RE = re.compile(
    rf"^(?:look\s+up|find)\s+(.+?)\s+(?:on|in)\s+{_SEARCH_SITE}\s*$", re.IGNORECASE
)
_BROWSER_QUALIFIER_RE = re.compile(
    r"\s+(?:in|on|with|using)\s+(?:the\s+)?(brave|chrome|edge|firefox|opera)"
    r"(?:\s+browser)?\s*$",
    re.IGNORECASE,
)
_SWITCH_RE = re.compile(
    r"^(?:switch(?:\s+back)?\s+to|focus(?:\s+on)?|activate|go\s+to|bring\s+up)\s+"
    r"(?:the\s+)?(.+?)(?:\s+window)?$",
    re.IGNORECASE,
)
_BRING_TO_FRONT_RE = re.compile(
    r"^bring\s+(?:the\s+)?(.+?)\s+to\s+(?:the\s+)?front$", re.IGNORECASE
)
_PLAY_RE = re.compile(r"^play\s+(.+)$", re.IGNORECASE)
_PLAY_QUALIFIER_RE = re.compile(
    r"\s+(?:on|in|via|using|from)\s+"
    r"(?:youtube|spotify|brave|chrome|edge|firefox|the\s+browser).*$",
    re.IGNORECASE,
)
_CLAUSE_SPLIT_RE = re.compile(
    r"\s+(?:and\s+then|and\s+also|and|then|also|plus|after\s+that)\s+",
    re.IGNORECASE,
)
# A connector only starts a new clause when what follows begins with an
# action verb — so titles/queries like "rock and roll" or "cats and dogs"
# stay intact instead of being split mid-phrase.
_CLAUSE_STARTER_RE = re.compile(
    r"^(?:play|search|look\s+up|find|switch|focus|go\s+to|open|launch|"
    r"activate|bring|minimi[sz]e|maximi[sz]e)\b",
    re.IGNORECASE,
)
_ANAPHORIC_PLAY_TARGETS = ("it", "that", "this", "music", "song")
# Only these known apps/browsers are handled deterministically by focus/switch
# clauses; anything else ("focus on my email") falls through to the planner.
_FOCUS_APP_ALIASES = frozenset({
    "brave", "brave browser", "chrome", "google chrome", "edge",
    "microsoft edge", "firefox", "mozilla firefox", "opera",
    "notepad", "spotify", "vscode", "vs code", "visual studio code",
    "cmd", "command prompt", "terminal", "powershell", "explorer",
    "file explorer", "calculator", "settings",
})


def _split_command_clauses(text: str) -> list[str]:
    """Split connector-compound commands without breaking mid-phrase titles."""
    clauses: list[str] = []
    pos = 0
    for match in _CLAUSE_SPLIT_RE.finditer(text):
        rest = text[match.end():].lstrip()
        if not _CLAUSE_STARTER_RE.match(rest):
            continue
        clause = text[pos:match.start()].strip()
        if clause:
            clauses.append(clause)
        pos = match.end()
    tail = text[pos:].strip()
    if tail:
        clauses.append(tail)
    return clauses or [text]


def _clean_play_query(song: str) -> str:
    """Strip trailing platform/browser qualifiers from a play query."""
    cleaned = _PLAY_QUALIFIER_RE.sub("", song).strip(" .,!?")
    return cleaned or song.strip()


def _jarvis_speak(text: str, blocking: bool = True):
    """Delegate TTS to JARVIS's speech engine (without importing jarvis.py)."""
    try:
        from core.speech_engine import speak as _speak
        if blocking:
            _speak(text)
        else:
            threading.Thread(target=_speak, args=(text,), daemon=True).start()
    except Exception:
        print(f"[VISION] {text}")


def _jarvis_listen() -> Optional[str]:
    """Delegate STT to VoiceManager.capture_voice_input() (without importing jarvis.py)."""
    try:
        from interfaces.voice_manager import VoiceManager
        return VoiceManager.capture_voice_input()
    except Exception:
        return None


class VisionAgent:
    """
    Core VISION agent — integrated into JARVIS.

    - Continuous 1-second screen monitor always running
    - Persistent screen context across commands
    - Status updates routed to the shared JarvisHUD (arc reactor)
    - Ctrl+L for voice input in terminal
    """

    def __init__(
        self,
        verbose: bool = True,
        voice_enabled: bool = True,
        hud=None,
        monitor=None,
        brain=None,
        executor=None,
        listen_fn=None,
        speak_fn=None,
        approver=None,
    ):
        self.verbose = verbose
        self.voice_enabled = voice_enabled

        # Screen monitor — always running (injectable for tests)
        self.monitor = monitor if monitor is not None else ScreenMonitor(interval=Config.MONITOR_INTERVAL)

        self.brain = brain if brain is not None else AIBrain()
        self.executor = executor if executor is not None else ActionExecutor(approver=approver)

        # Injected I/O (tests override these; defaults use JARVIS subsystems)
        self._listen = listen_fn if listen_fn is not None else _jarvis_listen
        self._speak = speak_fn if speak_fn is not None else _jarvis_speak

        # Persistent action history across ALL commands in a session
        self._session_history: list[str] = []

        # Shared JarvisHUD reference — injected by the composition root
        self._hud = hud

        # Live-mode state: stop signal, mid-task override, running flag
        self._stop_event = threading.Event()
        self._task_override: Optional[str] = None
        self._task_running = False
        self._live_active = False
        self._live_thread: Optional[threading.Thread] = None

        self.log("Voice: using core.speech_engine + VoiceManager")
        self.log(f"Voice input: {'enabled' if voice_enabled else 'disabled'}")

    def _get_hud(self):
        """Return the injected JarvisHUD instance, or None if unavailable."""
        return self._hud

    # ------------------------------------------------------------------ #
    #  Startup                                                             #
    # ------------------------------------------------------------------ #

    def start(self):
        """Start the screen monitor. Call before running any tasks."""
        self._stop_event.clear()
        self.monitor.start()
        self.log("Screen monitor started (1 capture/sec)")
        self.monitor.wait_for_first_capture(timeout=3)

    def stop(self):
        """Stop the screen monitor and end any live session."""
        self._stop_event.set()
        self._live_active = False
        try:
            self.monitor.clear_latest()
        except Exception:
            pass
        self.monitor.stop()
        self.log("Screen monitor stopped")

    # ------------------------------------------------------------------ #
    #  Logging                                                             #
    # ------------------------------------------------------------------ #

    def log(self, message: str):
        if self.verbose:
            print(f"[VISION] {message}")

    def _vision_ready(self) -> bool:
        """
        Return True if a vision model can actually serve requests right now.
        Delegates to the shared router's cached health probe (one tiny real
        vision call, cached ~2 min) so a provider-side outage is detected
        honestly instead of the agent looping on a blind model.
        """
        try:
            from core.ai_providers import vision_available
            return vision_available(probe=True)
        except Exception as exc:
            self.log(f"vision health check errored: {exc}")
            # On a check failure, don't hard-block — let the real call decide.
            return True

    def _hud_status(self, text: str, state: str = "idle"):
        """Update the shared JarvisHUD status from any thread."""
        hud = self._get_hud()
        if hud is None:
            return
        color = _STATE_COLORS.get(state, "#00d4ff")
        try:
            hud.update_status(text[:30], color)   # JarvisHUD status badge
        except Exception:
            pass

    def _hud_activate(self, task: str):
        """Expand JarvisHUD to active state showing the Vision task."""
        hud = self._get_hud()
        if hud is None:
            return
        try:
            hud.activate(query=f"VISION: {task}", platforms=[])
        except Exception:
            pass

    def _hud_done(self, message: str):
        """Show completion in JarvisHUD."""
        hud = self._get_hud()
        if hud is None:
            return
        try:
            hud.update_answer(message)
            hud.update_status("DONE", "#00ff99")
            hud.set_progress(100)
        except Exception:
            pass

    def _hud_hide(self):
        """Hide JarvisHUD before taking a screenshot."""
        hud = self._get_hud()
        if hud:
            try:
                hud.hide_for_screenshot()
            except Exception:
                pass

    def _hud_restore(self):
        """Restore JarvisHUD after screenshot."""
        hud = self._get_hud()
        if hud:
            try:
                hud.restore_after_screenshot()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    #  Core task runner                                                    #
    # ------------------------------------------------------------------ #

    def _open_url_intent(
        self, task: str, url: str, browser: str, msg: str
    ) -> tuple[bool, Optional[str]]:
        """Execute a deterministic URL navigation and report the outcome."""
        self.log(f"Deterministic URL route: {task!r} → open_url({url}, browser={browser})")
        self._hud_activate(task)
        result = self.executor.execute("open_url", {"url": url, "browser": browser})
        if result.startswith("FAILED:"):
            self._hud_status("Failed", "error")
            return True, result
        self._speak(msg)
        self._hud_done(msg)
        self._session_history.append(f"[TASK: {task}] → {msg}")
        return True, f"Done: {msg}"

    def _route_single_intent(self, task: str) -> tuple[bool, Optional[str]]:
        """Handle one search/play/focus intent. Returns (matched, result)."""
        text = task.strip()
        browser = "brave"
        bm = _BROWSER_QUALIFIER_RE.search(text)
        core = text
        if bm:
            browser = bm.group(1).lower()
            core = _BROWSER_QUALIFIER_RE.sub("", text).strip()

        sm = (
            _SEARCH_RE.match(core)
            or _SEARCH_FOR_ON_RE.match(core)
            or _LOOKUP_ON_RE.match(core)
        )
        if sm:
            if sm.re is _SEARCH_RE:
                site = sm.group(1).lower()
                query = (sm.group(2) or "").strip()
            else:
                site = sm.group(2).lower()
                query = sm.group(1).strip()
            url = (
                _SITE_SEARCH_URLS[site].format(quote_plus(query))
                if query else _SITE_HOME_URLS[site]
            )
            msg = f"Opened {site} search for '{query}'" if query else f"Opened {site}"
            return self._open_url_intent(task, url, browser, msg)

        fm = _BRING_TO_FRONT_RE.match(core) or _SWITCH_RE.match(core)
        if fm:
            target = re.sub(
                r"\s+(?:browser|window|app|application)$", "", fm.group(1).strip(),
                flags=re.IGNORECASE,
            ).strip()
            if not target:
                return False, None
            norm_target = re.sub(r"\s+", " ", target.lower()).strip()
            if re.match(r"^go\s+to\s+", core, re.IGNORECASE) and norm_target in _SITE_HOME_URLS:
                site = norm_target
                return self._open_url_intent(
                    task, _SITE_HOME_URLS[site], browser, f"Opened {site}"
                )
            if norm_target not in _FOCUS_APP_ALIASES:
                # Not a known app/browser — leave it to the LLM planner so
                # phrases like "focus on my email" are not hijacked.
                return False, None
            self.log(f"Deterministic focus route: {core!r} → focus_app({target!r})")
            self._hud_activate(task)
            result = self.executor.execute("focus_app", {"name": target})
            if result.startswith("FAILED:"):
                self._hud_status("Failed", "error")
                return True, result
            msg = f"Focused {target}"
            self._speak(msg)
            self._hud_done(msg)
            self._session_history.append(f"[TASK: {task}] → {msg}")
            return True, f"Done: {msg}"

        pm = _PLAY_RE.match(core)
        if pm:
            song = _clean_play_query(pm.group(1))
            if song.lower() in _ANAPHORIC_PLAY_TARGETS:
                return False, None  # anaphoric — let the LLM inspect the screen
            url = _SITE_SEARCH_URLS["youtube"].format(quote_plus(song))
            self.log(f"Deterministic play route: {core!r} → open_url({url}, browser={browser})")
            result = self.executor.execute("open_url", {"url": url, "browser": browser})
            if result.startswith("FAILED:"):
                return True, result
            return True, None  # matched; URL opened; run_task continues with refined task

        return False, None

    @staticmethod
    def _refine_play_task(task: str) -> str:
        """Turn 'play <song>' into a concrete click task after opening results."""
        pm = _PLAY_RE.match(task.strip())
        if not pm:
            return task
        song = _clean_play_query(pm.group(1))
        # Deliberately avoids clause connectors ("and"/"then") so the refined
        # task is never re-split by _try_route_builtin_intent on compound runs.
        return (
            f"Click the video titled '{song}' in the YouTube search results "
            f"to start playing it. Do NOT minimize any window."
        )

    def _try_route_builtin_intent(self, task: str) -> Optional[str]:
        """
        Deterministic pre-router for simple site-search and play intents.

        Handles single intents and connector-compound commands such as
        "switch to brave and search youtube" without invoking the LLM planner,
        so the agent never tries to click an on-page search bar or mistakes a
        play request for a minimise request.

        Returns a result string when fully handled, or None to fall through to
        the normal LLM planning loop.
        """
        text = task.strip()
        if not text:
            return None

        clauses = _split_command_clauses(text)
        if len(clauses) > 1:
            outputs = []
            for clause in clauses:
                c_matched, c_result = self._route_single_intent(clause)
                if c_matched and c_result is not None:
                    outputs.append(c_result)
                elif c_matched:
                    outputs.append(self.run_task(self._refine_play_task(clause)))
                else:
                    outputs.append(self.run_task(clause))
            return " | ".join(outputs)

        matched, result = self._route_single_intent(text)
        if matched:
            return result

        return None

    def run_task(self, task: str) -> str:
        """
        Execute a task using the live screen monitor.
        Context is PERSISTENT — previous session actions are included.
        """
        self.log(f"Task: {task}")

        # ── Vision health gate ──────────────────────────────────────────
        # Fail honestly if no vision model can actually see the screen, rather
        # than looping on a model that hallucinates coordinates from a blind
        # call. The probe is cached (~2 min) so this is cheap.
        if not self._vision_ready():
            msg = ("My vision is unavailable right now — no vision model responded. "
                   "Check that FREAI_VISION_MODEL, NVIDIA_VISION_MODEL or "
                   "GROQ_VISION_MODEL points at a working vision model in your .env.")
            self.log(msg)
            self._speak(msg)
            self._hud_status("Vision unavailable", "error")
            self._session_history.append(f"[TASK: {task}] → VISION_UNAVAILABLE")
            return f"Vision unavailable: {msg}"

        # Deterministic pre-routing for search/play intents (avoids the LLM
        # trying to click on-page search bars or minimising the wrong window).
        builtin_result = self._try_route_builtin_intent(task)
        if builtin_result is not None:
            return builtin_result

        # A play intent opened the YouTube search URL; point the planner at
        # the matching video in the results instead of re-planning "play X".
        play_match = _PLAY_RE.match(task.strip())
        if play_match:
            song = _clean_play_query(play_match.group(1))
            if song.lower() not in _ANAPHORIC_PLAY_TARGETS:
                task = self._refine_play_task(task)

        self._speak("On it.")
        self._hud_activate(task)
        self._hud_status(f"Running: {task[:30]}", "busy")

        # Minimise terminal so it doesn't appear in screenshots
        self._minimize_terminal()

        task_actions: list[str] = []
        step = 0
        consecutive_not_found = 0
        _NOT_FOUND_MARKERS = ("Element not found", "not found in browser tab bar")

        while step < Config.MAX_TASK_STEPS:
            # ── Interruption / stop checks (live mode) ─────────────────
            if self._stop_event.is_set():
                self.log("Task stopped by user (stop event).")
                self._hud_status("Stopped", "idle")
                self._session_history.append(f"[TASK: {task}] → STOPPED")
                return "Stopped: Task stopped by user."

            if self._task_override:
                new_task = self._task_override
                self._task_override = None
                self.log(f"Task updated mid-flight → {new_task}")
                self._hud_activate(new_task)
                task = new_task
                task_actions = []
                step = 0

            step += 1
            self.log(f"--- Step {step}/{Config.MAX_TASK_STEPS} ---")

            # Hide HUD before capturing so it doesn't appear in screenshots
            self._hud_hide()
            time.sleep(0.15)

            # Fresh live capture; fall back to the monitor's cached frame
            screenshot_b64 = self.monitor.capture_fresh() or self.monitor.get_latest()

            # Restore HUD after capture
            self._hud_restore()

            # Build combined history: session context + current task steps
            combined_history = self._session_history[-10:] + task_actions

            decision = self.brain.plan_next_action(
                task=task,
                screenshot_b64=screenshot_b64,
                step_number=step,
                previous_actions=combined_history,
            )

            observation = decision.get("observation", "")
            reasoning   = decision.get("reasoning", "")
            action      = decision.get("action", "screenshot")
            params      = decision.get("params", {})

            self.log(f"Observation: {observation}")
            self.log(f"Reasoning:   {reasoning}")
            self.log(f"Action:      {action}({params})")

            # ── Execute action ────────────────────────────────────────
            if action == "click_element":
                result = self._two_pass_click(params)
            elif action == "close_tab":
                result = self.executor.execute(action, params)
                if result.startswith("FIND_AND_CLOSE_TAB:"):
                    tab_name = result[len("FIND_AND_CLOSE_TAB:"):]
                    result = self._find_and_close_tab(tab_name)
            else:
                result = self.executor.execute(action, params)
                # click_element routed through the executor returns a
                # FIND_AND_CLICK: marker — the real locate+click happens here.
                if result.startswith("FIND_AND_CLICK:"):
                    description = result[len("FIND_AND_CLICK:"):]
                    result = self._two_pass_click({"description": description})

            self.log(f"Result:      {result}")
            task_actions.append(f"{action}({params}) → {result}")

            # ── Locate failure recovery ───────────────────────────────
            # A blind retry of the same description never succeeds. After
            # repeated misses, feed an explicit strategy-change instruction
            # back to the planner so it tries a different route.
            if any(marker in result for marker in _NOT_FOUND_MARKERS):
                consecutive_not_found += 1
                if consecutive_not_found >= 2:
                    hint = (
                        "[SYSTEM] The last 2 locate attempts failed — the element "
                        "was not where it was described. Change strategy: describe "
                        "the element by its visible appearance and exact position "
                        "instead of by name, or use click(x, y) with explicit "
                        "physical pixel coordinates read from the grid labels."
                    )
                    task_actions.append(hint)
                    self.log(hint)
            else:
                consecutive_not_found = 0

            # ── Force verification after type() ───────────────────────
            if action == "type" and not result.startswith("FAILED"):
                self.log("Verifying type() result...")
                time.sleep(0.6)
                self._hud_hide()
                verify_screenshot = self.monitor.capture_fresh() or self.monitor.get_latest()
                self._hud_restore()
                verify_decision = self.brain.plan_next_action(
                    task=f"VERIFY: confirm that the text '{params.get('text', '')}' "
                         f"is now visible on screen. If yes, continue the original task: {task}. "
                         f"If not visible, the click missed — use click_element to focus the correct field first.",
                    screenshot_b64=verify_screenshot,
                    step_number=step,
                    previous_actions=task_actions,
                )
                v_action = verify_decision.get("action", "screenshot")
                v_params = verify_decision.get("params", {})
                self.log(f"Verify action: {v_action}({v_params})")
                if v_action not in ("screenshot", "done"):
                    if v_action == "click_element":
                        v_result = self._two_pass_click(v_params)
                    else:
                        v_result = self.executor.execute(v_action, v_params)
                        if v_result.startswith("FIND_AND_CLICK:"):
                            v_description = v_result[len("FIND_AND_CLICK:"):]
                            v_result = self._two_pass_click({"description": v_description})
                    task_actions.append(f"[verify] {v_action}({v_params}) → {v_result}")

            if result.startswith("DONE:"):
                message = result[5:]
                self.log(f"✓ Done: {message}")
                self._speak(message)
                self._hud_done(message)
                self._session_history.append(f"[TASK: {task}] → {message}")
                return f"Done: {message}"

            if result.startswith("FAILED:"):
                reason = result[7:]
                self.log(f"✗ Failed: {reason}")
                self._speak(f"Sorry, couldn't do that. {reason}")
                self._hud_status(f"Failed: {reason[:30]}", "error")
                self._session_history.append(f"[TASK: {task}] → FAILED: {reason}")
                return f"Failed: {reason}"

            # Update progress in HUD
            progress = int((step / Config.MAX_TASK_STEPS) * 90)
            hud = self._get_hud()
            if hud:
                try:
                    hud.set_progress(progress)
                except Exception:
                    pass

            time.sleep(Config.SCREEN_CAPTURE_INTERVAL)

        msg = "Reached max steps without completing the task."
        self._speak(msg)
        self._hud_status(msg, "error")
        return f"Timeout: {msg}"

    def _two_pass_click(self, params: dict) -> str:
        """
        Precise two-pass element click using coordinate grid.

        Pass 1: capture a FRESH live screenshot with dense grid overlay.
        Pass 2: AI reads grid labels to get exact pixel coords.
        Then:  smooth mouse move to target → click → verify cursor landed.

        Coordinate space: the screenshot is captured in PHYSICAL screen pixels
        (mss), and pyautogui in this process is also physical (pyautogui calls
        SetProcessDPIAware() at import time), so the AI's coordinates are used
        directly — no DPI division.
        """
        import pyautogui

        from vision.actions import ActionExecutor

        description = params.get("description", "the target element")
        self.log(f"Two-pass locate: '{description}'")

        # ── Pass 1: fresh grid screenshot ─────────────────────────────
        grid_b64, actual_w, actual_h = self.monitor.get_latest_with_grid()

        # ── Pass 2: AI locates element ────────────────────────────────
        result = self.brain.find_element(grid_b64, description)
        self.log(f"Locate result: {result}")

        if not result.get("found"):
            return f"Element not found: {result.get('description', 'unknown')}"

        # Coords from AI are in physical screen pixels (what mss captures)
        phys_x = int(result["x"])
        phys_y = int(result["y"])

        # pyautogui is DPI-aware in this process → physical coords are used as-is.
        dpi_scale = ActionExecutor._detect_dpi_scale()
        self.log(f"DPI scale: {dpi_scale:.2f}x (1.0 = physical pixels used directly)")

        target_x = int(phys_x / dpi_scale)
        target_y = int(phys_y / dpi_scale)

        # Clamp to screen bounds
        screen_w, screen_h = pyautogui.size()
        target_x = max(1, min(target_x, screen_w - 1))
        target_y = max(1, min(target_y, screen_h - 1))

        self.log(f"Physical ({phys_x},{phys_y}) → Target ({target_x},{target_y})")

        # ── Smooth move then click ────────────────────────────────────
        # Move first so the cursor is visibly at the target before clicking.
        # duration=0.4 gives a smooth arc that Windows can track correctly.
        pyautogui.moveTo(target_x, target_y, duration=0.4)
        time.sleep(0.15)   # brief settle after move

        # Confirm cursor actually landed where expected
        actual_cx, actual_cy = pyautogui.position()
        self.log(f"Cursor landed at ({actual_cx},{actual_cy}), target ({target_x},{target_y})")

        pyautogui.click(target_x, target_y)
        time.sleep(0.2)

        return f"Clicked '{description}' at ({target_x}, {target_y})"

    def _find_and_close_tab(self, tab_name: str) -> str:
        """
        Find a browser tab by name using two-pass locate, click it to make
        it active, then close it with Ctrl+W. Uses physical pixels directly.
        """
        import pyautogui

        from vision.actions import ActionExecutor

        self.log(f"Finding tab: '{tab_name}'")
        grid_b64, actual_w, actual_h = self.monitor.get_latest_with_grid()

        result = self.brain.find_element(
            grid_b64,
            f"browser tab labeled '{tab_name}' in the tab bar at the top of the browser"
        )
        self.log(f"Tab locate result: {result}")

        if not result.get("found"):
            return f"Tab '{tab_name}' not found in browser tab bar"

        phys_x = int(result["x"])
        phys_y = int(result["y"])
        dpi_scale = ActionExecutor._detect_dpi_scale()
        screen_w, screen_h = pyautogui.size()
        target_x = max(1, min(int(phys_x / dpi_scale), screen_w - 1))
        target_y = max(1, min(int(phys_y / dpi_scale), screen_h - 1))

        pyautogui.moveTo(target_x, target_y, duration=0.3)
        time.sleep(0.15)
        pyautogui.click(target_x, target_y)
        time.sleep(0.4)

        pyautogui.hotkey("ctrl", "w")
        time.sleep(0.4)
        return f"Closed tab '{tab_name}' at ({target_x}, {target_y})"

    def _minimize_terminal(self):
        """Minimise the console window so it doesn't appear in screenshots."""
        try:
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
                time.sleep(0.3)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    #  Screen analysis                                                     #
    # ------------------------------------------------------------------ #

    def analyze_screen(self, question: str = "What do you see on screen?") -> str:
        """Analyse the current screen and speak/print the result."""
        self.log(f"Analyzing: {question}")

        if not self._vision_ready():
            msg = ("My vision is unavailable right now — no vision model responded. "
                   "Set FREAI_VISION_MODEL, NVIDIA_VISION_MODEL or GROQ_VISION_MODEL "
                   "to a working model.")
            self.log(msg)
            self._speak(msg)
            self._hud_status("Vision unavailable", "error")
            return f"Vision unavailable: {msg}"

        self._hud_activate(question)
        self._hud_status("Analyzing...", "busy")
        self._hud_hide()
        time.sleep(0.15)
        screenshot_b64 = self.monitor.capture_fresh() or self.monitor.get_latest()
        self._hud_restore()
        response = self.brain.analyze_screen(screenshot_b64, question)
        self._speak(response)
        self._hud_done(response[:200])
        return response

    # ------------------------------------------------------------------ #
    #  Command routing                                                     #
    # ------------------------------------------------------------------ #

    def handle_command(self, command: str) -> str:
        """
        Route a command to the right entry point and RETURN its result string.

        Handles: stop phrases, live-mode commands, analysis triggers, tasks.
        """
        command_lower = command.lower().strip()

        if command_lower in _LIVE_STOP_PHRASES:
            self.stop()
            return "Vision stopped."

        if command_lower == "live":
            return self.start_live()

        if command_lower.startswith("live "):
            return self.start_live(initial_task=command[5:].strip())

        for trigger in ANALYSIS_TRIGGERS:
            if trigger in command_lower:
                return self.analyze_screen(command)

        return self.run_task(command)

    # ------------------------------------------------------------------ #
    #  Live mode — real-time voice control                                 #
    # ------------------------------------------------------------------ #

    @staticmethod
    def parse_instruction_update(text: str) -> tuple[str, Optional[str]]:
        """
        Detect mid-task corrections in spoken text.

        Returns one of:
          ("stop", reason)     — user wants vision stopped
          ("replace", new_task) — user corrected the task mid-flight
          ("none", None)       — ordinary utterance, no change
        """
        t = text.lower().strip()

        if t in _LIVE_STOP_PHRASES:
            return ("stop", t)

        cue = re.search(r"\b(?:okay wait|ok wait|hold on|wait|actually|no)\b", t)
        if not cue:
            return ("none", None)

        tail = t[cue.end():].strip(" ,.")
        # Strip a leading cancellation clause: "do not click it", "don't click that"
        tail = re.sub(
            r"^(?:do not|don't|dont|never)\b.*?(?=\b(?:just|instead|rather)\b|,|$)",
            "",
            tail,
        )
        # Strip leading filler: "just", "instead", "rather", "now"
        tail = re.sub(r"^(?:just|instead|rather|now)\s+", "", tail)
        tail = tail.strip(" ,.")
        if not tail:
            return ("none", None)
        return ("replace", tail)

    def start_live(self, initial_task: Optional[str] = None) -> str:
        """
        Start live real-time vision mode.

        The user speaks; each utterance becomes a command (analysis or task).
        Mid-task corrections are detected and re-planned without restarting.
        Say "stop vision" (or any stop phrase) to end.
        """
        self._stop_event.clear()
        self._live_active = True
        self.monitor.start()  # idempotent
        if initial_task:
            threading.Thread(
                target=self._live_task_worker, args=(initial_task,), daemon=True
            ).start()
        if self._live_thread is None or not self._live_thread.is_alive():
            self._live_thread = threading.Thread(target=self._live_loop, daemon=True)
            self._live_thread.start()
        self.log("Live vision mode active.")
        return (
            "Live vision mode active — speak commands; say 'stop vision' to end."
        )

    def _live_task_worker(self, task: str):
        """Run a task in the background while the live listen loop keeps hearing."""
        self._task_running = True
        try:
            self.handle_command(task)
        except Exception as exc:
            self.log(f"Live task errored: {exc}")
        finally:
            self._task_running = False

    def _live_loop(self):
        """Background listen loop for live mode."""
        while not self._stop_event.is_set():
            # Do not listen over JARVIS speech — it would transcribe its own voice
            if self._tts_busy():
                time.sleep(0.2)
                continue
            try:
                transcript = self._listen()
            except Exception:
                transcript = None
            if not transcript or not transcript.strip():
                continue
            transcript = transcript.strip()
            self.log(f"Heard: {transcript}")
            lower = transcript.lower().strip(" .!?")
            if lower in _LIVE_STOP_PHRASES:
                self.stop()
                break
            if self._task_running or self._task_override:
                kind, payload = self.parse_instruction_update(transcript)
                if kind == "stop":
                    self.stop()
                    break
                if kind == "replace":
                    self._task_override = payload
                    self._speak("Updating course.")
                # kind == "none" → keep the current task running
                continue
            # No task in flight — treat the utterance as a new command
            threading.Thread(target=self._live_task_worker, args=(transcript,), daemon=True).start()

    @staticmethod
    def _tts_busy() -> bool:
        """True while JARVIS is speaking or TTS is queued (mirrors modules/voice_input.py)."""
        try:
            import core.speech_engine as se
            return se._active_speech_process is not None or not se._speech_queue.empty()
        except Exception:
            return False

    # ------------------------------------------------------------------ #
    #  Cleanup                                                             #
    # ------------------------------------------------------------------ #

    def close(self):
        self.monitor.close()
