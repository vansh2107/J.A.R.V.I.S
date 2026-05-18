"""
High-Fidelity Behavioral Proactive Trigger Rules for VERONICA.
Defines contextually justified rules targeting real productivity, safety, and health limits.
"""

from __future__ import annotations
import datetime
import time
from typing import Any, Dict, Optional
from veronica.initiative.models import InitiativeCandidate, InterruptionPriority


class VeronicaBehavioralTriggerEngine:
    """Evaluates workspace and system parameters against specific behavioral rules."""

    @staticmethod
    def evaluate_rules(active_user_state: Dict[str, Any], raw_context: Dict[str, Any]) -> Optional[InitiativeCandidate]:
        """Evaluate behavioral rules and return a high-fidelity InitiativeCandidate if conditions match."""
        # Convert state parameter keys
        workflow = active_user_state.get("active_workflow", "idle")
        frustration = active_user_state.get("frustration_level", 0.0)
        fatigue = active_user_state.get("fatigue_level", 0.0)
        focus = active_user_state.get("focus_level", 0.5)
        frustration_loop = active_user_state.get("frustration_loop_detected", False)

        event_type = raw_context.get("event_type", "")
        payload = raw_context.get("payload", {})
        now_dt = datetime.datetime.now()

        # Rule 1: Sleep Degradation & Late-Night Fatigue Warning
        # Triggered between 11 PM and 4 AM if user fatigue is high
        if now_dt.hour >= 23 or now_dt.hour <= 4:
            if fatigue > 0.65:
                # User is coding late at night and is highly exhausted
                return InitiativeCandidate(
                    category="restoration",
                    priority=InterruptionPriority.HIGH,
                    suggestion="Boss, noting the late hour and high fatigue levels, I suggest saving your active code revisions. Sleep degradation will impact your productivity tomorrow.",
                    confidence=0.85,
                    context_snapshot={"fatigue": fatigue, "hour": now_dt.hour}
                )

        # Rule 2: Repeated Failed Workflow / Debugging Loop Recovery
        # Triggered when user is stuck in a frustrated debugging loop (consecutive shell command errors)
        if frustration_loop and frustration > 0.75:
            return InitiativeCandidate(
                category="productivity",
                priority=InterruptionPriority.MEDIUM,
                suggestion="Sir, observing consecutive compiler/command failures, I suggest isolating this function block or verifying the database credentials before re-running.",
                confidence=0.90,
                context_snapshot={"frustration": frustration, "workflow": workflow}
            )

        # Rule 3: Severe System Failure Alert
        # Triggered by critical exceptions or hardware battery drops
        if event_type == "system_failure" or event_type == "error_occurred":
            err = (payload.get("error") or payload.get("message") or "unhandled crash").lower()
            if any(kw in err for kw in ["connection refused", "port in use", "access denied", "out of memory"]):
                return InitiativeCandidate(
                    category="safety",
                    priority=InterruptionPriority.HIGH,
                    suggestion=f"Sir, observing a critical system socket block: '{err[:50]}'. I suggest verifying local port bounds and active services.",
                    confidence=0.95,
                    context_snapshot={"error": err}
                )

        # Rule 4: Task Continuity / Deadline Reminder on returning
        if event_type == "user_active":
            # Welcome back check - only if fatigue is low and focus is fresh!
            away_duration = payload.get("away_duration", 0)
            if away_duration > 1800 and fatigue < 0.40: # Away over 30 mins, returning refreshed
                # Access tasks safely from context
                tasks_count = raw_context.get("pending_tasks_count", 0)
                if tasks_count > 0:
                    return InitiativeCandidate(
                        category="productivity",
                        priority=InterruptionPriority.LOW,
                        suggestion=f"Welcome back, Boss. For continuity, you have {tasks_count} pending tasks remaining. Ready when you are.",
                        confidence=0.75,
                        context_snapshot={"pending_tasks": tasks_count}
                    )

        # Rule 5: Critical Hardware Protection
        if event_type == "battery_critical":
            pct = payload.get("percentage") or payload.get("level", 5)
            return InitiativeCandidate(
                category="safety",
                priority=InterruptionPriority.CRITICAL,
                suggestion=f"Emergency Alert, Sir: The battery has dropped to {pct}%. Please connect the power adapter immediately to prevent hardware power cuts.",
                confidence=1.0,
                context_snapshot={"battery_percentage": pct}
            )

        return None
