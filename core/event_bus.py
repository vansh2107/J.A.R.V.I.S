import threading
import logging
import time
import uuid
import json
import os
from typing import Any, Callable, Dict, List, Optional, Union
from dataclasses import dataclass, field, asdict
from enum import Enum
from concurrent.futures import ThreadPoolExecutor

class EventPriority(Enum):
    CRITICAL = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    BACKGROUND = 4

@dataclass
class Event:
    event_type: str
    payload: Dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    source_agent: str = "unknown"
    priority: EventPriority = EventPriority.MEDIUM
    correlation_id: Optional[str] = None
    session_id: Optional[str] = None

    def to_dict(self):
        d = asdict(self)
        d["priority"] = self.priority.name
        return d

class EventBus:
    """
    Advanced real-time event bus architecture.
    Supports priorities, async execution, correlation, and persistence.
    """
    def __init__(self, log_file: str = "logs/event_history.jsonl"):
        self._subs: Dict[str, List[Callable]] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=10, thread_name_prefix="EventBus")
        self.log_file = log_file
        
        # Ensure log directory exists
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)

    def subscribe(self, event_type: str, callback: Callable[[Event], None]) -> None:
        """Subscribe to a specific event type."""
        with self._lock:
            self._subs.setdefault(event_type, []).append(callback)
            logging.debug(f"EventBus: Subscribed to {event_type}")

    def unsubscribe(self, event_type: str, callback: Callable) -> None:
        """Unsubscribe from an event type."""
        with self._lock:
            if event_type in self._subs:
                self._subs[event_type] = [c for c in self._subs[event_type] if c is not callback]

    def publish(self, event: Union[Event, str], payload: Optional[Dict] = None, 
                priority: EventPriority = EventPriority.MEDIUM, 
                source: str = "system", correlation_id: str = None) -> str:
        """
        Publish an event to the bus. 
        Accepts either an Event object or raw parameters.
        """
        if isinstance(event, str):
            event = Event(
                event_type=event,
                payload=payload or {},
                priority=priority,
                source_agent=source,
                correlation_id=correlation_id
            )
        
        # 1. Persist the event (asynchronous logging)
        self._executor.submit(self._log_event, event)
        
        # 2. Distribute to subscribers
        with self._lock:
            # Match specific type or wildcard (if implemented, but let's stick to exact for now)
            callbacks = list(self._subs.get(event.event_type, []))
            # Support global listeners
            callbacks.extend(self._subs.get("*", []))
            
        for cb in callbacks:
            self._executor.submit(self._safe_dispatch, cb, event)
            
        return event.event_id

    def _safe_dispatch(self, callback: Callable, event: Event):
        """Execute callback and catch errors to prevent bus crashes."""
        try:
            callback(event)
        except Exception as exc:
            logging.error(f"EventBus: Callback error on {event.event_type}: {exc}")

    def _log_event(self, event: Event):
        """Write event to persistent storage for replay/debug."""
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(event.to_dict()) + "\n")
        except Exception as e:
            logging.debug(f"EventBus: Logging failed: {e}")

    def replay(self, correlation_id: str) -> List[Event]:
        """Retrieve all events associated with a correlation ID from logs."""
        events = []
        if not os.path.exists(self.log_file):
            return events
            
        try:
            with open(self.log_file, "r", encoding="utf-8") as f:
                for line in f:
                    data = json.loads(line)
                    if data.get("correlation_id") == correlation_id:
                        # Reconstruct event object
                        ev = Event(
                            event_type=data["event_type"],
                            payload=data["payload"],
                            event_id=data["event_id"],
                            timestamp=data["timestamp"],
                            source_agent=data["source_agent"],
                            priority=EventPriority[data["priority"]],
                            correlation_id=data["correlation_id"],
                            session_id=data["session_id"]
                        )
                        events.append(ev)
        except Exception as e:
            logging.error(f"EventBus: Replay error: {e}")
            
        return events

# Global singleton
bus = EventBus()
