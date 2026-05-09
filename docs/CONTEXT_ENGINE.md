# Context Engine — World Model / Context Awareness

Real-time background service that gives J.A.R.V.I.S a continuous understanding of your digital environment, active workflow, media state, and system health.

---

## What It Does

JARVIS no longer just executes commands — it understands what you are doing.

The Context Engine runs silently in the background and answers:

- What app is active right now?
- What is the user working on?
- Is music playing? What song?
- Is the user idle?
- What workflow is the user in — coding, gaming, studying, watching?
- Is the battery low?
- Has the user been coding for 3 hours straight?

---

## Vague Command Resolution

The engine resolves natural, context-aware commands automatically.

| You say | JARVIS resolves to |
|---|---|
| `pause this` | `pause` (if media is playing) |
| `resume music` | `resume` |
| `open what I was working on` | `open vscode` (if workflow = coding) |
| `continue my coding session` | `open vscode` |
| `mute notifications` | `mute` |
| `reply to him` | `reply to <last contact>` |

---

## Workflow Detection

JARVIS infers your current activity from the active app, window title, and browser tab.

| Workflow | Detected from |
|---|---|
| `coding` | VS Code, Kiro, terminal, GitHub, localhost, Python/JS files |
| `designing` | Figma, Canva, Photoshop, Blender |
| `writing` | Word, Notion, Obsidian, Notepad |
| `data work` | Excel, Jupyter, Tableau, pandas |
| `meeting` | Zoom, Google Meet, Teams, Discord calls |
| `watching` | YouTube, Netflix, Hotstar, VLC |
| `listening` | Spotify, music playing in browser |
| `gaming` | Steam, Valorant, Minecraft, any game process |
| `studying` | Udemy, Coursera, Khan Academy, lecture tabs |
| `browsing social` | Instagram, Twitter, Reddit, Snapchat |
| `email` | Gmail, Outlook |
| `messaging` | WhatsApp, Telegram |

Confidence score increases as the same workflow is detected consistently.

---

## Media Intelligence

Reads live media state from Windows SMTC (System Media Transport Controls).

Works with: **Spotify**, **YouTube** (Chrome/Brave/Edge), **VLC**, and any Windows media app.

Tracks:
- Is media playing / paused / stopped?
- Current track title and artist
- Source application

---

## System Monitoring

Tracks in real time:
- CPU usage
- RAM usage
- Battery level and charging state
- Network activity

---

## Proactive Alerts

JARVIS speaks up when something needs your attention. All alerts have cooldowns to avoid being annoying.

| Alert | Trigger | Cooldown |
|---|---|---|
| Battery low | Battery ≤ 20%, not charging | 5 min |
| Battery critical | Battery ≤ 10%, not charging | 1 min |
| User idle | No input for 2+ minutes | 3 min |
| Coding streak | 3+ hours of continuous coding | 10 min |
| Distraction | 5+ workflow switches in 60 seconds | 2 min |

---

## Event Bus

All modules communicate through events — no direct coupling.

| Event | Fired when |
|---|---|
| `AppChanged` | Foreground app switches |
| `BrowserTabChanged` | Active browser tab changes |
| `MediaStarted` | Media begins playing |
| `MediaPaused` | Media is paused |
| `MediaStopped` | Media session ends |
| `WorkflowChanged` | Inferred workflow changes |
| `UserIdle` | User goes idle |
| `UserActive` | User returns from idle |
| `BatteryLow` | Battery drops below 20% |
| `BatteryCritical` | Battery drops below 10% |
| `CodingStreak` | 3+ hours of coding detected |
| `DistractionAlert` | Too many app switches |

Subscribe to any event from any module:
```python
import context_engine
context_engine.bus.subscribe("MediaStarted", my_callback)
```

---

## Session Memory

The engine maintains a rolling short-term memory of:
- Recent actions (last 40)
- Recent commands (last 20)
- Workflow log (last 4 minutes at 2s poll)
- App switch history (last 30)

This enables future recall:
```
> continue where I left off
> open what I was working on
```

---

## Configuration

Set in `.env`:

```bash
CONTEXT_POLL_INTERVAL=2.0    # seconds between polls (default: 2.0)
CONTEXT_IDLE_THRESHOLD=120   # seconds before idle (default: 120)
```

---

## 🤖 Multi-Agent Integration

The Context Engine is now managed by the **ContextAgent**.

- **ContextAgent**: Continuously monitors the system state and updates the global context.
- **EventBus**: All context updates are published to the shared bus in `core/event_bus.py`.
- **VisionAgent**: Provides visual context (workflow detection via screen analysis).

---

## Storage & Implementation

- **Logic**: `context_engine.py` (legacy integration) and `agents/context_agent.py`
- **Bus**: `core/event_bus.py`
- **Agent**: `agents/context_agent.py`

---

## Configuration

Settings are managed via the `.env` file and the `ContextAgent` initialization.

---

**See also:**
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — daily start/end, sleep analysis
- [Media Controls](MEDIA_CONTROLS.md) — play, pause, next, previous
- [Vision System](VISION_SYSTEM.md) — real-time desktop awareness

