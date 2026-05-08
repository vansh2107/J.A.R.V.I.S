# Documentation Structure

Complete overview of JARVIS documentation organization.

---

## 📁 File Structure

```
J.A.R.V.I.S/
├── README.md                    # Main entry point
├── DOCUMENTATION_STRUCTURE.md   # This file
├── RSSextractor.py              # YouTube channel ID extraction tool
│
├── docs/
│   ├── INDEX.md                 # Documentation index
│   ├── QUERY_AUTOMATION.md      # Query automation system
│   ├── MEDIA_CONTROLS.md        # Media and app controls
│   ├── ROUTINES.md              # Routines system
│   ├── SCHEDULING.md            # Scheduling system
│   ├── BEHAVIOR_TRACKING.md     # Behavior tracking
│   ├── DAILY_BRIEFING.md        # Morning briefing system
│   ├── TASK_REMINDER.md         # Persistent daily task reminders
│   ├── YOUTUBE_SUBSCRIPTIONS.md # YouTube RSS subscription updates
│   ├── TRANSLATION.md           # Multi-language translation
│   ├── DATA_ANALYSIS.md         # CSV/Excel analysis
│   ├── REPLY_SYSTEM.md          # WhatsApp send + intelligence
│   ├── SUGGESTION_ENGINE.md     # Post-execution suggestions
│   ├── VOICE_AND_RATE_LIMITING.md # Voice I/O and rate limits
│   ├── COMMAND_PRIORITY.md      # Command routing priority
│   ├── FILE_OPENER.md           # File and folder opening
│   ├── SCREENSHOT.md            # Screenshot capture with HUD exclusion
│   ├── VISION.md                # FRIDAY screen automation agent
│   ├── ARCHITECTURE.md          # System architecture
│   ├── IMPLEMENTATION.md        # Implementation details
│   └── EXAMPLES.md              # Real-world examples
│
├── vision/
│   └── vision/
│       ├── __init__.py          # Package exports
│       ├── agent.py             # VisionAgent orchestrator
│       ├── ai_brain.py          # Groq vision + planning
│       ├── actions.py           # Mouse/keyboard action executor
│       ├── config.py            # Config loader (root .env aware)
│       ├── monitor.py           # Background screen capture thread
│       └── screen.py            # Screenshot + grid overlay
│
└── tests/
    └── test_query_automation.py # Test suite
```

---

## 📖 Documentation Types

### 1. Entry Point
**File:** `README.md`  
**Purpose:** Quick start and feature overview  
**Length:** ~150 lines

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
**Content:** Before/after comparisons, use cases

### 5. Navigation
**File:** `docs/INDEX.md`  
**Purpose:** Documentation index and search  
**Content:** Complete file listing, topic navigation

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
All feature guides follow same structure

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
3. `tests/` folder

---

### By Topic

**Commands:**
- Media: `docs/MEDIA_CONTROLS.md`
- Routines: `docs/ROUTINES.md`
- Scheduling: `docs/SCHEDULING.md`
- Tasks: `docs/TASK_REMINDER.md`
- Vision: `docs/VISION.md`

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
4. Update `DOCUMENTATION_STRUCTURE.md`: Add to file tree and stats
5. Cross-link: Add "See Also" to related docs
6. Update `docs/ARCHITECTURE.md`: Add to component map and relevant data flows
7. Update `docs/IMPLEMENTATION.md`: Add implementation details
8. Update `docs/EXAMPLES.md`: Add real-world examples
9. Update `docs/BEHAVIOR_TRACKING.md` / `docs/COMMAND_PRIORITY.md` if the feature touches those systems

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
- [ ] Concise (< 200 lines)
- [ ] Links to all features
- [ ] Quick start included
- [ ] Configuration explained

### For Feature Guides
- [ ] Complete command reference
- [ ] Multiple examples
- [ ] Troubleshooting section
- [ ] API reference
- [ ] "See Also" section

---

## 📊 Documentation Stats

| Type | Files | Lines | Audience |
|------|-------|-------|----------|
| Entry Point | 1 | ~220 | Everyone |
| Feature Guides | 17 | ~4,500 | Users |
| Technical Docs | 2 | ~900 | Developers |
| Examples | 1 | ~500 | Users |
| Navigation | 1 | ~300 | Everyone |
| Tools | 1 | ~200 | Users |
| **Total** | **23** | **~6,620** | **All** |

---

**Documentation Status:** ✅ Complete
**Last Updated:** 2026-05-08
**Coverage:** 100%
