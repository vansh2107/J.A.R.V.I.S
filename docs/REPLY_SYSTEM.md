# Reply System

Unified documentation for all platform-specific messaging integrations in JARVIS.
Each section covers one platform — architecture, commands, flow, and failure handling.

---

## Platforms

| Platform | Status | Method |
|----------|--------|--------|
| [WhatsApp](#whatsapp) | ✅ Live | WhatsApp Web (browser automation) |
| Gmail | 🔜 Planned | Gmail Web |
| Telegram | 🔜 Planned | Telegram Web |
| Instagram DM | 🔜 Planned | Instagram Web |

---

## WhatsApp

### Overview

Web-based WhatsApp messaging via browser automation. Uses WhatsApp Web in Chrome — predictable DOM, easier control than the desktop app. Message box focus is done via **coordinate-based click** (the only reliable method for `contenteditable` divs in Chrome).

### Commands

```
reply to <name> on whatsapp that <message>
send message to <name> on whatsapp that <message>
whatsapp <name> that <message>
reply to <name> that <message>
```

**Examples:**
```
reply to hdk on whatsapp that hi i am doing good
reply to mom on whatsapp that reached home
send message to dad on whatsapp that call me
whatsapp hdk that hello
```

### Architecture

```
User Command
    ↓
CommandParser.parse_whatsapp()
    ↓
WhatsAppMessenger.send(target, message)
    ↓
┌─────────────────────────────────────┐
│ 1. Open / focus WhatsApp Web        │
│    Chrome only — web.whatsapp.com   │
│    Wait T_PAGE_LOAD (10s) if fresh  │
│    Wait 2.0s if already open        │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 2. Reset UI state                   │
│    Escape x2 to clear any popups    │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 3. Search contact                   │
│    Ctrl+Alt+/ → open search         │
│    Ctrl+A + Delete → clear box      │
│    Paste name via clipboard         │
│    Wait T_SEARCH_LOAD (3.0s)        │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 4. Select chat                      │
│    Down + Enter → first result      │
│    Wait T_CHAT_OPEN (3.5s)          │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 5. VERIFY chat header               │
│    Read Chrome window title         │
│    Fuzzy match ≥ 55% required       │
│    Mismatch → ABORT                 │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 6. Click message input box          │
│    win32gui → get Chrome window rect│
│    x = win_left + 70% of win_width  │
│    y = win_top  + 92% of win_height │
│    pyautogui.click(x, y)            │
│    Wait T_AFTER_CLICK (0.5s)        │
│    Fallback: 70%/92% of screen size │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 7. Paste message + verify           │
│    Clipboard paste (Ctrl+V)         │
│    Wait T_PASTE_SETTLE (0.4s)       │
│    Check clipboard not overwritten  │
│    Retry paste once if needed       │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 8. Send                             │
│    Press Enter                      │
│    Wait T_SEND_CONFIRM (1.5s)       │
└─────────────────────────────────────┘
    ↓
Log + feedback
```

### Why Coordinate-Based Click

WhatsApp Web's message box is a `contenteditable` div. Chrome's focus model does not guarantee keyboard shortcuts (`Ctrl+Shift+M`, `Tab`) will activate it — they route focus to the browser chrome or other DOM elements instead.

`pyautogui.click()` at the message box coordinates is the only method that reliably activates the div for input.

`_get_chrome_wa_rect()` uses `win32gui.EnumWindows` to find the Chrome window by title, then computes:
- **X = window_left + 70% of window width** — center of the chat panel
- **Y = window_top + 92% of window height** — message box near the bottom

### Intent Parsing

`CommandParser.parse_whatsapp()` handles 3 patterns:

| Pattern | Example |
|---------|---------|
| `reply to <name> on whatsapp that <msg>` | reply to hdk on whatsapp that hello |
| `whatsapp <name> that <msg>` | whatsapp hdk that hello |
| `reply to <name> that <msg>` | reply to hdk that hello |

Returns `{ target, message, valid }`. If `valid = False` → abort before opening browser.

### Verification

Chat header is read from the Chrome window title (`<contact> - WhatsApp`) via PowerShell `Get-Process`.
Fuzzy similarity (difflib) between header and target must be ≥ 55%.

| Target | Header | Score | Result |
|--------|--------|-------|--------|
| `hdk` | `HDK` | 1.00 | ✅ Send |
| `mom` | `Mom` | 1.00 | ✅ Send |
| `hdk` | `hdkfriend` | 0.50 | ❌ Abort |
| `hdk` | `John Doe` | 0.36 | ❌ Abort |

### Timing Constants

| Constant | Value | Purpose |
|----------|-------|---------|
| `T_PAGE_LOAD` | 10s | Wait after opening WA Web fresh |
| `T_SEARCH_LOAD` | 3.0s | Wait for search results to populate |
| `T_CHAT_OPEN` | 3.5s | Wait for chat panel to fully render |
| `T_AFTER_CLICK` | 0.5s | Settle after clicking message box |
| `T_PASTE_SETTLE` | 0.4s | Settle after Ctrl+V |
| `T_SEND_CONFIRM` | 1.5s | Settle after pressing Enter |

Tune these in `WhatsAppMessenger` if your machine is slower.

### Failure Handling

| Failure | Behaviour |
|---------|-----------|
| Parse failed (no `that` boundary) | Abort, show usage hint |
| Contact not found / wrong chat opened | Abort, report mismatch |
| Header unreadable | Proceed with warning logged |
| Any exception | Abort, log error |

**Policy:** never send to an unverified contact. Fail loudly, not silently.

### Routing

- Detected in `execute_manual` before any other handler
- Trigger conditions: `"whatsapp"` in command, or `"reply to ... that"`, or `"send ... whatsapp"`
- Added to `MANUAL_KEYWORDS`: `"reply"`, `"send message"`, `"whatsapp"`
- Added to `is_manual_command` override: `"whatsapp" in cmd_lower`
- Bypasses search intercept and AI routing entirely

### Code Locations

| Component | Location |
|-----------|----------|
| `CommandParser.parse_whatsapp()` | `jarvis.py` — CommandParser class |
| `WhatsAppMessenger` class | `jarvis.py` — between CommandParser and MediaController |
| `execute_manual` handler | `jarvis.py` — first block inside execute_manual |
| `MANUAL_KEYWORDS` | `jarvis.py` — ActionExecutor class |

---

## Adding a New Platform

When adding Gmail, Telegram, Instagram DM, etc., follow this pattern:

1. **Parser** — add `CommandParser.parse_<platform>()` returning `{ target, message, valid }`
2. **Messenger class** — add `<Platform>Messenger` with a `send(target, message)` method
3. **Handler** — add detection block at the top of `execute_manual`
4. **Keywords** — add trigger words to `MANUAL_KEYWORDS`
5. **Override** — add `"<platform>" in cmd_lower` to `is_manual_command` in `handle_command`
6. **Document** — add a section here following the same structure

### Suggested Command Patterns (future)

```
# Gmail
send email to <name> that <subject> | <body>
reply to <name> on gmail that <message>

# Telegram
reply to <name> on telegram that <message>
telegram <name> that <message>

# Instagram DM
dm <name> on instagram that <message>
reply to <name> on instagram that <message>
```

---

**Last updated:** 2026-05-02
