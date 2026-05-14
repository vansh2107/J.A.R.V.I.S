import time
import logging
from typing import List
from .models import SubsystemHealth, HealthState
from core.event_bus import bus, Event, EventPriority

logger = logging.getLogger("RecoveryCoordinator")

class RecoveryCoordinator:
    """
    Attempts to resurrect stalled or disconnected subsystems.
    Implements Circuit Breaker and Exponential Backoff.
    """
    def __init__(self, max_attempts: int = 5, base_backoff_sec: float = 10.0):
        self.max_attempts = max_attempts
        self.base_backoff_sec = base_backoff_sec

    def attempt_recovery(self, nodes: List[SubsystemHealth]):
        """Evaluates nodes needing recovery and triggers restart signals."""
        now = time.time()
        
        for node in nodes:
            # Check Circuit Breaker
            if node.recovery_attempts >= self.max_attempts:
                if node.state != HealthState.FAILED:
                    node.state = HealthState.FAILED
                    logger.error(f"CIRCUIT BREAKER OPEN: Subsystem {node.name} failed to recover after {self.max_attempts} attempts.")
                    bus.publish(Event(
                        event_type="subsystem_failed",
                        payload={"node_id": node.id, "name": node.name, "reason": "max_recovery_attempts_exceeded"},
                        priority=EventPriority.CRITICAL,
                        source_agent="health_monitor"
                    ))
                continue

            # Check Exponential Backoff
            # e.g., 10s, 20s, 40s, 80s...
            backoff_delay = self.base_backoff_sec * (2 ** node.recovery_attempts)
            time_since_last_recovery = now - node.last_recovery_time

            if time_since_last_recovery < backoff_delay:
                continue # Still in cooldown

            # Trigger Recovery
            node.state = HealthState.RECOVERING
            node.recovery_attempts += 1
            node.last_recovery_time = now

            logger.warning(f"Attempting recovery for {node.name} (Attempt {node.recovery_attempts}/{self.max_attempts})")

            # Route specific recovery actions
            self._dispatch_recovery_signal(node)

    def _dispatch_recovery_signal(self, node: SubsystemHealth):
        """Sends semantic recovery events back to the ecosystem."""
        bus.publish(Event(
            event_type="recovery_started",
            payload={"node_id": node.id, "name": node.name, "attempt": node.recovery_attempts},
            priority=EventPriority.HIGH,
            source_agent="health_monitor"
        ))
        
        # We broadcast a general restart hook that subsystems can listen to
        bus.publish(Event(
            event_type="restart_subsystem",
            payload={"target_node_id": node.id},
            priority=EventPriority.CRITICAL,
            source_agent="health_monitor"
        ))
