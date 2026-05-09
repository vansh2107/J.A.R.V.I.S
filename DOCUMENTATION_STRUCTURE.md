# Documentation Structure

Complete overview of JARVIS documentation organization.

---

## 📁 File Structure

```
J.A.R.V.I.S/
├── README.md                    # Feature overview & quick start
├── jarvis.py                    # Primary production entry point
├── jarvis_hud.py                # Persistent HUD widget
├── MULTI_AGENT_ARCHITECTURE.md  # Distributed system design
├── DOCUMENTATION_STRUCTURE.md   # This file
│
├── core/                        # Central system
│   ├── agent.py                 # Base agent class
│   ├── ambient.py               # Ambient intelligence
│   ├── dialogue_state.py        # Dialogue & Task Stack
│   ├── emotional.py             # Emotional intelligence layer
│   ├── event_bus.py             # Message bus
│   ├── multimodal.py            # Multimodal input handling
│   ├── operational.py           # Operational awareness
│   ├── orchestrator.py          # Central coordinator
│   ├── personality.py           # Adaptive tone & behavior
│   ├── startup_guard.py         # Boot-time output deferral
│   ├── startup_orchestrator.py  # 13-phase sequential boot pipeline
│   └── system_integration.py   # OS & hardware integration
│
├── agents/                      # Specialized intelligent agents
│   ├── action_agent.py          # Execution
│   ├── context_agent.py         # Awareness
│   ├── memory_agent.py          # Persistence
│   ├── notification_agent.py    # Monitoring
│   ├── proactive_agent.py       # Anticipation
│   ├── reasoning_agent.py       # Brain / Planning
│   ├── search_agent.py          # Research
│   ├── security_agent.py        # Safety & access control
│   ├── testing_agent.py         # Testing infrastructure (stub)
│   ├── vision_agent.py          # Screen perception
│   ├── voice_agent.py           # Speech output
│   └── workflow_agent.py        # Sequences
│
├── vision/                      # Vision System (Desktop Awareness)
│   ├── __init__.py
│   ├── accessibility.py         # UI Automation integration
│   ├── actions.py               # Screen actions (click, type)
│   ├── agent.py                 # Vision agent coordinator
│   ├── ai_brain.py              # Vision AI integration
│   ├── config.py                # Vision configuration
│   ├── context.py               # Visual context analyzer
│   ├── memory.py                # Screenshot memory system
│   ├── monitor.py               # Background screen monitor
│   ├── ocr.py                   # OCR engine
│   └── screen.py                # Screen capture service
│
├── modules/                     # Decoupled utility logic
│   ├── ai.py                    # Intent & Chat
│   ├── behavior.py              # Habit engine
│   ├── colors.py                # Terminal color constants
│   ├── context_engine.py        # World model & workflow inference
│   ├── executor.py              # Command execution
│   ├── main.py                  # Multi-agent-only entry point
│   ├── media.py                 # Media controls
│   ├── parser.py                # Command parsing
│   ├── persistent_memory.py     # Long-term memory persistence
│   ├── proactive_intelligence.py# Proactive alert logic
│   ├── routine.py               # Sequence engine
│   ├── RSSextractor.py          # YouTube RSS channel ID tool
│   ├── search.py                # Search wrappers
│   ├── system.py                # OS operations
│   ├── whatsapp.py              # Messaging
│   └── whatsapp_listener.py     # Background notification listener
│
├── logs/                        # Runtime data (local, never transmitted)
│   ├── event_history.jsonl      # Event bus history
│   ├── hud_position.json        # HUD window position
│   ├── logs.json                # Command & action logs
│   ├── memory.json              # Persistent memory & preferences
│   ├── routines.json            # Saved routines
│   └── sessions.json            # Session snapshots
│
├── testing/                     # Testing infrastructure (stub)
│   └── __init__.py
│
├── screenshots/                 # Captured screenshots (auto-saved)
│
├── docs/                        # Deep-dive documentation
│   ├── INDEX.md                 # Doc index
│   ├── ARCHITECTURE.md          # System design & data flows
│   ├── IMPLEMENTATION.md        # Technical implementation details
│   ├── COMMAND_PRIORITY.md      # Command routing priority
│   ├── EXAMPLES.md              # Real-world usage examples
│   ├── AMBIENT_INTELLIGENCE.md  # Presence & Focus awareness
│   ├── BEHAVIOR_TRACKING.md     # Habit tracking
│   ├── CONTEXT_ENGINE.md        # World model & workflow detection
│   ├── CONVERSATIONAL_CONTINUITY.md # Dialogue & Multi-turn
│   ├── DAILY_BRIEFING.md        # Morning briefing
│   ├── DATA_ANALYSIS.md         # CSV/Excel analysis
│   ├── DIALOGUE_STACK.md        # Technical task management
│   ├── EMOTIONAL_INTELLIGENCE.md# Stress-aware tone adaptation
│   ├── EVENT_BUS.md             # Technical event bus
│   ├── FILE_OPENER.md           # File & folder opening
│   ├── MEDIA_CONTROLS.md        # Media & app commands
│   ├── OPERATIONAL_AWARENESS.md # Execution tracking & health
│   ├── PERSISTENT_MEMORY.md     # Long-term memory
│   ├── PERSONALITY_LAYER.md     # Adaptive tone & humor
│   ├── PROACTIVE_INTELLIGENCE.md# Attention-aware proactive alerts
│   ├── QUERY_AUTOMATION.md      # Intent-based platform automation
│   ├── REPLY_SYSTEM.md          # WhatsApp send + intelligence
│   ├── ROUTINES.md              # Named command sequences
│   ├── SCHEDULING.md            # Windows Task Scheduler integration
│   ├── SCREENSHOT.md            # Screen capture with HUD exclusion
│   ├── SUGGESTION_ENGINE.md     # Post-execution suggestions
│   ├── SYSTEM_INTEGRATION.md    # Deep OS & hardware control
│   ├── TASK_REMINDER.md         # Persistent daily task reminders
│   ├── TRANSLATION.md           # Multi-language translation
│   ├── VISION_SYSTEM.md         # Vision system, OCR, visual grounding
│   ├── VOICE_AND_RATE_LIMITING.md # Voice I/O, mute, rate limits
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
**Files:** `docs/QUERY_AUTOMATION.md`, `docs/MEDIA_CONTROLS.md`, etc.  
**Purpose:** Complete guide to specific features  
**Structure:**
1. Overview
2. Commands/Usage
3. Examples
4. Configuration
5. Troubleshooting
6. API Reference

### 3. Technical Documentation
**Files:** `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION.md`  
**Purpose:** System design and implementation details  
**Audience:** Developers

### 4. Examples & Tutorials
**File:** `docs/EXAMPLES.md`  
**Purpose:** Real-world usage scenarios

### 5. Navigation
**File:** `docs/INDEX.md`  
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
2. `docs/MEDIA_CONTROLS.md`
3. `docs/ROUTINES.md`

**Power Users:**
1. `docs/INDEX.md`
2. `docs/` folder
3. `docs/EXAMPLES.md`

**Developers:**
1. `docs/ARCHITECTURE.md`
2. `docs/IMPLEMENTATION.md`
3. `testing/` folder

---

### By Topic

**Commands:**
- Media: `docs/MEDIA_CONTROLS.md`
- Routines: `docs/ROUTINES.md`
- Scheduling: `docs/SCHEDULING.md`
- Tasks: `docs/TASK_REMINDER.md`
- Vision: `docs/VISION_SYSTEM.md`

**Automation:**
- Query: `docs/QUERY_AUTOMATION.md`
- Routines: `docs/ROUTINES.md`
- Scheduling: `docs/SCHEDULING.md`

**Intelligence:**
- Query Classification: `docs/QUERY_AUTOMATION.md`
- Pattern Learning: `docs/BEHAVIOR_TRACKING.md`

**System:**
- Architecture: `docs/ARCHITECTURE.md`
- Implementation: `docs/IMPLEMENTATION.md`

---

## 📝 Documentation Standards

### File Naming
- `README.md` — Main entry point
- `UPPERCASE.md` — Root-level docs
- `docs/FEATURE_NAME.md` — Feature guides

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
1. Create feature doc: `docs/NEW_FEATURE.md`
2. Update `README.md`: Add summary + link
3. Update `docs/INDEX.md`: Add to navigation and feature matrix
4. Update `DOCUMENTATION_STRUCTURE.md`: Add to file tree
5. Cross-link: Add "See Also" to related docs
6. Update `docs/ARCHITECTURE.md`: Add to component map and data flows
7. Update `docs/IMPLEMENTATION.md`: Add implementation details
8. Update `docs/EXAMPLES.md`: Add real-world examples

### Updating Existing Docs
1. Edit feature doc
2. Update README if summary changed
3. Update INDEX if structure changed
4. Check links for breaks

---

## ✅ Quality Checklist

### For Each Document
- [ ] Clear title and overview
- [ ] Consistent structure
- [ ] Code examples included
- [ ] Links to related docs
- [ ] No broken links
- [ ] Proper markdown formatting

### For README
- [ ] Concise
- [ ] Links to all features
- [ ] Quick start included
- [ ] Configuration explained

### For Feature Guides
- [ ] Complete command reference
- [ ] Multiple examples
- [ ] Troubleshooting section
- [ ] "See Also" section

---

## 📊 Documentation Stats

| Type | Files | Audience |
|------|-------|----------|
| Entry Point | 1 | Everyone |
| Feature Guides | 20 | Users |
| Technical Docs | 3 | Developers |
| Examples | 1 | Users |
| Navigation | 1 | Everyone |
| **Total** | **26+** | **All** |

---

**Documentation Status:** ✅ Current  
**Last Updated:** 2026-05-10  
**Coverage:** All features documented
