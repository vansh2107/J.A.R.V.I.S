"""
Source Adapters and Event Normalization Layer for VERONICA.
Normalizes heterogeneous raw J.A.R.V.I.S events into high-fidelity CognitiveObservations.
"""

from __future__ import annotations
import datetime
import time
from typing import Any, Dict, Optional, List
from veronica.observation.interfaces import ISourceAdapter
from veronica.observation.models import CognitiveObservation


class VeronicaEventNormalizer:
    """Central gateway that maps and normalizes raw event streams into CognitiveObservations."""

    @staticmethod
    def normalize_event(topic: str, raw_payload: Dict[str, Any], source: str) -> Optional[CognitiveObservation]:
        """Normalize raw dictionary parameters based on event category typing."""
        t = topic.lower().strip()
        s = source.lower().strip()

        # Extract basic values
        context = dict(raw_payload)
        tags: List[str] = [t, s]
        persistence = "short_term"

        # 1. Parse categories and inject semantic metadata
        if t == "app_changed" or t == "app_opened":
            to_app = raw_payload.get("to") or raw_payload.get("app_name") or "unknown"
            from_app = raw_payload.get("from") or "unknown"
            context = {"to": to_app, "from": from_app}
            tags.extend(["workspace_shift", "productivity"])
            
            # Map transient apps to lower persistence
            if any(app in to_app.lower() for app in ["calculator", "explorer", "cmd"]):
                persistence = "transient"

        elif t == "browser_tab_changed" or t == "browser_domain_changed":
            domain = raw_payload.get("domain") or raw_payload.get("tab") or "unknown"
            context = {"domain": domain}
            tags.extend(["web_traffic", "active_focus"])

        elif t == "command_executed" or t == "shell_executed":
            cmd = raw_payload.get("command") or raw_payload.get("cmd") or ""
            status = raw_payload.get("status") or "success"
            context = {"command": cmd, "status": status}
            tags.extend(["system_control", "terminal_command"])
            
            # Command failures represent operational errors!
            if status == "failed" or raw_payload.get("exit_code", 0) != 0:
                tags.append("operational_error")
                persistence = "long_term"  # Durable failure logs

        elif t == "coding_streak":
            minutes = raw_payload.get("minutes") or raw_payload.get("duration", 0)
            context = {"minutes": minutes, "language": raw_payload.get("language", "python")}
            tags.extend(["deep_work", "development"])
            persistence = "long_term"

        elif t == "distraction_alert":
            switches = raw_payload.get("switches", 0)
            context = {"switches": switches, "interval_sec": raw_payload.get("interval", 60)}
            tags.extend(["attention_leak", "stress_indicator"])
            persistence = "long_term"

        elif t == "user_idle":
            seconds = raw_payload.get("seconds") or raw_payload.get("idle_time", 0)
            context = {"seconds": seconds}
            tags.extend(["presence_shift", "idle_state"])
            
            if seconds > 600:  # Over 10 mins idle
                persistence = "long_term"

        elif t == "user_active":
            duration = raw_payload.get("away_duration", 0)
            context = {"away_duration_sec": duration}
            tags.extend(["presence_shift", "active_state"])

        elif t == "battery_low" or t == "battery_critical":
            percent = raw_payload.get("percentage") or raw_payload.get("level", 15)
            context = {"percentage": percent}
            tags.extend(["power_alert", "hardware_monitor"])
            persistence = "long_term"

        elif t == "error_occurred" or t == "system_failure":
            error_msg = raw_payload.get("error") or raw_payload.get("message") or "Unknown error"
            trace = raw_payload.get("traceback") or raw_payload.get("trace") or ""
            context = {"error": error_msg, "traceback": trace[:1000]}
            tags.extend(["failure_event", "system_health"])
            persistence = "long_term"

        elif t == "task_completed" or t == "task_created":
            task_id = raw_payload.get("task_id") or ""
            title = raw_payload.get("title") or raw_payload.get("text") or "Untitled task"
            context = {"task_id": task_id, "title": title}
            tags.extend(["task_management", "productivity"])
            persistence = "long_term"

        elif t == "env.raw.audio_activity" or t == "microphone_activity":
            db = raw_payload.get("decibels") or raw_payload.get("volume", 0)
            context = {"decibels": db}
            tags.extend(["vocal_dynamics", "ambient_awareness"])
            persistence = "transient"

        else:
            # General generic event mapping
            tags.append("generic_observation")

        # 2. Append Temporal Metadata System
        now_dt = datetime.datetime.now()
        temporal = {
            "hour_of_day": now_dt.hour,
            "day_of_week": now_dt.strftime("%A"),
            "is_weekend": now_dt.weekday() >= 5,
            "minute_offset": now_dt.hour * 60 + now_dt.minute,
            "epoch": time.time()
        }

        # Build clean model (scores are calculated dynamically in Pipeline using Scorer)
        return CognitiveObservation(
            source=source,
            category=topic,
            context=context,
            persistence_level=persistence,
            tags=list(set(tags)),
            temporal_metadata=temporal
        )
