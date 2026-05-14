import time
import logging
from typing import Dict, Any
from .models import HealthRegistry, HealthState
from core.event_bus import bus, Event, EventPriority

logger = logging.getLogger("HeartbeatTracker")

class SubsystemHeartbeatTracker:
    """
    Monitors incoming heartbeats and passive activity to update subsystem health states.
    """
    def __init__(self, registry: HealthRegistry):
        self.registry = registry

    def register_activity(self, node_id: str, latency_ms: float = 0.0):
        """Records a successful heartbeat or activity from a subsystem."""
        node = self.registry.get_node(node_id)
        if not node:
            return

        now = time.time()
        old_state = node.state
        
        node.last_heartbeat = now
        node.missed_beats = 0
        node.latency_ms = latency_ms
        
        if old_state in (HealthState.DEGRADED, HealthState.STALLED, HealthState.DISCONNECTED, HealthState.RECOVERING):
            node.state = HealthState.HEALTHY
            node.recovery_attempts = 0 # Reset circuit breaker
            
            # Emit recovery success
            bus.publish(Event(
                event_type="subsystem_recovered",
                payload={"node_id": node.id, "name": node.name},
                priority=EventPriority.HIGH,
                source_agent="health_monitor"
            ))
            logger.info(f"Subsystem {node.name} recovered and is now HEALTHY.")

    def evaluate_health(self):
        """
        Iterates over all nodes and degrades their state based on timeouts.
        Returns a list of nodes that require recovery intervention.
        """
        now = time.time()
        nodes_needing_recovery = []

        for node in self.registry.get_all().values():
            if node.state == HealthState.FAILED:
                continue # Ignore permanently failed nodes until manual reset
                
            if node.state == HealthState.RECOVERING:
                continue # Currently being handled by RecoveryCoordinator

            time_since_beat = now - node.last_heartbeat
            new_state = node.state

            if time_since_beat > node.disconnect_timeout_sec:
                new_state = HealthState.DISCONNECTED
            elif time_since_beat > node.stalled_timeout_sec:
                new_state = HealthState.STALLED
            elif time_since_beat > node.degraded_timeout_sec:
                new_state = HealthState.DEGRADED

            if new_state != node.state:
                node.state = new_state
                node.missed_beats += 1
                
                # Emit state degradation
                bus.publish(Event(
                    event_type=f"subsystem_{new_state.value}",
                    payload={"node_id": node.id, "name": node.name, "time_since_beat": time_since_beat},
                    priority=EventPriority.HIGH,
                    source_agent="health_monitor"
                ))
                logger.warning(f"Subsystem {node.name} state changed to {new_state.value} (Silence: {time_since_beat:.1f}s)")

            # If node is disconnected or stalled, it needs recovery
            if new_state in (HealthState.DISCONNECTED, HealthState.STALLED):
                nodes_needing_recovery.append(node)

        return nodes_needing_recovery

    def mark_error(self, node_id: str):
        """Records an operational error for a subsystem."""
        node = self.registry.get_node(node_id)
        if node:
            node.error_count += 1
