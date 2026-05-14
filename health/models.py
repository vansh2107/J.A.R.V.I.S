from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
import time

class HealthState(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    STALLED = "stalled"
    DISCONNECTED = "disconnected"
    FAILED = "failed"
    RECOVERING = "recovering"

@dataclass
class SubsystemHealth:
    id: str
    name: str
    state: HealthState = HealthState.HEALTHY
    last_heartbeat: float = field(default_factory=time.time)
    missed_beats: int = 0
    recovery_attempts: int = 0
    last_recovery_time: float = 0.0
    latency_ms: float = 0.0
    error_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Thresholds
    degraded_timeout_sec: float = 30.0
    stalled_timeout_sec: float = 60.0
    disconnect_timeout_sec: float = 120.0

class HealthRegistry:
    """In-memory tracking of all registered subsystems and their states."""
    def __init__(self):
        self._nodes: Dict[str, SubsystemHealth] = {}
        
        # Pre-register expected core subsystems
        self.register("core_event_bus", "Event Bus", degraded=15.0, stalled=30.0, disconnect=60.0)
        self.register("subsystem_vision", "VISION Desktop", degraded=30.0, stalled=60.0, disconnect=120.0)
        self.register("subsystem_friday", "FRIDAY Mobile", degraded=45.0, stalled=90.0, disconnect=180.0)
        self.register("engine_memory", "Operational Memory", degraded=60.0, stalled=120.0, disconnect=300.0)
        self.register("engine_automation", "Proactive Automation", degraded=60.0, stalled=120.0, disconnect=300.0)

    def register(self, node_id: str, name: str, degraded: float, stalled: float, disconnect: float):
        self._nodes[node_id] = SubsystemHealth(
            id=node_id, 
            name=name,
            degraded_timeout_sec=degraded,
            stalled_timeout_sec=stalled,
            disconnect_timeout_sec=disconnect
        )

    def get_node(self, node_id: str) -> Optional[SubsystemHealth]:
        return self._nodes.get(node_id)
        
    def get_all(self) -> Dict[str, SubsystemHealth]:
        return self._nodes
