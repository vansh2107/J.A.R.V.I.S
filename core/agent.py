import threading
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
from core.event_bus import bus

class Agent(ABC):
    """Base class for all specialized agents."""
    
    def __init__(self, name: str):
        self.name = name
        self.running = False
        self.confidence_score = 1.0  # Default confidence
        self._heartbeat_thread = None

    @abstractmethod
    def start(self):
        """Initialize and start the agent."""
        self.running = True
        self._start_heartbeat()

    def _start_heartbeat(self):
        if not self._heartbeat_thread:
            self._heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
            self._heartbeat_thread.start()

    def _heartbeat_loop(self):
        while self.running:
            try:
                start_time = time.time()
                # Simulate a tiny internal check
                latency = (time.time() - start_time) * 1000
                self.publish_event("AgentHeartbeat", {"name": self.name, "latency_ms": latency}, priority="BACKGROUND")
            except:
                pass
            time.sleep(15) # Heartbeat every 15s

    @abstractmethod
    def stop(self):
        """Gracefully shutdown the agent."""
        self.running = False

    def health_check(self) -> bool:
        """Return True if agent is healthy."""
        return self.running

    def publish_event(self, event_type: str, payload: Dict[str, Any] = None, 
                      priority: str = "MEDIUM", correlation_id: str = None):
        """Publish a structured event to the shared event bus."""
        from core.event_bus import EventPriority
        p = EventPriority[priority.upper()] if isinstance(priority, str) else priority
        bus.publish(
            event=event_type,
            payload=payload,
            priority=p,
            source=self.name,
            correlation_id=correlation_id
        )

    def subscribe_to_event(self, event_type: str, callback):
        """Subscribe to an event on the shared event bus."""
        bus.subscribe(event_type, callback)

    @abstractmethod
    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle a task routed by the orchestrator.
        Returns a result dictionary with 'result', 'confidence', and 'reasoning'.
        """
        pass
