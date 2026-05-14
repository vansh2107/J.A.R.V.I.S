import time
import logging
from typing import Dict, Any

from core.event_bus import bus, Event, EventPriority
from .store import MemoryStore
from .engines import PatternDetector, ContextIndexer, HabitTracker

logger = logging.getLogger("MemoryManager")

class MemoryManager:
    """
    Centralized long-term Operational Memory Manager.
    Listens to the event bus, records semantic telemetry, and builds contextual habits.
    """
    def __init__(self):
        self.store = MemoryStore()
        self.pattern_detector = PatternDetector(self.store)
        self.context_indexer = ContextIndexer(self.store)
        self.habit_tracker = HabitTracker(self.store)
        
        self.last_prune_time = time.time()
        
        self._subscribe_events()

    def _subscribe_events(self):
        """Subscribes to all behavioral tracking events across the ecosystem."""
        bus.subscribe("presence_changed", self._on_presence_changed)
        bus.subscribe("activity_started", self._on_activity_changed)
        bus.subscribe("app_opened", self._on_app_opened)
        
        # Add a low-priority tick for maintenance
        bus.subscribe("system_tick_hourly", self._on_maintenance_tick)

    def _process_event(self, category: str, event_type: str, device: str, payload: Dict[str, Any]):
        """Ingests an event, records it, and attempts pattern matching."""
        now = time.time()
        event_wrapper = {
            "timestamp": now,
            "category": category,
            "event_type": event_type,
            "device": device,
            "payload": payload
        }
        
        # 1. Record raw telemetry
        self.store.record_event(now, category, event_type, device, payload)
        
        # 2. Extract and index context (time/day buckets)
        self.context_indexer.index_context(event_wrapper)
        
        # 3. Detect sequential patterns
        self.pattern_detector.evaluate_sequence(event_wrapper)
        
        # 4. Check if this new activity triggers any strong habit identification
        val = str(payload.get("app_name") or payload.get("activity") or payload.get("state") or "")
        if val:
            self.habit_tracker.check_for_habits(f"{event_type}:{val}")
            
        # Emit confirmation of memory processed
        bus.publish(Event(
            event_type="memory_updated",
            payload={"category": category, "type": event_type},
            priority=EventPriority.BACKGROUND,
            source_agent="operational_memory"
        ))

    def _on_presence_changed(self, event: Event):
        new_state = event.payload.get("new_state", "unknown")
        device = event.payload.get("device", "unknown")
        self._process_event("behavioral", "presence_state", device, {"state": new_state})

    def _on_activity_changed(self, event: Event):
        activity = event.payload.get("activity", "unknown")
        self._process_event("workflow", "activity_started", "desktop", {"activity": activity})

    def _on_app_opened(self, event: Event):
        app_name = event.payload.get("to", "unknown")
        self._process_event("device_usage", "app_opened", "desktop", {"app_name": app_name})

    def _on_maintenance_tick(self, event: Event):
        """Periodically decay old memories and prune bloated database logs."""
        now = time.time()
        # Only run maintenance at most once every 6 hours
        if now - self.last_prune_time < 21600:
            return
            
        logger.info("Running memory maintenance: pruning events and decaying associations.")
        self.last_prune_time = now
        
        # 30-day TTL for raw events
        cutoff = now - (30 * 24 * 3600)
        self.store.prune_old_events(cutoff)
        
        # Decay habit associations
        self.store.decay_associations(decay_factor=0.95, min_weight=0.5)

    # -- Public API Hooks --
    def predict_next_action(self, current_context: str) -> str:
        """Query interface for proactive AI automation."""
        associations = self.store.get_strong_associations(current_context, "sequential_transition", min_weight=2.0)
        if associations:
            return associations[0]["target"] # return the highest weighted prediction
        return "unknown"
