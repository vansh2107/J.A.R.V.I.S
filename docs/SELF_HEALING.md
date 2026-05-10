# Self-Healing Infrastructure

JARVIS continuously monitors its own background services, detects failures, and recovers automatically — without restarting the whole system or requiring manual intervention.

---

## Overview

The self-healing system lives in `core/self_healing.py` and starts automatically during `JarvisEngine.__init__`. It owns four subsystems:

| Subsystem | Role |
|---|---|
| **Watchdog** | Monitors daemon threads every 5 s, restarts dead ones |
| **RetryExecutor** | Exponential-backoff retry for any callable |
| **StateSnapshot** | Persists arbitrary state to `logs/snapshots.json` |
| **ResourceGuard** | Monitors CPU/RAM, triggers safe mode when strained |

---

## Watchdog

Every major background service is registered with the watchdog via a `ServiceDescriptor`:

```python
ServiceDescriptor(
    name="ContextEngine",
    thread_factory=lambda: threading.Thread(target=_ce._engine._loop, daemon=True),
    health_check=lambda: context_engine.get_context() is not None,
    restart_delay=2.0,
    max_restarts=5,
    restart_window=300.0,   # 5-minute window
)
```

The watchdog checks every 5 seconds whether each registered thread is alive. If a thread dies, it calls `thread_factory()` to create a fresh one and starts it.

### Services monitored

- `ContextEngine` — world model polling loop
- `ProactiveIntelligence` — attention-aware alert scheduler
- `WhatsAppMonitor` — notification listener
- `YouTubeWatcher` — subscription feed poller

### Heartbeat

Each service calls `self_healing.heartbeat("ServiceName")` on every iteration of its loop. This resets the consecutive-failure counter and marks the service healthy.

---

## Recovery Levels

Recovery escalates based on how many times a service has been restarted within the `restart_window`:

| Restarts | Level | Behaviour |
|---|---|---|
| 0–1 | `SILENT` | Restart silently, no notification |
| 2 | `LOG_WARNING` | Log warning + restart |
| 3 | `NOTIFY_USER` | Tell user + restart |
| 4 | `SAFE_MODE` | Activate safe mode + restart |
| 5+ | `CRITICAL` | Stop restarting, notify user, publish `AgentUnresponsive` |

Example user notification at level 3:
```
JARVIS: I had to restart the WhatsAppMonitor service, Boss. Everything should be fine.
```

---

## Safe Mode

Safe mode activates when:
- A service reaches recovery level 4, **or**
- `ResourceGuard` detects degraded resources for 2+ consecutive checks

In safe mode:
- `ProactiveIntelligence` polling slows from 10 s → 30 s
- User is notified once: *"System resources are strained. Reducing background activity, Boss."*
- Safe mode exits automatically when resources recover

---

## ResourceGuard

Polls every 30 seconds. Thresholds:

| Metric | Threshold | Behaviour |
|---|---|---|
| CPU | > 85% for 3 consecutive checks | Degraded |
| RAM | > 88% | Degraded immediately |

When degraded for 2+ consecutive checks → safe mode activates.
When resources recover → safe mode deactivates, user notified.

Events published: `ResourceWarning`, `SafeModeActivated`, `SystemDegraded`.

---

## RetryExecutor

Wrap any unreliable call with automatic retry:

```python
from core.self_healing import execute_with_retry

success, result, attempts = execute_with_retry(
    some_api_call,
    arg1, arg2,
    label="weather fetch",
    max_retries=3,
    base_delay=1.0,
    max_delay=30.0,
)
```

Backoff schedule: 1 s → 2 s → 4 s → … capped at `max_delay`.

---

## StateSnapshot

Save and restore arbitrary state across crashes:

```python
from core.self_healing import healing_engine

# Save
healing_engine.snapshot.save("workflow_state", {
    "active_app": "vscode",
    "last_file": "jarvis.py",
})

# Restore after crash
state = healing_engine.snapshot.load("workflow_state")
```

Stored in `logs/snapshots.json`. Keeps the last 50 entries. Writes are atomic (write-then-rename).

---

## Events

| Event | Priority | When |
|---|---|---|
| `RecoveryStarted` | HIGH | Watchdog begins restart attempt |
| `RecoverySucceeded` | MEDIUM | Service restarted successfully |
| `RecoveryFailed` | HIGH | Restart failed or max restarts exceeded |
| `AgentUnresponsive` | CRITICAL | Service gave up after max restarts |
| `ResourceWarning` | HIGH | CPU or RAM above threshold |
| `SafeModeActivated` | HIGH | Safe mode entered |
| `SystemDegraded` | HIGH | System entered degraded state |

---

## Status Command

```
> system health
> diagnostics
> service status
```

Output example:
```
System: NORMAL
CPU: 34.2%  RAM: 61.0%
ContextEngine: HEALTHY (restarts: 0)
ProactiveIntelligence: HEALTHY (restarts: 0)
WhatsAppMonitor: HEALTHY (restarts: 1)
YouTubeWatcher: HEALTHY (restarts: 0)
```

---

## Implementation

| File | Role |
|---|---|
| `core/self_healing.py` | All subsystems + singleton `healing_engine` |
| `modules/context_engine.py` | Calls `self_healing.heartbeat("ContextEngine")` each poll |
| `modules/proactive_intelligence.py` | Calls `self_healing.heartbeat("ProactiveIntelligence")` each tick |
| `jarvis.py` | Starts `self_healing.start(self)` in `JarvisEngine.__init__` |
