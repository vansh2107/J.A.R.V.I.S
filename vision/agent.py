"""
VISION Agent — main orchestrator.

Key behaviours:
  • Screen is captured every second in the background (ScreenMonitor)
  • Context is PERSISTENT across commands — agent remembers what's on screen
  • Uses the shared JarvisHUD (arc reactor widget) for status display
  • Uses JARVIS speak() and VoiceManager for all voice I/O
"""

import ctypes
import threading
import time
from typing import Optional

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

# Map state names → JarvisHUD status colours
_STATE_COLORS = {
    "idle":      "#00d4ff",
    "busy":      "#ffaa00",
    "done":      "#00ff99",
    "error":     "#ff4444",
    "listening": "#00aaff",
}


def _jarvis_speak(text: str, blocking: bool = True):
    """Delegate TTS to JARVIS's speak() function."""
    try:
        import jarvis as _j
        if blocking:
            _j.speak(text)
        else:
            threading.Thread(target=_j.speak, args=(text,), daemon=True).start()
    except Exception:
        print(f"[VISION] {text}")


def _jarvis_listen() -> Optional[str]:
    """Delegate STT to JARVIS's VoiceManager.capture_voice_input()."""
    try:
        import jarvis as _j
        return _j.VoiceManager.capture_voice_input()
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

    def __init__(self, verbose: bool = True, voice_enabled: bool = True):
        self.verbose = verbose
        self.voice_enabled = voice_enabled

        # Screen monitor — always running
        self.monitor = ScreenMonitor(interval=Config.MONITOR_INTERVAL)

        self.brain = AIBrain()
        self.executor = ActionExecutor()

        # Persistent action history across ALL commands in a session
        self._session_history: list[str] = []

        # Shared JarvisHUD reference — resolved lazily from jarvis module
        self._hud = None

        self.log("Voice: using JARVIS speak() + VoiceManager")
        self.log(f"Voice input: {'enabled' if voice_enabled else 'disabled'}")

    def _get_hud(self):
        """Lazily resolve the shared JarvisHUD instance."""
        if self._hud is not None:
            return self._hud
        try:
            import jarvis as _jarvis_mod
            self._hud = getattr(_jarvis_mod, "shared_hud", None)
        except Exception:
            pass
        return self._hud

    # ------------------------------------------------------------------ #
    #  Startup                                                             #
    # ------------------------------------------------------------------ #

    def start(self):
        """Start the screen monitor. Call before running any tasks."""
        self.monitor.start()
        self.log("Screen monitor started (1 capture/sec)")
        self.monitor.wait_for_first_capture(timeout=3)

    def stop(self):
        """Stop the screen monitor so it stops capturing the screen."""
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
                   "Check that NVIDIA_VISION_MODEL or GROQ_VISION_MODEL points at a "
                   "working vision model in your .env.")
            self.log(msg)
            _jarvis_speak(msg)
            self._hud_status("Vision unavailable", "error")
            self._session_history.append(f"[TASK: {task}] → VISION_UNAVAILABLE")
            return f"Vision unavailable: {msg}"

        _jarvis_speak("On it.", blocking=False)
        self._hud_activate(task)
        self._hud_status(f"Running: {task[:30]}", "busy")

        # Minimise terminal so it doesn't appear in screenshots
        self._minimize_terminal()

        task_actions: list[str] = []
        step = 0

        while step < Config.MAX_TASK_STEPS:
            step += 1
            self.log(f"--- Step {step}/{Config.MAX_TASK_STEPS} ---")

            # Hide HUD before capturing so it doesn't appear in screenshots
            self._hud_hide()
            time.sleep(0.15)

            # Use the latest screenshot from the monitor (already 1s fresh)
            screenshot_b64 = self.monitor.get_latest()
            if screenshot_b64 is None:
                screenshot_b64 = self.monitor._screen.capture_to_base64()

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
                self._force_screenshot_next = True
            elif action == "close_tab":
                result = self.executor.execute(action, params)
                if result.startswith("FIND_AND_CLOSE_TAB:"):
                    tab_name = result[len("FIND_AND_CLOSE_TAB:"):]
                    result = self._find_and_close_tab(tab_name)
            else:
                result = self.executor.execute(action, params)

            self.log(f"Result:      {result}")
            task_actions.append(f"{action}({params}) → {result}")

            # ── Force verification after type() ───────────────────────
            if action == "type" and not result.startswith("FAILED"):
                self.log("Verifying type() result...")
                time.sleep(0.6)
                self._hud_hide()
                verify_screenshot = self.monitor.get_latest() or self.monitor._screen.capture_to_base64()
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
                    task_actions.append(f"[verify] {v_action}({v_params}) → {v_result}")

            if result.startswith("DONE:"):
                message = result[5:]
                self.log(f"✓ Done: {message}")
                _jarvis_speak(message)
                self._hud_done(message)
                self._session_history.append(f"[TASK: {task}] → {message}")
                return f"Done: {message}"

            if result.startswith("FAILED:"):
                reason = result[7:]
                self.log(f"✗ Failed: {reason}")
                _jarvis_speak(f"Sorry, couldn't do that. {reason}")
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
        _jarvis_speak(msg)
        self._hud_status(msg, "error")
        return f"Timeout: {msg}"

    def _two_pass_click(self, params: dict) -> str:
        """
        Precise two-pass element click using coordinate grid.

        Pass 1: capture a FRESH live screenshot with dense grid overlay.
        Pass 2: AI reads grid labels to get exact pixel coords.
        Then:  smooth mouse move to target → click → verify cursor landed.

        DPI-aware: compensates for Windows display scaling (125%, 150%, etc.)
        so pyautogui coords match what the AI reads from the screenshot.
        """
        import pyautogui
        import ctypes

        description = params.get("description", "the target element")
        self.log(f"Two-pass locate: '{description}'")

        # ── Detect Windows DPI scaling factor ────────────────────────
        # pyautogui uses logical pixels; mss captures physical pixels.
        # On a 1920×1080 screen at 125% DPI, mss gives 1920px but
        # pyautogui.size() gives 1536px — we must scale coords down.
        try:
            # GetDeviceCaps(LOGPIXELSX) returns DPI; 96 = 100% scaling
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
            ctypes.windll.user32.ReleaseDC(0, hdc)
            dpi_scale = dpi / 96.0
        except Exception:
            dpi_scale = 1.0

        self.log(f"DPI scale: {dpi_scale:.2f}x")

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

        # Convert physical pixels → logical pixels for pyautogui
        log_x = int(phys_x / dpi_scale)
        log_y = int(phys_y / dpi_scale)

        # Clamp to logical screen bounds
        screen_w, screen_h = pyautogui.size()
        log_x = max(1, min(log_x, screen_w - 1))
        log_y = max(1, min(log_y, screen_h - 1))

        self.log(f"Physical ({phys_x},{phys_y}) → Logical ({log_x},{log_y})")

        # ── Smooth move then click ────────────────────────────────────
        # Move first so the cursor is visibly at the target before clicking.
        # duration=0.4 gives a smooth arc that Windows can track correctly.
        pyautogui.moveTo(log_x, log_y, duration=0.4)
        time.sleep(0.15)   # brief settle after move

        # Confirm cursor actually landed where expected
        actual_cx, actual_cy = pyautogui.position()
        self.log(f"Cursor landed at ({actual_cx},{actual_cy}), target ({log_x},{log_y})")

        pyautogui.click(log_x, log_y)
        time.sleep(0.2)

        return (f"Clicked '{description}' — "
                f"physical({phys_x},{phys_y}) → logical({log_x},{log_y})")

    def _find_and_close_tab(self, tab_name: str) -> str:
        """
        Find a browser tab by name using two-pass locate, click it to make
        it active, then close it with Ctrl+W. DPI-aware.
        """
        import pyautogui
        import ctypes

        self.log(f"Finding tab: '{tab_name}'")
        grid_b64, actual_w, actual_h = self.monitor.get_latest_with_grid()

        result = self.brain.find_element(
            grid_b64,
            f"browser tab labeled '{tab_name}' in the tab bar at the top of the browser"
        )
        self.log(f"Tab locate result: {result}")

        if not result.get("found"):
            return f"Tab '{tab_name}' not found in browser tab bar"

        # DPI scaling
        try:
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
            ctypes.windll.user32.ReleaseDC(0, hdc)
            dpi_scale = dpi / 96.0
        except Exception:
            dpi_scale = 1.0

        phys_x = int(result["x"])
        phys_y = int(result["y"])
        log_x = max(1, int(phys_x / dpi_scale))
        log_y = max(1, int(phys_y / dpi_scale))

        pyautogui.moveTo(log_x, log_y, duration=0.3)
        time.sleep(0.15)
        pyautogui.click(log_x, log_y)
        time.sleep(0.4)

        pyautogui.hotkey("ctrl", "w")
        time.sleep(0.4)
        return f"Closed tab '{tab_name}' at logical({log_x},{log_y})"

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
                   "Set NVIDIA_VISION_MODEL or GROQ_VISION_MODEL to a working model.")
            self.log(msg)
            _jarvis_speak(msg)
            self._hud_status("Vision unavailable", "error")
            return f"Vision unavailable: {msg}"

        self._hud_activate(question)
        self._hud_status("Analyzing...", "busy")
        self._hud_hide()
        time.sleep(0.15)
        screenshot_b64 = self.monitor.get_latest()
        if screenshot_b64 is None:
            screenshot_b64 = self.monitor._screen.capture_to_base64()
        self._hud_restore()
        response = self.brain.analyze_screen(screenshot_b64, question)
        _jarvis_speak(response)
        self._hud_done(response[:200])
        return response

    # ------------------------------------------------------------------ #
    #  Command routing                                                     #
    # ------------------------------------------------------------------ #

    def handle_command(self, command: str):
        """Route to analyze_screen or run_task based on keywords."""
        command_lower = command.lower().strip()

        for trigger in ANALYSIS_TRIGGERS:
            if trigger in command_lower:
                self.analyze_screen(command)
                return

        self.run_task(command)

    # ------------------------------------------------------------------ #
    #  Cleanup                                                             #
    # ------------------------------------------------------------------ #

    def close(self):
        self.monitor.close()
