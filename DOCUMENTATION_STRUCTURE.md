# Documentation Structure

Complete overview of J.A.R.V.I.S documentation organization.

---

## 📁 File Structure

```
J.A.R.V.I.S/
├── README.md                    # Feature overview & quick start
├── jarvis.py                    # Primary production entry point
├── jarvis_hud.py                # Persistent HUD widget
├── run_jarvis.bat               # Windows launcher
├── DOCUMENTATION_STRUCTURE.md  # This file
│
├── core/                        # Intelligence layer
│   ├── ambient.py               # Presence & focus awareness
│   ├── dialogue_state.py        # Conversation history & task stack
│   ├── ecosystem_events.py      # Event bus topics and structures
│   ├── emotional.py             # Frustration & urgency detection
│   ├── event_bus.py             # Pub/sub event bus
│   ├── operational.py           # Execution tracing & health monitoring
│   ├── personality.py           # Adaptive tone & verbosity
│   ├── self_healing.py          # Watchdog, retry, resource guard
│   ├── startup_guard.py         # Boot-time speech deferral
│   ├── startup_orchestrator.py  # 13-stage sequential boot pipeline
│   └── system_integration.py   # Window, process, file, IDE control
│
├── presence/                    # Real-time state resolution
├── operational_memory/          # Long-term habit and routine learning
├── automation/                  # Proactive execution planning
├── health/                      # Subsystem heartbeat and self-healing
├── dashboard/                   # Realtime Web UI & HUD
│
├── Modules/                     # Feature modules
│   ├── action_context.py        # Short-term action memory
│   ├── ai.py                    # Intent routing & chat
│   ├── behavior.py              # Habit analysis & recommendations
│   ├── colors.py                # Terminal color constants
│   ├── context_engine.py        # Real-time world model
│   ├── executor.py              # Command execution
│   ├── launcher.py              # Intent-classified app/file/URL opener
│   ├── media.py                 # Media playback control
│   ├── parser.py                # Command parsing
│   ├── persistent_memory.py     # Long-term memory persistence
│   ├── proactive_intelligence.py # Proactive alert logic
│   ├── routine.py               # Sequence engine
│   ├── RSSextractor.py          # YouTube RSS channel ID tool
│   ├── search.py                # Search wrappers
│   ├── system.py                # OS operations
│   ├── voice_input.py           # STT engine
│   ├── whatsapp.py              # Messaging
│   └── whatsapp_listener.py     # Background notification listener
│
├── VISION/                      # Vision System (Desktop Awareness)
│   ├── __init__.py
│   ├── accessibility.py         # UI Automation integration
│   ├── actions.py               # Screen actions (click, type)
│   ├── agent.py                 # Vision agent coordinator
│   ├── ai_brain.py              # Groq vision model integration
│   ├── config.py                # Vision configuration
│   ├── context.py               # Visual context analyzer
│   ├── memory.py                # Screenshot memory system
│   ├── monitor.py               # Background screen monitor
│   ├── ocr.py                   # OCR engine
│   └── screen.py                # Screen capture service
│
├── FRIDAY/                      # Mobile Subsystem
│   └── friday_core/
│       ├── __init__.py
│       ├── agent.py             # Top-level interface (used by jarvis.py)
│       ├── command_router.py    # NL → structured action mapping
│       ├── config.py            # FRIDAY configuration
│       ├── device_registry.py   # Connected device tracking
│       ├── notification_store.py # Phone notification cache
│       ├── protocol.py          # JSON message schema
│       ├── telemetry_store.py   # Battery/Wi-Fi telemetry cache
│       └── websocket_server.py  # FastAPI WebSocket server
│
├── Logs/                        # Runtime data (local, never transmitted)
│   ├── event_history.jsonl      # Event bus history
│   ├── hud_position.json        # HUD window position
│   ├── logs.json                # Command & action logs
│   ├── memory.json              # Persistent memory & preferences
│   ├── routines.json            # Saved routines
│   └── sessions.json            # Session snapshots
│
├── Docs/                        # Deep-dive documentation
│   ├── INDEX.md                 # Doc index
│   ├── ARCHITECTURE.md          # System design & data flows
│   ├── COGNITIVESYSTEMS.md      # Presence, Memory, & Automation logic
│   ├── IMPLEMENTATION.md        # Technical implementation details
│   ├── COMMAND_PRIORITY.md      # Command routing priority
│   ├── EXAMPLES.md              # Real-world usage examples
│   ├── ACTION_CONTEXT.md        # Short-term action memory
│   ├── AMBIENT_INTELLIGENCE.md  # Presence & Focus awareness
│   ├── BEHAVIOR_TRACKING.md     # Habit tracking
│   ├── CONTEXT_ENGINE.md        # World model & workflow detection
│   ├── CONVERSATIONAL_CONTINUITY.md # Dialogue & Multi-turn
│   ├── DAILY_BRIEFING.md        # Morning briefing
│   ├── DATA_ANALYSIS.md         # CSV/Excel analysis
│   ├── DIALOGUE_STACK.md        # Technical task management
│   ├── EMOTIONAL_INTELLIGENCE.md # Stress-aware tone adaptation
│   ├── EVENT_BUS.md             # Technical event bus
│   ├── FILE_OPENER.md           # File & folder opening
│   ├── FRIDAY.md                # FRIDAY mobile subsystem
│   ├── HUD.md                   # Persistent overlay widget
│   ├── JARVIS.md                # Core Orchestrator logic
│   ├── LAUNCHER.md              # Intent-classified launcher
│   ├── MEDIA_CONTROLS.md        # Media & app commands
│   ├── OPERATIONAL_AWARENESS.md # Execution tracking & health
│   ├── PERSISTENT_MEMORY.md     # Long-term memory
│   ├── PERSONALITY_LAYER.md     # Adaptive tone & humor
│   ├── PROACTIVE_INTELLIGENCE.md # Attention-aware proactive alerts
│   ├── QUERY_AUTOMATION.md      # Intent-based platform automation
│   ├── REPLY_SYSTEM.md          # WhatsApp send + intelligence
│   ├── ROUTINES.md              # Named command sequences
│   ├── SCHEDULING.md            # Windows Task Scheduler integration
│   ├── SCREENSHOT.md            # Screen capture with HUD exclusion
│   ├── SELF_HEALING.md          # Autonomous failure detection & recovery
│   ├── SUGGESTION_ENGINE.md     # Post-execution suggestions
│   ├── SYSTEM_INTEGRATION.md    # Deep OS & hardware control
│   ├── TASK_REMINDER.md         # Persistent daily task reminders
│   ├── TRANSLATION.md           # Multi-language translation
│   ├── VISION_SYSTEM.md         # Vision system, OCR, visual grounding
│   ├── VOICE_AND_RATE_LIMITING.md # Voice I/O, mute, rate limits
│   ├── VOICE_INPUT.md           # Shared voice engine
│   ├── VOICE_VISION_INTEGRATION.md # Multimodal grounding
│   └── YOUTUBE_SUBSCRIPTIONS.md # YouTube subscription updates
│
├── .env                         # API keys (never commit)
├── .env.example                 # API key template
├── .gitignore
└── requirements.txt
```

---

## 📖 Documentation Types

### 1. Entry Point
**File:** `README.md`
**Purpose:** Quick start and feature overview

### 2. Feature Guides
**Files:** `Docs/QUERY_AUTOMATION.md`, `Docs/MEDIA_CONTROLS.md`, etc.
**Purpose:** Complete guide to specific features
**Structure:**
1. Overview
2. Commands/Usage
3. Examples
4. Configuration
5. Troubleshooting
6. API Reference

### 3. Technical Documentation
**Files:** `Docs/ARCHITECTURE.md`, `Docs/IMPLEMENTATION.md`
**Purpose:** System design and implementation details
**Audience:** Developers

### 4. Examples & Tutorials
**File:** `Docs/EXAMPLES.md`
**Purpose:** Real-world usage scenarios

### 5. Navigation
**File:** `Docs/INDEX.md`
**Purpose:** Documentation index and search

---

## 🎯 Documentation Principles

### 1. Separation of Concerns
- **README:** Overview only
- **Feature docs:** One feature per file
- **Technical docs:** Separate from user guides

### 2. Progressive Disclosure
- **Level 1:** README (quick start)
- **Level 2:** Feature guides (how to use)
- **Level 3:** Technical docs (how it works)

### 3. Cross-Linking
- Every doc links to related docs
- "See Also" sections at end
- INDEX.md provides central navigation

### 4. Consistent Structure
All feature guides follow the same structure.

---

## 🔍 Finding Documentation

### By Audience

**New Users:**
1. `README.md`
2. `Docs/MEDIA_CONTROLS.md`
3. `Docs/ROUTINES.md`

**Power Users:**
1. `Docs/INDEX.md`
2. `Docs/` folder
3. `Docs/EXAMPLES.md`

**Developers:**
1. `Docs/ARCHITECTURE.md`
2. `Docs/IMPLEMENTATION.md`

---

### By Topic

**Commands:**
- Media: `Docs/MEDIA_CONTROLS.md`
- Routines: `Docs/ROUTINES.md`
- Scheduling: `Docs/SCHEDULING.md`
- Tasks: `Docs/TASK_REMINDER.md`
- Vision: `Docs/VISION_SYSTEM.md`
- Mobile: `Docs/FRIDAY.md`

**Automation:**
- Query: `Docs/QUERY_AUTOMATION.md`
- Routines: `Docs/ROUTINES.md`
- Scheduling: `Docs/SCHEDULING.md`

**Intelligence:**
- Query Classification: `Docs/QUERY_AUTOMATION.md`
- Pattern Learning: `Docs/BEHAVIOR_TRACKING.md`
- Emotional Adaptation: `Docs/EMOTIONAL_INTELLIGENCE.md`

**System:**
- Architecture: `Docs/ARCHITECTURE.md`
- Implementation: `Docs/IMPLEMENTATION.md`
- Self-Healing: `Docs/SELF_HEALING.md`

---

## 📝 Documentation Standards

### File Naming
- `README.md` — Main entry point
- `UPPERCASE.md` — Root-level docs
- `Docs/FEATURE_NAME.md` — Feature guides

### Markdown Style
- `#` — Document title (once per file)
- `##` — Major sections
- `###` — Subsections

### Code Blocks
```bash
# Commands use bash syntax
> command example
```

### Links
- Relative links: `[Text](FILENAME.md)`
- Section links: `[Text](FILENAME.md#section)`

---

## 🔄 Maintenance

### Adding New Features
1. Create feature doc: `Docs/NEW_FEATURE.md`
2. Update `README.md`: Add summary + link
3. Update `Docs/INDEX.md`: Add to navigation and feature matrix
4. Update `DOCUMENTATION_STRUCTURE.md`: Add to file tree
5. Cross-link: Add "See Also" to related docs
6. Update `Docs/ARCHITECTURE.md`: Add to component map and data flows
7. Update `Docs/IMPLEMENTATION.md`: Add implementation details
8. Update `Docs/EXAMPLES.md`: Add real-world examples

### Updating Existing Docs
1. Edit feature doc
2. Update README if summary changed
3. Update INDEX if structure changed
4. Check links for breaks

---

## 📊 Documentation Stats

| Type | Files | Audience |
|------|-------|----------|
| Entry Point | 1 | Everyone |
| Feature Guides | 28 | Users |
| Technical Docs | 3 | Developers |
| Examples | 1 | Users |
| Navigation | 1 | Everyone |
| **Total** | **34+** | **All** |

---

**Documentation Status:** ✅ Current
**Last Updated:** 2026-05-12
**Coverage:** All features documented
