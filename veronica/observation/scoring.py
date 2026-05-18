"""
Scoring and Evaluation engine for VERONICA's Observation Nervous System.
Computes cognitive values, emotional weight, and real-time task relevance.
"""

from __future__ import annotations
import re
from typing import Any, Dict
from veronica.observation.interfaces import IObservationScorer


class VeronicaObservationScorer(IObservationScorer):
    """Calculates cognitive impact metrics dynamically using heuristic and lexical analysis."""

    def calculate_importance(self, category: str, source: str, context: Dict[str, Any]) -> float:
        """Evaluate raw importance [0.0 - 1.0] based on critical categories, error logs, or user focus."""
        c = category.lower().strip()
        s = source.lower().strip()

        # 1. Base scores by category type
        base_scores = {
            "battery_critical": 0.95,
            "battery_low": 0.85,
            "system_failure": 0.90,
            "error_occurred": 0.80,
            "incoming_call": 0.75,
            "coding_streak": 0.70,
            "distraction_alert": 0.65,
            "app_opened": 0.40,
            "user_idle": 0.50,
            "user_active": 0.50,
            "periodic_check": 0.20,
            "microphone_activity": 0.30,
        }

        score = base_scores.get(c, 0.40)

        # 2. Contextual escalations
        # Escalation for critical keywords in payload descriptions or exception trails
        text_fields = [
            str(context.get("error")),
            str(context.get("message")),
            str(context.get("to")),
            str(context.get("title")),
        ]
        combined_text = " ".join(text_fields).lower()

        if any(kw in combined_text for kw in ["critical", "fatal", "exception", "crashed", "terminated"]):
            score = max(score, 0.85)
        elif any(kw in combined_text for kw in ["warning", "failed", "unhandled", "timeout"]):
            score = max(score, 0.70)

        # High priority source classification
        if s == "hardware_monitor" or s == "health_manager":
            score = min(1.0, score + 0.1)

        return round(score, 2)

    def calculate_emotional_weight(self, category: str, context: Dict[str, Any]) -> float:
        """Evaluate potential user stress/fatigue emotional indices [0.0 - 1.0]."""
        c = category.lower().strip()
        weight = 0.0

        # Check for error state stressors
        text_fields = [
            str(context.get("error")),
            str(context.get("message")),
            str(context.get("to")),
        ]
        combined_text = " ".join(text_fields).lower()

        # 1. Evaluate cognitive fatigue markers
        if c == "distraction_alert":
            # Direct indication of divided attention / high stress switching
            weight = 0.60
            switches = context.get("switches", 0)
            if switches > 15:
                weight = 0.80
        elif c == "coding_streak":
            # Long session fatigue escalations
            minutes = context.get("minutes", 0)
            if minutes > 180:  # Over 3 hours coding straight
                weight = 0.75
            elif minutes > 120:
                weight = 0.50
            else:
                weight = 0.30
        
        # 2. Lexical stress cue markers
        if any(kw in combined_text for kw in ["crash", "corrupt", "failed to connect", "denied", "broken"]):
            weight = max(weight, 0.70)
        elif any(kw in combined_text for kw in ["bug", "error", "deprecate", "conflict"]):
            weight = max(weight, 0.40)

        # 3. Ambient auditory stressors
        if c == "env.raw.audio_activity":
            db_level = context.get("decibels", 0)
            if db_level > 80:  # Loud background noise
                weight = max(weight, 0.65)
            elif db_level > 65:
                weight = max(weight, 0.35)

        return round(weight, 2)

    def calculate_relevance(self, category: str, context: Dict[str, Any], active_behavior: Dict[str, float]) -> float:
        """Compute task-oriented relevance [0.0 - 1.0] comparing dynamic personality state focus."""
        c = category.lower().strip()

        # 1. If in a deep focus/professional mode, coding/app changes are highly relevant,
        # while casual apps or notifications have low task relevance.
        professionalism = active_behavior.get("professionalism", 0.5)
        warmth = active_behavior.get("warmth", 0.5)

        relevance = 0.5

        # Check context strings
        target_app = str(context.get("to") or context.get("app_name") or "").lower()

        if c == "app_opened" or c == "app_changed":
            if any(kw in target_app for kw in ["code", "studio", "py", "bash", "terminal", "git"]):
                # Development focus
                relevance = 0.5 + (0.5 * professionalism)
            elif any(kw in target_app for kw in ["youtube", "spotify", "music", "game"]):
                # Distraction focus
                relevance = 0.8 - (0.6 * professionalism)  # Highly professional = very low relevance for play apps
        
        elif c == "coding_streak":
            relevance = 0.6 + (0.4 * professionalism)
        
        elif c == "distraction_alert":
            relevance = 0.7 + (0.3 * professionalism)

        elif c in ["battery_low", "battery_critical", "system_failure"]:
            # Always extremely relevant to any operational state
            relevance = 0.95

        elif c == "user_idle" or c == "user_active":
            relevance = 0.60

        return round(relevance, 2)
