# Operational Awareness Architecture

J.A.R.V.I.S. now features an Operational Awareness layer that allows the assistant to continuously understand, track, and communicate its own actions, system health, and execution progress.

---

## 🏗️ Architecture

The system is coordinated by the **OperationalManager** (`core/operational.py`), which maintains the real-time operational state of the entire assistant.

### 1. Execution Tracing (Full-Stack)
Every user command is assigned a unique `correlation_id`. The system tracks the complete lifecycle of a request:
- **Requested**: User input received.
- **Planned**: Intent identified and action sequence generated.
- **Executing**: Individual agents (Vision, Action, Memory) performing specific steps.
- **Completed/Failed**: Final outcome reached.

This enables J.A.R.V.I.S. to answer: *"What are you doing right now?"* or *"Why did that fail?"*

### 2. Agent Heartbeats & Health
Every specialized agent now has a self-monitoring pulse:
- **Heartbeat**: Agents report their status (`online`, `degraded`) every 15 seconds.
- **Latency Tracking**: Real-time measurement of agent response times.
- **System Metrics**: Monitoring of CPU and RAM usage to prevent system strain during complex automations.

### 3. Failure Analysis & Transparency
When an action fails, the **Failure Analysis Engine** identifies the root cause and communicates it intelligently:
- **Local Fallbacks**: If an app isn't found locally, J.A.R.V.I.S. explains the fallback to browser search.
- **Permission Awareness**: Clear communication when system-level permissions block an operation.
- **Recovery Logic**: Automatic retry of transient failures (e.g., network timeout) with transparent user updates.

---

## 🗣️ Operational Communication

J.A.R.V.I.S. now provides concise, intelligent feedback on its operational state:

| Situation | Operational Communication |
|-----------|---------------------------|
| **Starting Task** | "Initiating workflow restoration, Boss." |
| **Executing Step** | "Opening VS Code. Switching to project directory." |
| **Transient Error** | "Vision system is lagging. Retrying the element detection." |
| **System Strain** | "System resources are high. I'll execute these tasks sequentially." |
| **Completion** | "Environment restored. 3 research tabs opened, 1 project focused." |

---

## 📡 Operational Events

The system uses the following high-priority events on the **Event Bus**:
- `AgentHeartbeat`: Periodic health and latency report.
- `ActionStarted` / `ActionCompleted`: Lifecycle tracking for individual execution steps.
- `ActionFailed`: Detailed failure context for analysis and recovery.
- `SystemStateChanged`: Global health transitions (e.g., entering "Strained" mode).

---

## ✅ Benefits

- **Predictability**: You always know exactly what J.A.R.V.I.S. is thinking and doing.
- **Self-Healing**: Automatic detection and reporting of degraded agents.
- **Observability**: Detailed execution logs for debugging complex multi-agent workflows.

---

**See Also:**
- [Event Bus](EVENT_BUS.md) — Underlying communication layer
- [Central Orchestrator](../core/orchestrator.py) — Coordination logic
- [System Integration](SYSTEM_INTEGRATION.md) — Operational control layer
