# Routines System

Automate sequences of commands with named routines. Execute multiple actions with a single command.

---

## Overview

**Routines** are named sequences of JARVIS commands that execute automatically. Perfect for:
- Morning/evening workflows
- Work mode setup
- Gaming sessions
- Study environments
- Any repetitive task sequence

---

## Commands

| Command | Action |
|---------|--------|
| `set routine <name>` | Create new routine (interactive) |
| `activate <name>` | Execute saved routine |
| `list routines` | Show all routines |
| `delete routine <name>` | Delete routine |
| `remove "<text>" from routine <name>` | Remove step (fuzzy match) |
| `update "<old>" to "<new>" in routine <name>` | Update step |
| `add "<text>" to routine <name>` | Add new step |

---

## Creating Routines

### Interactive Creation

```
> set routine work mode

JARVIS: Creating routine 'Work Mode'. Enter commands (type 'done' to finish):

Step 1 > open brave
Step 2 > play lofi hip hop
Step 3 > open vscode
Step 4 > open notion
Step 5 > done

JARVIS: Routine 'Work Mode' created with 4 steps, Boss.
```

### What You Can Include

**Any JARVIS command:**
- Media: `play lofi`, `pause`, `next`
- Apps: `open vscode`, `close chrome`
- System: `mute jarvis`, `unmute jarvis`
- Queries: `weather in ahmedabad`
- Other routines: `activate morning routine` (⚠️ recursive calls blocked)

**Delays between steps:**
- Automatic 1-second delay between steps
- Prevents race conditions
- Ensures apps load before next command

---

## Executing Routines

### Simple Activation

```
> activate work mode

JARVIS: Activating routine 'Work Mode', Boss.
        [Executing 4 steps...]
        Opening Brave, Boss.
        Playing 'lofi hip hop', Boss.
        Opening VS Code, Boss.
        Opening Notion, Boss.
        Routine 'Work Mode' completed, Boss.
```

### Error Handling

**Failed steps are skipped:**
```
> activate work mode

Step 1: open brave          ✅ Success
Step 2: play lofi           ✅ Success
Step 3: open nonexistent    ❌ Failed (app not found)
Step 4: open vscode         ✅ Success (continues anyway)

JARVIS: Routine completed with 1 failed step.
```

---

## Managing Routines

### List All Routines

```
> list routines

JARVIS: Available routines:
        • Work Mode (4 steps)
        • Morning Routine (3 steps)
        • Gaming Session (5 steps)
```

### Delete Routine

```
> delete routine work mode

JARVIS: Routine 'Work Mode' deleted, Boss.
```

---

## Editing Routines

### Remove Step (Fuzzy Match)

**Fuzzy matching** finds steps even with partial text (40% similarity threshold).

```
> remove "lofi" from routine work mode

JARVIS: Removed step 'play lofi hip hop' from Work Mode, Boss.
```

**How fuzzy matching works:**
- `"lofi"` matches `"play lofi hip hop"` (contains substring)
- `"vscod"` matches `"open vscode"` (typo tolerance)
- `"brave browser"` matches `"open brave"` (partial match)

### Update Step

```
> update "brave" to "chrome" in routine work mode

JARVIS: Updated step to 'open chrome' in Work Mode, Boss.
```

**Fuzzy matching applies:**
- Finds step containing "brave"
- Replaces with new command
- Preserves routine order

### Add Step

```
> add "open discord" to routine work mode

JARVIS: Added new step 'open discord' to Work Mode, Boss.
```

**New step added at the end** of routine.

---

## Example Routines

### Work Mode
```
1. open brave
2. play lofi hip hop
3. open vscode
4. open notion
5. open slack
```

### Morning Routine
```
1. weather in ahmedabad
2. open gmail
3. open calendar
4. play morning playlist
```

### Gaming Session
```
1. close all browsers
2. open discord
3. open steam
4. mute jarvis
```

### Study Mode
```
1. close youtube
2. close instagram
3. open notion
4. play study music
5. open pomodoro timer
```

### Evening Shutdown
```
1. close vscode
2. close slack
3. close notion
4. play relaxing music
```

---

## Advanced Features

### Recursive Protection

**Routines cannot call themselves** (directly or indirectly):

```
> set routine loop test
  Step 1 > activate loop test
  Step 2 > done

> activate loop test

JARVIS: ❌ Recursive routine call blocked: 'loop test'
```

**Why?** Prevents infinite loops that would freeze JARVIS.

---

### Failed Step Handling

**Routines continue even if steps fail:**

```
Routine: work mode
  Step 1: open brave          ✅ Success
  Step 2: open nonexistent    ❌ Failed
  Step 3: play lofi           ✅ Success (continues)
  Step 4: open vscode         ✅ Success
```

**Benefits:**
- Robust execution
- Partial success better than total failure
- See which steps failed in logs

---

### Memory Integration

**Routines use JARVIS memory:**
- Last browser preference
- Last music platform
- Last app opened

**Example:**
```
Routine step: "play lofi"
JARVIS remembers: last_platform = "spotify"
Result: Plays on Spotify automatically
```

---

## Storage

### File: `routines.json`

```json
{
  "work mode": {
    "steps": [
      "open brave",
      "play lofi hip hop",
      "open vscode",
      "open notion"
    ]
  },
  "morning routine": {
    "steps": [
      "weather in ahmedabad",
      "open gmail",
      "open calendar"
    ]
  }
}
```

**Location:** Project root directory  
**Format:** JSON  
**Persistence:** Saved after every change  
**Backup:** Recommended (copy `routines.json`)

---

## Use Cases

### 1. Developer Workflow
```
Routine: dev setup
  • open vscode
  • open brave
  • open github
  • open stackoverflow
  • play coding music
```

### 2. Content Creation
```
Routine: content mode
  • open obs
  • open discord
  • open spotify
  • open notion
  • mute jarvis
```

### 3. Focus Mode
```
Routine: deep work
  • close youtube
  • close instagram
  • close twitter
  • play focus music
  • open notion
```

### 4. Meeting Prep
```
Routine: meeting ready
  • open zoom
  • open calendar
  • open notion
  • pause music
```

### 5. End of Day
```
Routine: shutdown
  • close slack
  • close vscode
  • close all browsers
  • goodnight jarvis
```

---

## Integration with Other Features

### With Scheduling
```
> schedule activate work mode weekdays at 9:00
> schedule activate shutdown weekdays at 18:00
```

**Result:** Automatic work mode setup every morning, shutdown every evening.

### With Voice
```
> voice
[Speak] "activate work mode"
JARVIS: Activating routine 'Work Mode', Boss.
```

### With Query Automation
```
Routine step: "bengal elections 2026"
Result: Opens Google News + YouTube automatically
```

---

## Best Practices

### 1. Keep Routines Focused
✅ Good: "work mode" (4-5 related steps)  
❌ Bad: "everything" (20 unrelated steps)

### 2. Use Descriptive Names
✅ Good: "morning routine", "gaming session"  
❌ Bad: "routine1", "test"

### 3. Test Before Scheduling
```
> set routine work mode
> activate work mode          # Test manually first
> schedule activate work mode weekdays at 9:00
```

### 4. Handle Failures Gracefully
- Don't depend on previous steps succeeding
- Use independent commands when possible

### 5. Add Delays for Heavy Apps
```
Step 1: open vscode
Step 2: [wait for vscode to load]
Step 3: open terminal in vscode
```

**Note:** JARVIS adds 1s delay automatically between steps.

---

## Troubleshooting

### Routine not found?
```
> activate work mode
JARVIS: ❌ No routine named 'Work Mode' found, Boss.
```

**Solution:** Check exact name with `list routines`

### Step failing?
```
> activate work mode
Step 2: open nonexistent    ❌ Failed
```

**Solution:** Test command individually, fix, then update routine

### Fuzzy match not working?
```
> remove "xyz" from routine work mode
JARVIS: ❌ No matching step found
```

**Solution:** Use more specific text (40% similarity required)

### Routine too slow?
**Cause:** 1s delay between steps  
**Solution:** Acceptable for most use cases (prevents race conditions)

---

## API Reference

### RoutineEngine Methods

```python
# Create routine
RoutineEngine.create(name: str, steps: List[str]) -> bool

# Execute routine
RoutineEngine.execute(name: str, engine, memory) -> bool

# List routines
RoutineEngine.list_routines() -> List[str]

# Delete routine
RoutineEngine.delete(name: str) -> Tuple[bool, str]

# Remove step
RoutineEngine.remove_step_by_text(name: str, text: str) -> Tuple[bool, str]

# Update step
RoutineEngine.update_step_by_text(name: str, old: str, new: str) -> Tuple[bool, str]

# Add step
RoutineEngine.add_step_by_text(name: str, step: str) -> Tuple[bool, str]
```

---

## Configuration

### Fuzzy Match Threshold
Edit `jarvis.py` → `RoutineEngine`:
```python
FUZZY_THRESHOLD = 40  # 40% similarity required
```

### Step Delay
Edit `jarvis.py` → `RoutineEngine.execute()`:
```python
time.sleep(1)  # Delay between steps (seconds)
```

---

**See also:**
- [Scheduling](SCHEDULING.md) — Schedule routines to run automatically
- [Media Controls](MEDIA_CONTROLS.md) — Commands you can use in routines
- [Query Automation](QUERY_AUTOMATION_SYSTEM.md) — Queries work in routines too
