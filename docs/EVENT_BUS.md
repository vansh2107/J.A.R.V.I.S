# Real-Time Event Bus Architecture

J.A.R.V.I.S. now utilizes a decoupled, asynchronous, and thread-safe event-driven architecture. This ensures that all agents, modules, and workflows can communicate in real-time without tight coupling.

---

## 🏗️ Architecture

The **Central Event Bus** (`core/event_bus.py`) serves as the nervous system of J.A.R.V.I.S., enabling a **Publish-Subscribe** model.

### 1. Structured Events
Every communication on the bus follows a standardized `Event` schema:
- **`event_type`**: The category of the event (e.g., `AppOpened`, `WorkflowChanged`).
- **`payload`**: A dictionary containing the event data.
- **`source_agent`**: The agent or module that published the event.
- **`priority`**: Handling priority (CRITICAL, HIGH, MEDIUM, LOW, BACKGROUND).
- **`correlation_id`**: A unique ID linking related events across multiple turns or agents.

### 2. Priority Handling
The bus uses a **Thread Pool Executor** to process events asynchronously. High-priority events (like system errors or critical battery alerts) are prioritized in the dispatch queue.

### 3. Event Persistence & Replay
All events are automatically persisted to `logs/event_history.jsonl`. This enables:
- **Traceability**: Track exactly what happened during a multi-step operation.
- **Debugging**: Inspect the flow of events leading up to a failure.
- **Replay**: Programmatically retrieve and analyze past event chains via `correlation_id`.

---

## 📡 Event Types

### System Events
- `SystemStarted`, `SystemShutdown`
- `AgentCrashed`, `AgentRecovered`
- `BatteryLow`, `NetworkChanged`

### Workflow & User Events
- `UserCommandReceived`: Triggered when you speak or type a command.
- `WorkflowChanged`: Triggered when J.A.R.V.I.S. detects a shift in focus (e.g., "coding" to "gaming").
- `TaskInterrupted`, `TaskResumed`: Triggered by the task stack manager.

### Perception & Action Events
- `ScreenCaptured`, `OCRCompleted`: Published by the Vision Agent.
- `AppOpened`, `FileOpened`: Published by the Action Agent.
- `ActionFailed`: Published when a command cannot be executed.

---

## 🛠️ Usage for Developers

### Publishing an Event
From any agent:
```python
self.publish_event(
    event_type="FileOpened",
    payload={"path": "C:/docs/report.pdf"},
    priority="MEDIUM",
    correlation_id=self.current_cid
)
```

### Subscribing to an Event
```python
bus.subscribe("WorkflowChanged", self.on_workflow_change)

def on_workflow_change(event: Event):
    new_workflow = event.payload.get("workflow")
    # Execute logic...
```

---

## ✅ Benefits

- **Decoupling**: Agents don't need to know about each other's internal methods.
- **Fault Tolerance**: A crash in one subscriber doesn't block the rest of the system.
- **Scalability**: New agents can be added by simply subscribing to existing events.
- **Observability**: Every interaction is logged and traceable via Correlation IDs.

---

**See Also:**
- [Multi-Agent Architecture](../MULTI_AGENT_ARCHITECTURE.md) — System design
- [Conversational Continuity](CONVERSATIONAL_CONTINUITY.md) — Dialogue state
- [Proactive Intelligence](PROACTIVE_INTELLIGENCE.md) — Event-driven suggestions
