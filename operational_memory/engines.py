import time
import logging
from typing import Dict, Any, List
from .store import MemoryStore
from core.event_bus import bus, Event, EventPriority

logger = logging.getLogger("MemoryEngines")

class PatternDetector:
    """
    Detects short-term sequential patterns and long-term habitual relations.
    (e.g., App X opens shortly after App Y, or Phone unlocked immediately after PC idle).
    """
    def __init__(self, store: MemoryStore):
        self.store = store
        
    def evaluate_sequence(self, current_event: Dict[str, Any]):
        """Evaluates if the current event forms a pattern with recent events."""
        recent = self.store.query_recent_events(limit=5)
        if not recent:
            return
            
        now = current_event["timestamp"]
        curr_type = current_event["event_type"]
        curr_val = str(current_event["payload"].get("app_name") or current_event["payload"].get("state", ""))
        
        if not curr_val:
            return
            
        curr_context = f"{curr_type}:{curr_val}"

        for prev in recent:
            if prev["timestamp"] == now:
                continue
                
            time_diff = now - prev["timestamp"]
            
            # If events happened within 3 minutes of each other, they might be sequentially related
            if time_diff < 180.0:
                prev_type = prev["event_type"]
                prev_val = str(prev["payload"].get("app_name") or prev["payload"].get("state", ""))
                
                if not prev_val or prev_val == curr_val:
                    continue
                    
                prev_context = f"{prev_type}:{prev_val}"
                
                # Increment association: prev_context -> curr_context
                # e.g., app_opened:chrome -> app_opened:vscode
                self.store.update_association(
                    source=prev_context,
                    target=curr_context,
                    assoc_type="sequential_transition",
                    timestamp=now,
                    weight_delta=0.5
                )

class ContextIndexer:
    """
    Indexes events into temporal and spatial buckets.
    (e.g., 'coding' happens mostly in 'evening_bucket').
    """
    def __init__(self, store: MemoryStore):
        self.store = store
        
    def get_time_bucket(self, timestamp: float) -> str:
        """Categorizes time of day into semantic buckets."""
        hour = time.localtime(timestamp).tm_hour
        if 5 <= hour < 12:
            return "morning"
        elif 12 <= hour < 17:
            return "afternoon"
        elif 17 <= hour < 22:
            return "evening"
        else:
            return "night"
            
    def get_day_bucket(self, timestamp: float) -> str:
        """Categorizes day of week."""
        wday = time.localtime(timestamp).tm_wday
        return "weekend" if wday >= 5 else "weekday"

    def index_context(self, current_event: Dict[str, Any]):
        """Records the temporal context of an event."""
        now = current_event["timestamp"]
        evt_type = current_event["event_type"]
        payload_val = str(current_event["payload"].get("activity") or current_event["payload"].get("state", ""))
        
        if not payload_val:
            return
            
        context_key = f"{evt_type}:{payload_val}"
        time_bucket = self.get_time_bucket(now)
        day_bucket = self.get_day_bucket(now)
        
        self.store.increment_temporal_stat(context_key, time_bucket)
        self.store.increment_temporal_stat(context_key, day_bucket)

class HabitTracker:
    """
    Monitors high-weight associations and promotes them to 'Habits' via the EventBus.
    """
    def __init__(self, store: MemoryStore):
        self.store = store
        self.threshold = 10.0 # Arbitrary threshold for when a pattern becomes a habit
        
    def check_for_habits(self, source_context: str):
        """Checks if a source context has any strongly established targets."""
        strong_targets = self.store.get_strong_associations(source_context, "sequential_transition", min_weight=self.threshold)
        
        for target in strong_targets:
            # Emit a semantic habit detection event
            bus.publish(
                Event(
                    event_type="habit_identified",
                    payload={
                        "source": source_context,
                        "target": target["target"],
                        "confidence": target["weight"]
                    },
                    source_agent="operational_memory"
                )
            )
            logger.info(f"Habit identified: {source_context} -> {target['target']} (Weight: {target['weight']})")
