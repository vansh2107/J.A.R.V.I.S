import time
import logging
import psutil
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from event_bus import bus, EventPriority

@dataclass
class AgentHealth:
    name: str
    status: str = "unknown" # online, degraded, offline
    last_heartbeat: float = field(default_factory=time.time)
    error_count: int = 0
    latency_ms: float = 0.0

@dataclass
class ExecutionTrace:
    correlation_id: str
    start_time: float
    intent: str = "unknown"
    steps: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "executing" # completed, failed, interrupted
    end_time: Optional[float] = None

class OperationalManager:
    """
    Monitors system health, tracks action execution, and analyzes failures.
    Provides transparency into what J.A.R.V.I.S is doing and why.
    """
    
    def __init__(self):
        self.agents: Dict[str, AgentHealth] = {}
        self.traces: Dict[str, ExecutionTrace] = {}
        self._setup_listeners()

    def _setup_listeners(self):
        """Monitor the event bus for operational insights."""
        # "UserCommand" is the topic actually published by jarvis.handle_command
        # ("UserCommandReceived" alias also resolves to it).
        bus.subscribe("UserCommand", self._on_task_started)
        bus.subscribe("IntentStarted", self._on_intent_started)
        bus.subscribe("IntentCompleted", self._on_task_ended)
        bus.subscribe("ActionStarted", self._on_action_started)
        bus.subscribe("ActionCompleted", self._on_action_completed)
        bus.subscribe("ActionFailed", self._on_action_failed)
        bus.subscribe("AgentHeartbeat", self._on_agent_heartbeat)

    def _on_task_started(self, event):
        # UserCommand events are published without a correlation id; derive a
        # stable per-trace id so completion events can be matched.
        cid = event.correlation_id or f"user_cmd_{event.event_id}"
        self.traces[cid] = ExecutionTrace(
            correlation_id=cid,
            start_time=time.time(),
            intent="analyzing_intent"
        )

    def _on_intent_started(self, event):
        cid = event.correlation_id
        if cid in self.traces:
            self.traces[cid].intent = event.payload.get("intent", "unknown")
            self.traces[cid].steps.append({"time": time.time(), "event": "intent_detected", "data": event.payload})

    def _on_action_started(self, event):
        cid = event.correlation_id
        if cid in self.traces:
            self.traces[cid].steps.append({"time": time.time(), "event": "action_started", "data": event.payload})

    def _on_action_completed(self, event):
        cid = event.correlation_id
        if cid in self.traces:
            self.traces[cid].steps.append({"time": time.time(), "event": "action_completed", "data": event.payload})

    def _on_task_ended(self, event):
        cid = event.correlation_id
        if cid in self.traces:
            self.traces[cid].status = "completed"
            self.traces[cid].end_time = time.time()
            logging.info(f"Operational: Task {self.traces[cid].intent} completed in {self.traces[cid].end_time - self.traces[cid].start_time:.2f}s")

    def _on_action_failed(self, event):
        cid = event.correlation_id
        if cid in self.traces:
            self.traces[cid].status = "failed"
            self.traces[cid].steps.append({"time": time.time(), "event": "failure", "data": event.payload})
            logging.error(f"Operational: Task {self.traces[cid].intent} FAILED. Reason: {event.payload.get('reason')}")

    def _on_agent_heartbeat(self, event):
        name = event.payload.get("name")
        if name:
            if name not in self.agents:
                self.agents[name] = AgentHealth(name=name)
            self.agents[name].status = "online"
            self.agents[name].last_heartbeat = time.time()
            self.agents[name].latency_ms = event.payload.get("latency_ms", 0.0)

    def get_system_health(self) -> Dict[str, Any]:
        """Return aggregated health metrics for the entire system."""
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        
        active_agents = [a for a in self.agents.values() if time.time() - a.last_heartbeat < 30]
        
        return {
            "cpu_usage": cpu,
            "ram_usage": ram,
            "agents_online": len(active_agents),
            "agents_total": len(self.agents),
            "status": "healthy" if cpu < 90 and ram < 90 else "strained"
        }

    def get_active_traces(self) -> List[Dict[str, Any]]:
        """Return list of currently executing tasks."""
        return [t.__dict__ for t in self.traces.values() if t.status == "executing"]

# Global instance
operational = OperationalManager()
