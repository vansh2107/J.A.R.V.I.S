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

## Architecture Integration

The task reminder system is a minimal extension of the existing JARVIS architecture:

| Component | Role |
|-----------|------|
| `JarvisMemory.tasks` | Persistent storage via existing `memory.json` |
| `JarvisMemory.save_memory()` | Reused for all task persistence |
| `TaskReminder` class | All task logic (add, get pending, complete, delete) |
| `BehaviorTracker.get_today_date()` | Logical date (respects midnight boundary) |
| `run_briefing()` | Calls `TaskReminder.announce_pending_tasks()` after briefing |
| `JarvisEngine.handle_command()` | Handles `set tasks`, `show tasks`, `task N is done` |
| `JarvisEngine._pending_task_delete` | Confirmation state (same pattern as WhatsApp reply) |
| `live_input()` | Reused for interactive task entry (same as routine creation) |
| `jarvis_say()` | All output goes through the standard voice+print pipeline |

**Nothing new was created for persistence, scheduling, or confirmation flow.** All existing systems are reused.

---

## Command Reference

| Command | Action |
|---------|--------|
| `set tasks for tomorrow` | Enter tasks interactively for tomorrow |
| `set tasks for today` | Enter tasks for today |
| `set tasks for DD-MM-YYYY` | Enter tasks for a specific date |
| `show tasks` / `list tasks` / `my tasks` | Show all pending tasks |
| `task N is done` | Mark task N as done (asks for confirmation) |
| `task-N is done` | Same, hyphen format |
| `mark task N done` | Same, alternate phrasing |
| `yes` (after confirmation) | Confirm task deletion |
| `no` (after confirmation) | Cancel, keep the task |

---

## Failure Handling

| Situation | Response |
|-----------|----------|
| Invalid date format | "Invalid date format, Boss. Try: set tasks for tomorrow, today, or DD-MM-YYYY." |
| No tasks entered (just "done") | "No tasks recorded, Boss." |
| Invalid task index | "I couldn't find that task, Boss." |
| No pending tasks on `show tasks` | "No pending tasks for today, Boss." |
| No pending tasks at briefing | Silent — no announcement |

---

## Sorting

Pending tasks are sorted:
1. **Oldest date first** — overdue tasks appear before today's tasks
2. **By ID within the same date** — preserves creation order

---

## Relationship to Other Systems

- **Daily Briefing** — Task announcement runs immediately after `daily_briefing()` in `run_briefing()`
- **Memory System** — Tasks live in `memory.json`, saved via `save_memory()`
- **Behavior Tracking** — Uses `BehaviorTracker.get_today_date()` for the logical day boundary
- **Routine Engine** — Task entry uses the same `live_input()` interactive loop pattern

---

**See also:**
- [Daily Briefing](DAILY_BRIEFING.md) — Where task announcement is triggered
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Logical day boundary used for rollover
- [Architecture](ARCHITECTURE.md) — Full system component map
