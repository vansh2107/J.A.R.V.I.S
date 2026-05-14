# The Event Bus: Universal Ecosystem Routing

## Overview
At the heart of J.A.R.V.I.S. lies the `EventBus` (`core/event_bus.py`). It enforces a highly decoupled, asynchronous publisher-subscriber (Pub/Sub) pattern. Rather than having subsystems import each other and tightly couple their lifecycles, all data flows through the Bus as semantically tagged `Event` objects.

## Core Mechanics
- **Asynchronous Queues:** The bus operates using `asyncio.Queue`, ensuring that rapid bursts of telemetry (like mouse movements or high-frequency FRIDAY heartbeats) do not block core CLI processing.
- **Priority Tiers:** Events are dispatched with priorities (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `BACKGROUND`). System crashes leapfrog background telemetry in the queue.
- **Wildcard Subscriptions:** Managers can subscribe to explicit topics (e.g., `presence_changed`) or use wildcard hooks (`*`) to tap the entire ecosystem firehose (as seen in the `DashboardManager`).

## Data Schema
Every event enforces a strict dataclass structure:
```python
@dataclass
class Event:
    event_type: str            # The semantic topic (e.g. "subsystem_degraded")
    payload: Dict[str, Any]    # JSON-serializable payload
    source_agent: str          # Originating module (e.g. "health_monitor")
    priority: EventPriority    # Execution weight
```

## Architectural Decoupling Example
If FRIDAY disconnects, it does **not** call `jarvis.notify_disconnect()`. 
Instead:
1. `FridayServer` publishes `FridayDeviceDisconnected` to the Bus.
2. `HealthManager` (listening for all events) registers the timeout and publishes `subsystem_disconnected`.
3. `AutomationManager` (listening for health degradation) halts mobile-dependent workflows.
4. `DashboardManager` intercepts both events and renders the red failure badges on the UI.
None of these four systems explicitly import each other.
