"""
Cognitive State Tracker and Goal Inference Engine for VERONICA.
Calculates probabilistic focus, stress, frustration loops, and goal confidence.
"""

from __future__ import annotations
import time
from typing import Any, Dict, List, Tuple
from veronica.cognition.interfaces import ICognitiveStateTracker, IGoalInferenceEngine
from veronica.cognition.models import UserStateModel


class VeronicaCognitiveStateTracker(ICognitiveStateTracker, IGoalInferenceEngine):
    """Monitors incoming observation patterns to build a probabilistic estimation of user cognitive states."""

    def __init__(self) -> None:
        self._cached_state = UserStateModel()
        self._recent_failures: List[float] = []  # Timestamps of consecutive execution failures

    async def get_current_state(self) -> UserStateModel:
        """Fetch the active user model estimation."""
        return self._cached_state

    async def update_user_state(self, observations: List[Dict[str, Any]]) -> UserStateModel:
        """
        Evaluate recent observations to compute stress, fatigue, focus, and frustration loops.
        This represents behavioral estimation rather than raw emotional sensors.
        """
        if not observations:
            return self._cached_state

        now = time.time()
        
        # 1. Base values initialization
        focus = self._cached_state.focus_level
        stress = self._cached_state.stress_level
        fatigue = self._cached_state.fatigue_level
        frustration = self._cached_state.frustration_level
        workflow = self._cached_state.active_workflow

        # Parse metrics out of observations
        app_switches = 0
        decibels = 50.0
        consecutive_failures = 0
        active_streak_mins = 0
        idle_count = 0
        error_count = 0
        
        for obs in observations:
            cat = obs.get("category", "").lower().strip()
            payload = obs.get("payload", {})
            context = obs.get("context", {}) or payload

            if cat == "distraction_alert":
                app_switches = context.get("switches", 0)
                error_count += 1
            elif cat in ["env.raw.audio_activity", "microphone_activity"]:
                decibels = max(decibels, context.get("decibels", 45.0))
            elif cat == "coding_streak":
                active_streak_mins = max(active_streak_mins, context.get("minutes", 0))
            elif cat == "user_idle":
                idle_count += 1
            elif cat in ["error_occurred", "system_failure"]:
                error_count += 2
            elif cat == "command_executed":
                status = context.get("status", "success")
                if status == "failed":
                    consecutive_failures += 1

        # 2. Focus Ratio estimation
        if app_switches > 12:
            focus = max(0.15, focus - 0.20)  # Divided attention drops focus
        elif active_streak_mins > 0:
            focus = min(0.95, focus + 0.15)  # Steady programming spikes focus

        # 3. Stress estimation (rapid task switching + loud environment + error events)
        stress_increment = 0.0
        if app_switches > 15:
            stress_increment += 0.25
        if decibels > 75.0:
            stress_increment += 0.15
        if error_count > 0:
            stress_increment += 0.10 * error_count

        stress = min(1.0, max(0.10, stress + stress_increment - 0.05)) # Gradual baseline relief

        # 4. Fatigue estimation (linear growth with long coding streaks)
        if active_streak_mins > 0:
            # Over 2 hours (120 mins) increments fatigue
            fatigue = min(0.95, 0.10 + (active_streak_mins / 300.0))
        if idle_count > 3:
            fatigue = max(0.10, fatigue - 0.15) # Idle break refreshes user

        # 5. Frustration Loop Detection
        # A loop is detected if we hit multiple command/script execution failures in a short span
        if consecutive_failures > 0:
            frustration = min(1.0, frustration + (0.20 * consecutive_failures))
        elif error_count > 1:
            frustration = min(1.0, frustration + 0.15)
        else:
            frustration = max(0.0, frustration - 0.10) # Fades naturally

        frustration_loop = frustration >= 0.70

        # Determine workflow state
        if idle_count > 4:
            workflow = "idle"
        elif consecutive_failures > 1 or error_count > 1:
            workflow = "debugging"
        elif active_streak_mins > 0:
            workflow = "coding"
        else:
            workflow = "leisure"

        # 6. Goal Inference Engine call
        goal, confidence = self.infer_probable_goals(observations)

        # Update cache
        self._cached_state = UserStateModel(
            focus_level=round(focus, 2),
            stress_level=round(stress, 2),
            fatigue_level=round(fatigue, 2),
            frustration_level=round(frustration, 2),
            active_workflow=workflow,
            active_goal=goal,
            goal_confidence=round(confidence, 2),
            frustration_loop_detected=frustration_loop,
            last_updated=time.time()
        )

        return self._cached_state

    # --- IGoalInferenceEngine Implementation ---
    def infer_probable_goals(self, observations: List[Dict[str, Any]]) -> Tuple[str, float]:
        """Analyze recent command strings and editor topics to estimate active developer intent."""
        if not observations:
            return "unknown", 0.0

        inferred_goal = "General workflow task"
        confidence = 0.40

        # Extract context
        commands: List[str] = []
        apps: List[str] = []
        
        for obs in observations:
            cat = obs.get("category", "").lower().strip()
            context = obs.get("context", {}) or obs.get("payload", {})

            if cat == "command_executed":
                cmd = context.get("command", "")
                if cmd:
                    commands.append(cmd.lower())
            elif cat in ["app_changed", "app_opened"]:
                to_app = context.get("to", "")
                if to_app:
                    apps.append(to_app.lower())

        # Match command profiles to goals
        if commands:
            cmd_str = " ".join(commands)
            if "git" in cmd_str:
                inferred_goal = "Version control synchronization"
                confidence = 0.80
                if "push" in cmd_str:
                    inferred_goal = "Deploying codebase revisions"
            elif "pytest" in cmd_str or "test" in cmd_str:
                inferred_goal = "Refactoring and verifying unit tests"
                confidence = 0.85
            elif "pip install" in cmd_str or "npm install" in cmd_str:
                inferred_goal = "Configuring system dependency requirements"
                confidence = 0.90
            elif "postgres" in cmd_str or "psql" in cmd_str or "sqlite" in cmd_str:
                inferred_goal = "Database schema querying and setup"
                confidence = 0.85
            elif "python" in cmd_str or "node" in cmd_str:
                inferred_goal = "Running and debugging local application scripts"
                confidence = 0.70

        # Match editor contexts if commands are empty
        elif apps:
            app_str = " ".join(apps)
            if "code" in app_str or "studio" in app_str:
                inferred_goal = "Deep workspace software editing"
                confidence = 0.65
            elif "browser" in app_str or "chrome" in app_str:
                inferred_goal = "Web resource discovery and research"
                confidence = 0.50

        return inferred_goal, confidence
