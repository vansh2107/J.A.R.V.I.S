# Task Reminder System

JARVIS lets you schedule tasks for a specific date, announces them automatically during the daily briefing, and lets you mark them done conversationally. Incomplete tasks roll over automatically — nothing is ever lost.

---

## User Flow

### Creating Tasks

```
> set tasks for tomorrow
JARVIS: Alright Boss. Enter tasks one by one. Say "done" when finished.
  Task 1 > work on remonk reminder
  ✓ Added: work on remonk reminder
  Task 2 > practice maths
  ✓ Added: practice maths
  Task 3 > solve data analytics questions
  ✓ Added: solve data analytics questions
  Task 4 > done
JARVIS: Done Boss. 3 tasks scheduled for tomorrow. I will remind you tomorrow.
```

Also works with:
```
> set tasks for today
> set tasks for 09-05-2026
> set task for tomorrow        (singular also works)
> add tasks for tomorrow
```

---

### Day-Start Announcement

After the daily briefing, JARVIS automatically announces pending tasks:

```
JARVIS: Boss, you have 3 pending tasks today:
  1. work on remonk reminder
  2. practice maths
  3. solve data analytics questions
```

Overdue tasks (from previous days) are marked:

```
JARVIS: Boss, you have 4 pending tasks today:
  1. [overdue] finish project report
  2. work on remonk reminder
  3. practice maths
  4. solve data analytics questions
```

If there are no pending tasks, JARVIS stays silent.

---

### Viewing Tasks Manually

```
> show tasks
> list tasks
> my tasks
> pending tasks
```

---

### Completing a Task

```
> task 1 is done
JARVIS: So Boss, "work on remonk reminder" is done, right?
        Should I remove it from task reminders?

> yes
JARVIS: Task deleted successfully, Boss.
```

Also works with:
```
> task-1 is done
> task 2 done
> mark task 3 done
```

To cancel the deletion:
```
> no
JARVIS: Alright, task kept, Boss.
```

---

## Date Formats

| Input | Resolves to |
|-------|-------------|
| `today` | Today's logical date |
| `tomorrow` | Tomorrow's date |
| `09-05-2026` | 9 May 2026 (DD-MM-YYYY) |

All dates are stored internally as `YYYY-MM-DD`. No external date libraries — uses `datetime` only.

---

## Rollover Logic

Incomplete tasks are **never lost**. When fetching pending tasks, JARVIS includes all tasks where:

```
task["date"] <= today  AND  task["completed"] == false
```

This means a task scheduled for 08-05-2026 that was not completed will still appear on 09-05-2026, 10-05-2026, and every day after — until it is marked done.

No duplication. No separate rollover job. No background thread needed.

---

## Data Structure

Tasks are stored in `memory.json` under the `"tasks"` key:

```json
"tasks": [
  {
    "id": 1,
    "text": "practice maths",
    "date": "2026-05-08",
    "completed": false,
    "created_at": "2026-05-07 22:41:11"
  },
  {
    "id": 2,
    "text": "work on remonk reminder",
    "date": "2026-05-08",
    "completed": true,
    "created_at": "2026-05-07 22:41:11"
  }
]
```

Completed tasks remain in the list (for history). Only `completed: false` tasks are announced.

---

## 🤖 Multi-Agent Integration

The Task Reminder system is now integrated into the Multi-Agent Architecture.

- **MemoryAgent**: Manages the storage and retrieval of tasks in `memory.json`.
- **WorkflowAgent**: Can trigger task entries as part of larger routines.
- **ContextAgent**: Determines the logical "today" date for rollover logic.

---

## Storage & Implementation

- **Logic**: `TaskReminder` class (legacy) and `agents/memory_agent.py`
- **Data**: `memory.json` (Project root)

---

**See also:**
- [Daily Briefing](DAILY_BRIEFING.md) — Where task announcement is triggered
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Logical day boundary used for rollover
- [Architecture](ARCHITECTURE.md) — Full system component map
