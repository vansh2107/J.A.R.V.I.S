# Dialogue Stack Management

This document details the technical implementation of the task stack and interruption recovery system in J.A.R.V.I.S.

---

## 🏗️ The Stack Model

J.A.R.V.I.S. uses a **LIFO (Last-In, First-Out)** stack to manage conversational intents. This allows the user to nest commands and return to previous contexts naturally.

### Stack States
- **Active**: The task at the top of the stack being executed or discussed.
- **Paused**: Tasks lower in the stack that are waiting for the current task to complete.
- **Completed**: Tasks that have been popped from the stack.

---

## 🔄 Interruption Flow

When a user provides a new input while a task is already active:

1.  **Detection**: The `Orchestrator` checks if the input is an interruption (explicit like "wait" or implicit like a new command).
2.  **Suspension**: The current `TaskContext` is marked as `paused`.
3.  **Push**: The new intent is analyzed and pushed onto the stack.
4.  **Execution**: The new task executes.
5.  **Recovery**: Once the new task is finished (or if the user says "resume"), the stack is popped.
6.  **Restoration**: The previously paused task is marked as `active`, and J.A.R.V.I.S. prompts the user to continue.

---

## 🛠️ Implementation Details

### `TaskContext` Object
```python
@dataclass
class TaskContext:
    intent: str
    entities: Dict[str, Any]
    status: str = "active"  # active, paused, completed
    step: int = 0
    data: Dict[str, Any] = field(default_factory=dict)
```

### Stack Operations in `Orchestrator`
```python
# Handle Interruption
if user_input in ["wait", "pause"]:
    active_task = dialogue_state.get_active_task()
    active_task.status = "paused"

# Handle Completion
dialogue_state.pop_task()
if dialogue_state.get_active_task():
    # Resume logic
```

---

## 📡 Events

The stack management system emits events via the `EventBus`:
- `IntentStarted`: `{"intent": "compose_email"}`
- `TaskInterrupted`: `{"task": "compose_email"}`
- `TaskResumed`: `{"task": "compose_email"}`

---

## 💡 Best Practices

- **Avoid Deep Stacks**: While the system supports infinite nesting, the LLM context and user memory are limited. J.A.R.V.I.S. is optimized for 2-3 levels of nesting.
- **Confidence Gating**: Tasks are only pushed to the stack if the `ReasoningAgent` returns a confidence score > 0.3.
- **Automatic Cleanup**: Stale tasks (older than 1 hour) are automatically cleared from the stack to prevent "ghost" resumptions.

---

**See Also:**
- [Conversational Continuity](CONVERSATIONAL_CONTINUITY.md) — Feature guide
- [Multi-Agent Architecture](../MULTI_AGENT_ARCHITECTURE.md) — System design
- [Event Bus](EVENT_BUS.md) — Communication layer
