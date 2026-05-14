import time
import threading
import logging
from typing import Dict, Any

from core.event_bus import bus, Event, EventPriority
from .models import HealthRegistry
from .tracker import SubsystemHeartbeatTracker
from .recovery import RecoveryCoordinator

logger = logging.getLogger("HealthManager")

class HealthManager:
    """
    Central orchestration layer for Ecosystem Health and Self-Healing.
    """
    def __init__(self):
        self.registry = HealthRegistry()
        self.tracker = SubsystemHeartbeatTracker(self.registry)
        self.recovery = RecoveryCoordinator()
        
        self._running = False
        self._monitor_thread = None
        
        self._subscribe_events()
        self.start()

    def _subscribe_events(self):
        """Passively listens to the bus to infer subsystem health."""
        bus.subscribe("*", self._on_any_event)
        # Explicit heartbeats
        bus.subscribe("subsystem_heartbeat", self._on_heartbeat)

    def _on_any_event(self, event: Event):
        """
        Infers that a subsystem is alive if it is publishing events.
        """
        source = event.source_agent
        if not source:
            return
            
        # Map generic event sources to our registry IDs
        node_map = {
            "vision": "subsystem_vision",
            "friday": "subsystem_friday",
            "operational_memory": "engine_memory",
            "automation_engine": "engine_automation",
            "event_bus": "core_event_bus"
        }
        
        node_id = node_map.get(source)
        if node_id:
            # We don't have exact latency on passive events, so we pass 0.0
            self.tracker.register_activity(node_id, latency_ms=0.0)

    def _on_heartbeat(self, event: Event):
        """Handles explicit heartbeat payloads from subsystems."""
        node_id = event.payload.get("node_id")
        latency = event.payload.get("latency_ms", 0.0)
        
        if node_id:
            self.tracker.register_activity(node_id, latency)

    def start(self):
        """Starts the background health monitoring loop."""
        if self._running:
            return
        self._running = True
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            daemon=True,
            name="HealthMonitorLoop"
        )
        self._monitor_thread.start()
        logger.info("Ecosystem Health Monitoring online.")

    def stop(self):
        self._running = False

    def _monitor_loop(self):
        """
        Periodically evaluates the health of all registered subsystems.
        Triggers recovery for any that are degraded/stalled.
        """
        while self._running:
            try:
                # 1. Update states based on time since last heartbeat
                nodes_needing_recovery = self.tracker.evaluate_health()
                
                # 2. Attempt self-healing
                if nodes_needing_recovery:
                    self.recovery.attempt_recovery(nodes_needing_recovery)
                    
            except Exception as e:
                logger.error(f"Health Monitor Loop crashed: {e}")
                
            # Run checks every 5 seconds.
            time.sleep(5.0)

    def get_ecosystem_status(self) -> Dict[str, Any]:
        """Provides a real-time dashboard snapshot of ecosystem health."""
        snapshot = {}
        for node_id, node in self.registry.get_all().items():
            snapshot[node_id] = {
                "name": node.name,
                "state": node.state.value,
                "missed_beats": node.missed_beats,
                "recovery_attempts": node.recovery_attempts,
                "latency_ms": node.latency_ms
            }
        return snapshot
