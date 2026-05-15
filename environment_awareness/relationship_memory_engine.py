import logging
import json
import os
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class RelationshipMemoryEngine:
    """Stores high-level project goals and behavioral tendencies (Phase 4)."""
    def __init__(self, memory_path="logs/memory/relationship.json"):
        self.logger = logging.getLogger("EnvAwareness.RelationshipMemory")
        self.memory_path = memory_path
        self.data = {
            "projects": {},
            "preferences": {
                "preferred_tools": [],
                "notification_style": "minimal"
            },
            "tendencies": {
                "peak_productivity_hour": 10,
                "focus_leaks": []
            }
        }
        self._load()

    def start(self):
        bus.subscribe(EnvTopics.SESSION_ENDED, self._on_session_end)
        bus.subscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)
        self.logger.info("Relationship Memory Engine started")

    def stop(self):
        self._save()
        bus.unsubscribe(EnvTopics.SESSION_ENDED, self._on_session_end)
        bus.unsubscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)

    def _load(self):
        if os.path.exists(self.memory_path):
            try:
                with open(self.memory_path, "r") as f:
                    self.data.update(json.load(f))
            except Exception as e:
                self.logger.error(f"Failed to load relationship memory: {e}")

    def _save(self):
        os.makedirs(os.path.dirname(self.memory_path), exist_ok=True)
        try:
            with open(self.memory_path, "w") as f:
                json.dump(self.data, f, indent=4)
        except Exception as e:
            self.logger.error(f"Failed to save relationship memory: {e}")

    def _on_session_end(self, event: Event):
        # Extract project context from session if possible
        session_type = event.payload.get("type")
        duration = event.payload.get("duration", 0)
        if duration > 1800: # 30 mins
            # Logic to infer project name from active window/app history would go here
            pass

    def _on_activity(self, event: Event):
        # Update tendencies
        pass

    def get_context_for_restoration(self):
        """Returns the most relevant unfinished project context."""
        ongoing = [p for p in self.data["projects"].values() if p.get("status") == "ongoing"]
        return ongoing[0] if ongoing else None
