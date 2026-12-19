import time
import threading
from typing import Dict, Any, List
import json
from collections import deque
import logging

from event_bus import bus, Event

logger = logging.getLogger("LiveStateAggregator")

class LiveStateAggregator:
    """
    Maintains a thread-safe, unified global snapshot of the J.A.R.V.I.S. ecosystem.
    Listens to the EventBus and mutates the state dictionary.
    """
    def __init__(self):
        self._lock = threading.Lock()
        
        # Core state objects
        self.state = {
            "system_uptime": time.time(),
            "health": {},
            "presence": {
                "state": "unknown",
                "device": "none",
                "last_update": 0.0
            },
            "automation": {
                "active_workflow": None,
                "last_action": None,
                "status": "idle"
            },
            "memory_insights": [],
            "friday_device": {
                "battery": "unknown",
                "is_charging": False,
                "network": "unknown"
            }
        }
        
        # Ring buffer for the event stream (keep last 50 events)
        self.recent_events: deque = deque(maxlen=50)
        
        self._subscribe_events()

    def _subscribe_events(self):
        """Passively ingest ALL events to update the live dashboard state."""
        bus.subscribe("*", self._ingest_event)

    def _ingest_event(self, event: Event):
        with self._lock:
            # Add to raw event stream
            event_snapshot = {
                "id": str(time.time()),
                "timestamp": time.time(),
                "type": event.event_type,
                "source": event.source_agent,
                "priority": event.priority.value,
                "payload_preview": str(event.payload)[:100] # Don't send massive blobs to UI
            }
            self.recent_events.appendleft(event_snapshot)

            # Route specific state updates based on event type
            if "subsystem_" in event.event_type:
                self._update_health(event)
            elif event.event_type == "presence_changed":
                self._update_presence(event)
            elif "workflow_" in event.event_type or "action_" in event.event_type:
                self._update_automation(event)
            elif event.event_type == "habit_identified":
                self._update_memory(event)
            elif event.event_type in ("device_telemetry", "friday_device_status"):
                self._update_friday(event)

    def _update_health(self, event: Event):
        node_id = event.payload.get("node_id")
        if not node_id:
            return
            
        if node_id not in self.state["health"]:
            self.state["health"][node_id] = {"name": event.payload.get("name", node_id), "status": "unknown"}
            
        # e.g., event_type "subsystem_degraded" -> state "degraded"
        status_raw = event.event_type.replace("subsystem_", "")
        if status_raw in ("healthy", "degraded", "stalled", "disconnected", "failed", "recovering", "recovered"):
            if status_raw == "recovered":
                status_raw = "healthy"
            self.state["health"][node_id]["status"] = status_raw
            self.state["health"][node_id]["last_update"] = time.time()

    def _update_presence(self, event: Event):
        self.state["presence"]["state"] = event.payload.get("new_state", "unknown")
        self.state["presence"]["device"] = event.payload.get("device", "unknown")
        self.state["presence"]["last_update"] = time.time()

    def _update_automation(self, event: Event):
        if event.event_type == "workflow_started":
            self.state["automation"]["active_workflow"] = event.payload.get("name")
            self.state["automation"]["status"] = "running"
        elif event.event_type in ("workflow_completed", "workflow_failed"):
            self.state["automation"]["active_workflow"] = None
            self.state["automation"]["status"] = "idle"
        elif event.event_type in ("action_executed", "action_failed"):
            self.state["automation"]["last_action"] = event.payload.get("step_name")

    def _update_memory(self, event: Event):
        insight = f"{event.payload.get('source')} -> {event.payload.get('target')}"
        if insight not in self.state["memory_insights"]:
            self.state["memory_insights"].insert(0, insight)
            self.state["memory_insights"] = self.state["memory_insights"][:5] # Keep top 5

    def _update_friday(self, event: Event):
        self.state["friday_device"].update(event.payload)

    def get_snapshot(self) -> Dict[str, Any]:
        """Returns a thread-safe copy of the entire system state."""
        with self._lock:
            snapshot = dict(self.state)
            snapshot["event_stream"] = list(self.recent_events)
            return snapshot
