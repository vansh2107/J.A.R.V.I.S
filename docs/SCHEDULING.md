# Scheduling System

Schedule JARVIS commands to run automatically using Windows Task Scheduler. Flexible natural language format — task, day, and time can be in any order!

---

## Overview

JARVIS integrates with **Windows Task Scheduler** (`schtasks`) to run commands at specific times. JARVIS doesn't need to stay running — Windows executes tasks automatically.

**Key Features:**
- ✅ Flexible word order (task, day, time in any sequence)
- ✅ Natural language parsing
- ✅ One-time, daily, weekly, or specific day scheduling
- ✅ Multiple time formats supported
- ✅ No need to keep JARVIS running

---

## Commands

| Command | Action |
|---------|--------|
| `schedule <cmd> <day> <time>` | Schedule task (flexible order) |
| `list scheduled` | Show all JARVIS tasks |
| `delete scheduled <name>` | Delete scheduled task |

---

## Flexible Scheduling Format

**All of these work identically:**

```bash
# Different word orders
> schedule youtube saturday at 12:15
> schedule youtube at saturday 12:15
> schedule youtube on saturday at 12:15
> schedule youtube saturday 12:15

# With everyday/daily
> schedule play lofi everyday at 21:00
> schedule play lofi at everyday 21:00
> schedule play lofi everyday 21:00

# With weekdays
> schedule open vscode weekdays at 9:00
> schedule open vscode at weekdays 9:00
> schedule open vscode weekdays 9:00

# With specific day
> schedule activate work mode monday at 8:30
> schedule activate work mode at monday 8:30
> schedule activate work mode monday 8:30
```

**The system extracts:**
1. **Task** — The command to execute
2. **Day** — When to run (optional)
3. **Time** — What time to run

**Order doesn't matter!** The parser understands intent, not syntax.

---

## Day Options

### Special Keywords

| Keyword | Days | Schedule Type |
|---------|------|---------------|
| `everyday` | Mon-Sun | Daily |
| `daily` | Mon-Sun | Daily |
| `every day` | Mon-Sun | Daily |
| `weekdays` | Mon-Fri | Weekly |
| `weekends` | Sat-Sun | Weekly |

### Specific Days

| Day | Abbreviation |
|-----|--------------|
| `monday` | `mon` |
| `tuesday` | `tue` |
| `wednesday` | `wed` |
| `thursday` | `thu` |
| `friday` | `fri` |
| `saturday` | `sat` |
| `sunday` | `sun` |

### No Day (One-Time)

If no day specified, task runs **once** at the specified time:

```bash
> schedule play music 21:00
JARVIS: Task scheduled — 'play music' will run at 21:00, Boss.
```

---

## Time Formats

**All formats supported:**

| Format | Example | Result |
|--------|---------|--------|
| 24-hour | `21:00` | 9:00 PM |
| 24-hour | `09:30` | 9:30 AM |
| 12-hour with space | `9:00 PM` | 9:00 PM |
| 12-hour no space | `9:00PM` | 9:00 PM |
| 12-hour short | `9 PM` | 9:00 PM |
| 12-hour lowercase | `9:30pm` | 9:30 PM |

**Examples:**
```bash
> schedule play lofi at 21:00
> schedule open vscode at 9:00 AM
> schedule activate work mode at 9 PM
> schedule play music at 9:30pm
```

---

## Examples

### Daily Tasks

```bash
> schedule play lofi everyday at 21:00
JARVIS: Scheduled daily at 21:00, Boss.

> schedule activate morning routine daily at 8:00
JARVIS: Scheduled daily at 08:00, Boss.
```

### Weekday Tasks

```bash
> schedule open vscode weekdays at 9:00
JARVIS: Scheduled for weekdays at 09:00, Boss.

> schedule activate work mode weekdays at 8:30
JARVIS: Scheduled for weekdays at 08:30, Boss.
```

### Weekend Tasks

```bash
> schedule play party music weekends at 20:00
JARVIS: Scheduled for weekends at 20:00, Boss.
```

### Specific Day Tasks

```bash
> schedule activate work mode monday at 8:30
JARVIS: Scheduled for MON at 08:30, Boss.

> schedule play jazz friday at 18:00
JARVIS: Scheduled for FRI at 18:00, Boss.
```

### One-Time Tasks

```bash
> schedule play music 21:00
JARVIS: Task scheduled — 'play music' will run at 21:00, Boss.
```

---

## Managing Scheduled Tasks

### List All Tasks

```bash
> list scheduled

JARVIS: Scheduled tasks:
        • JARVIS_play_lofi (Daily at 21:00)
        • JARVIS_open_vscode (Weekdays at 09:00)
        • JARVIS_activate_work_mode (Monday at 08:30)
```

### Delete Task

```bash
> delete scheduled play lofi

JARVIS: Deleted scheduled task 'JARVIS_play_lofi', Boss.
```

**Note:** Use the task name (first part of command), not the full task ID.

---

## How It Works

### Behind the Scenes

1. **Parse command** — Extract task, day, time (flexible order)
2. **Create Windows task** — Use `schtasks` command
3. **Set trigger** — Daily, weekly, or one-time
4. **Set action** — Run `python jarvis.py --run "<command>"`

### Execution Flow

```
Windows Task Scheduler (at trigger time)
    ↓
Runs: python jarvis.py --run "play lofi"
    ↓
JARVIS executes command in headless mode
    ↓
Task completes, JARVIS exits
```

**Key Point:** JARVIS doesn't need to be running. Windows handles everything.

---

## Advanced Features

### Flexible Parsing

The system uses **intent extraction**, not pattern matching:

```python
# Extracts time using regex
time_patterns = [
    r'\b(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)\b',  # 12:15 PM
    r'\b(\d{1,2}\s*(?:AM|PM|am|pm))\b',          # 9 PM
]

# Extracts day keywords (longest first)
special_days = ["everyday", "every day", "daily", "weekdays", "weekends"]

# Removes connectors
connectors = ['at', 'on', 'for', 'every', 'the']

# Remaining text = task command
```

**Result:** Order-independent, natural language scheduling.

---

### Task Naming

Tasks are named automatically:
- Prefix: `JARVIS_`
- Name: First 40 characters of command
- Spaces replaced with underscores

**Examples:**
- `play lofi` → `JARVIS_play_lofi`
- `activate work mode` → `JARVIS_activate_work_mode`
- `open vscode` → `JARVIS_open_vscode`

---

### Schedule Types

| Days | Schedule Type | schtasks Command |
|------|---------------|------------------|
| None | One-time | `/sc once` |
| everyday/daily | Daily | `/sc daily` |
| weekdays/weekends/specific | Weekly | `/sc weekly /d MON,TUE,...` |

---

## Use Cases

### 1. Morning Routine
```bash
> schedule activate morning routine weekdays at 8:00
```

**Result:** Automatic morning setup every weekday at 8 AM.

---

### 2. Evening Music
```bash
> schedule play lofi everyday at 21:00
```

**Result:** Relaxing music starts automatically at 9 PM daily.

---

### 3. Work Mode Setup
```bash
> schedule activate work mode weekdays at 9:00
```

**Result:** Work environment ready every weekday at 9 AM.

---

### 4. Weekend Reminder
```bash
> schedule play weekend playlist saturday at 10:00
```

**Result:** Weekend vibes every Saturday morning.

---

### 5. End of Day Shutdown
```bash
> schedule activate shutdown weekdays at 18:00
```

**Result:** Automatic cleanup every weekday at 6 PM.

---

## Integration with Routines

**Combine scheduling with routines** for powerful automation:

```bash
# Create routine
> set routine work mode
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > open vscode
  Step 4 > done

# Schedule routine
> schedule activate work mode weekdays at 9:00

# Result: Full work setup every weekday at 9 AM
```

---

## Troubleshooting

### Task not running?

**Check Windows Task Scheduler:**
1. Open Task Scheduler (search in Start Menu)
2. Look for tasks starting with `JARVIS_`
3. Check task status and last run time
4. View task history for errors

**Common issues:**
- Python not in PATH
- Script path incorrect
- Task disabled
- Trigger time in the past (for one-time tasks)

---

### Task runs but command fails?

**Check command syntax:**
```bash
# Test command manually first
> play lofi
JARVIS: Playing 'lofi', Boss.

# Then schedule it
> schedule play lofi everyday at 21:00
```

**Headless mode limitations:**
- No voice output (always silent)
- No terminal UI
- Logs to `logs.json`

---

### Can't delete task?

**Use exact task name:**
```bash
# Wrong
> delete scheduled JARVIS_play_lofi

# Right
> delete scheduled play lofi
```

**Or delete manually:**
1. Open Task Scheduler
2. Find task starting with `JARVIS_`
3. Right-click → Delete

---

## Best Practices

### 1. Test Commands First
```bash
# Test manually
> play lofi
JARVIS: Playing 'lofi', Boss.

# Then schedule
> schedule play lofi everyday at 21:00
```

### 2. Use Descriptive Names
✅ Good: `schedule play morning music daily at 8:00`  
❌ Bad: `schedule play music daily at 8:00`

### 3. Avoid Conflicts
Don't schedule overlapping tasks:
```bash
# Bad: Both at 9:00
> schedule open vscode weekdays at 9:00
> schedule open chrome weekdays at 9:00

# Good: Stagger times
> schedule open vscode weekdays at 9:00
> schedule open chrome weekdays at 9:05
```

### 4. Use Routines for Complex Tasks
```bash
# Instead of multiple schedules
> schedule open vscode weekdays at 9:00
> schedule play lofi weekdays at 9:01
> schedule open notion weekdays at 9:02

# Use one routine
> set routine work mode
  Step 1 > open vscode
  Step 2 > play lofi
  Step 3 > open notion
  Step 4 > done

> schedule activate work mode weekdays at 9:00
```

### 5. Check Logs
View `logs.json` to see scheduled task execution history.

---

## API Reference

### SchedulerEngine Methods

```python
# Schedule task
SchedulerEngine.schedule(
    task_name: str,
    time_str: str,
    command: str,
    days: Optional[str] = None,
    day_keyword: Optional[str] = None
) -> Tuple[bool, str]

# Delete task
SchedulerEngine.delete(task_name: str) -> Tuple[bool, str]

# List tasks
SchedulerEngine.list_tasks() -> List[str]

# Parse time
SchedulerEngine._parse_time(raw: str) -> Optional[str]

# Parse days
SchedulerEngine._parse_days(text: str) -> Tuple[Optional[str], Optional[str], str]

# Flexible parser (NEW)
SchedulerEngine._parse_schedule_flexible(text: str) -> Tuple[...]
```

---

## Configuration

### Python Path
Edit `jarvis.py` → `SchedulerEngine._python_path()`:
```python
@staticmethod
def _python_path() -> str:
    return sys.executable  # Current Python interpreter
```

### Script Path
Edit `jarvis.py` → `SchedulerEngine._script_path()`:
```python
@staticmethod
def _script_path() -> str:
    return os.path.abspath(__file__)  # This script
```

### Task Prefix
Edit `jarvis.py` → `SchedulerEngine.TASK_PREFIX`:
```python
TASK_PREFIX = "JARVIS_"  # All tasks start with this
```

---

## Windows Task Scheduler Integration

### View Tasks
1. Open Task Scheduler (Win + R → `taskschd.msc`)
2. Navigate to Task Scheduler Library
3. Look for tasks starting with `JARVIS_`

### Manual Task Creation
```bash
schtasks /create /tn "JARVIS_test" /tr "python jarvis.py --run \"play lofi\"" /sc daily /st 21:00
```

### Manual Task Deletion
```bash
schtasks /delete /tn "JARVIS_test" /f
```

---

**See also:**
- [Routines](ROUTINES.md) — Create command sequences to schedule
- [Media Controls](MEDIA_CONTROLS.md) — Commands you can schedule
- [Query Automation](QUERY_AUTOMATION_SYSTEM.md) — Queries work in scheduled tasks too
