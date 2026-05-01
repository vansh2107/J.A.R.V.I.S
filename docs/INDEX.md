# JARVIS Documentation Index

Complete guide to all JARVIS features and technical documentation.

---

## 📚 User Guides

### Core Features

#### [Query Automation](QUERY_AUTOMATION.md)
Automatic platform opening for information queries.
- **What it does:** Opens Google News, YouTube, Instagram, Maps, etc. automatically
- **When to use:** Information-seeking queries (news, local services, general knowledge)
- **Key benefit:** 10x faster than manual search

#### [Media & App Controls](MEDIA_CONTROLS.md)
Play music, open apps, control playback.
- **What it does:** Manages media playback and application launching
- **When to use:** Playing music, opening apps, controlling playback
- **Key benefit:** Natural language commands, smart tab reuse

#### [Routines](ROUTINES.md)
Automate command sequences.
- **What it does:** Executes multiple commands with a single trigger
- **When to use:** Repetitive workflows (morning routine, work setup, etc.)
- **Key benefit:** One command = multiple actions

#### [Scheduling](SCHEDULING.md)
Schedule commands to run automatically.
- **What it does:** Integrates with Windows Task Scheduler
- **When to use:** Time-based automation (daily music, weekday work setup)
- **Key benefit:** Flexible natural language, no need to keep JARVIS running

#### [Behavior Tracking](BEHAVIOR_TRACKING.md)
Learn patterns and provide contextual responses.
- **What it does:** Tracks usage habits and adapts responses
- **When to use:** Always active in background
- **Key benefit:** Personalized, context-aware assistant

---

## 🔧 Technical Documentation

### System Design

#### [Architecture](ARCHITECTURE.md)
Complete system architecture and data flow.
- Component diagrams
- Data flow visualization
- Decision trees
- State diagrams
- Performance metrics

#### [Implementation](IMPLEMENTATION.md)
Technical implementation details.
- Code changes
- Design decisions
- Test results
- Performance impact

---

## 📖 Examples & Tutorials

#### [Real-World Examples](EXAMPLES.md)
Practical usage scenarios and comparisons.
- Before/after comparisons
- Use case walkthroughs
- Performance metrics
- User stories

---

## 🚀 Quick Reference

### By Use Case

#### **I want to...**

**...search for information**
→ [Query Automation](QUERY_AUTOMATION.md)
```bash
> bengal elections 2026
> petrol pumps near gota
```

**...play music or videos**
→ [Media Controls](MEDIA_CONTROLS.md)
```bash
> play lofi hip hop
> pause
> next
```

**...open apps or websites**
→ [Media Controls](MEDIA_CONTROLS.md)
```bash
> open vscode
> open github.com/user/repo
> close chrome
```

**...automate repetitive tasks**
→ [Routines](ROUTINES.md)
```bash
> set routine work mode
> activate work mode
```

**...schedule commands**
→ [Scheduling](SCHEDULING.md)
```bash
> schedule play lofi everyday at 21:00
> schedule activate work mode weekdays at 9:00
```

**...understand my usage patterns**
→ [Behavior Tracking](BEHAVIOR_TRACKING.md)
```bash
# Automatic tracking
# View insights on first launch each day
```

---

### By Feature Type

#### **Automation**
- [Query Automation](QUERY_AUTOMATION.md) — Automatic platform opening
- [Routines](ROUTINES.md) — Command sequences
- [Scheduling](SCHEDULING.md) — Time-based execution

#### **Control**
- [Media Controls](MEDIA_CONTROLS.md) — Media playback
- [Media Controls](MEDIA_CONTROLS.md) — App management

#### **Intelligence**
- [Query Automation](QUERY_AUTOMATION.md) — Intent classification
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Pattern learning

#### **System**
- [Architecture](ARCHITECTURE.md) — System design
- [Implementation Summary](../IMPLEMENTATION_SUMMARY.md) — Technical details

---

## 📊 Documentation Stats

| Document | Lines | Type | Audience |
|----------|-------|------|----------|
| [Query Automation](QUERY_AUTOMATION.md) | 600+ | Feature Guide | Users + Developers |
| [Media Controls](MEDIA_CONTROLS.md) | 400+ | Feature Guide | Users |
| [Routines](ROUTINES.md) | 400+ | Feature Guide | Users |
| [Scheduling](SCHEDULING.md) | 400+ | Feature Guide | Users |
| [Behavior Tracking](BEHAVIOR_TRACKING.md) | 300+ | Feature Guide | Users |
| [Architecture](ARCHITECTURE.md) | 400+ | Technical | Developers |
| [Examples](EXAMPLES.md) | 500+ | Tutorial | Users |
| [Implementation](IMPLEMENTATION.md) | 400+ | Technical | Developers |

**Total:** 3,400+ lines of documentation

---

## 🎯 Learning Paths

### For New Users

1. **Start here:** [README](../README.md) — Overview and quick start
2. **Try commands:** [Media Controls](MEDIA_CONTROLS.md) — Basic commands
3. **Automate:** [Routines](ROUTINES.md) — Create your first routine
4. **Schedule:** [Scheduling](SCHEDULING.md) — Schedule your routine
5. **Explore:** [Query Automation](QUERY_AUTOMATION.md) — Advanced features

### For Power Users

1. **Routines:** [Routines](ROUTINES.md) — Advanced routine editing
2. **Scheduling:** [Scheduling](SCHEDULING.md) — Complex schedules
3. **Behavior:** [Behavior Tracking](BEHAVIOR_TRACKING.md) — Customize baselines
4. **Examples:** [Examples](EXAMPLES.md) — Real-world scenarios

### For Developers

1. **Architecture:** [Architecture](ARCHITECTURE.md) — System design
2. **Implementation:** [Implementation](IMPLEMENTATION.md) — Code details
3. **Extend:** [README](../README.md#-extending-jarvis) — Add features

---

## 🔍 Search by Topic

### Commands
- **Media:** [Media Controls](MEDIA_CONTROLS.md)
- **Apps:** [Media Controls](MEDIA_CONTROLS.md)
- **Routines:** [Routines](ROUTINES.md)
- **Scheduling:** [Scheduling](SCHEDULING.md)
- **System:** [README](../README.md#-common-commands)

### Automation
- **Query Automation:** [Query Automation](QUERY_AUTOMATION.md)
- **Routines:** [Routines](ROUTINES.md)
- **Scheduling:** [Scheduling](SCHEDULING.md)

### Intelligence
- **Intent Classification:** [Query Automation](QUERY_AUTOMATION.md)
- **Pattern Learning:** [Behavior Tracking](BEHAVIOR_TRACKING.md)
- **AI Routing:** [Architecture](ARCHITECTURE.md)

### Configuration
- **API Keys:** [README](../README.md#️-configuration)
- **Baselines:** [Behavior Tracking](BEHAVIOR_TRACKING.md#configuration)
- **Web Apps:** [Media Controls](MEDIA_CONTROLS.md#pre-mapped-web-apps-55)

### Troubleshooting
- **Media:** [Media Controls](MEDIA_CONTROLS.md#troubleshooting)
- **Routines:** [Routines](ROUTINES.md#troubleshooting)
- **Scheduling:** [Scheduling](SCHEDULING.md#troubleshooting)
- **Behavior:** [Behavior Tracking](BEHAVIOR_TRACKING.md#troubleshooting)

---

## 📝 Contributing to Docs

### Documentation Standards

**File naming:**
- `FEATURE_NAME.md` for feature guides
- `UPPERCASE.md` for technical docs
- Place in `docs/` folder

**Structure:**
1. Overview
2. Commands/API
3. Examples
4. Configuration
5. Troubleshooting
6. See also (links)

**Style:**
- Clear headings
- Code examples
- Tables for reference
- Links to related docs

---

## 🆘 Need Help?

**Can't find what you need?**

1. Check [README](../README.md) for overview
2. Search this index for your topic
3. Browse [Examples](EXAMPLES.md) for use cases
4. Check [Architecture](ARCHITECTURE.md) for technical details

**Still stuck?**
- Open an issue on GitHub
- Check existing issues for solutions

---

**Last updated:** 2026-05-01  
**Total docs:** 8 files, 3,400+ lines  
**Coverage:** All features documented
