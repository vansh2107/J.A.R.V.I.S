# Reply System

Unified documentation for all platform-specific messaging integrations in JARVIS.

---

## Platforms

| Platform | Status | Method |
|----------|--------|--------|
| [WhatsApp — Send](#whatsapp-send) | ✅ Live | WhatsApp Web (browser automation) |
| [WhatsApp — Intelligence](#whatsapp-message-intelligence) | ✅ Live | Background monitor + AI reply |
| Gmail | 🔜 Planned | Gmail Web |
| Telegram | 🔜 Planned | Telegram Web |
| Instagram DM | 🔜 Planned | Instagram Web |

---

## WhatsApp Send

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
reply to adish on whatsapp that laale aaja niche FF khelne
reply to mishwa that hi this is JARVIS
send message to mom on whatsapp that reached home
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

WhatsApp Web's message box is a `contenteditable` div. Chrome's focus model does not guarantee keyboard shortcuts (`Ctrl+Shift+M`, `Tab`) will activate it.

`_get_chrome_wa_rect()` uses `win32gui.EnumWindows` to find the Chrome window by title, then computes:
- **X = window_left + 70% of window width**
- **Y = window_top + 92% of window height**

### Intent Parsing

`CommandParser.parse_whatsapp()` handles 3 patterns:

| Pattern | Example |
|---------|---------|
| `reply to <name> on whatsapp that <msg>` | reply to hdk on whatsapp that hello |
| `whatsapp <name> that <msg>` | whatsapp hdk that hello |
| `reply to <name> that <msg>` | reply to hdk that hello |

Returns `{ target, message, valid }`. If `valid = False` → abort before opening browser.

### Verification

Chat header is read from the Chrome window title (`<contact> - WhatsApp`).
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
- Bypasses search intercept and AI routing entirely

---

## WhatsApp Message Intelligence

Passive background system that detects incoming WhatsApp messages, notifies you, suggests a reply using AI, and sends **only after explicit confirmation**. Nothing is ever sent automatically.

### How It Looks

```
[Background — JARVIS detects 3 unread messages]

JARVIS: Adish sent 3 new messages.
JARVIS: Suggested reply to Adish: "on my way 😄"  —  say 'send it' to confirm.

> send it
JARVIS: Message sent, Boss.

─────────────────────────────────────────────

JARVIS: Mishwa sent you a message.
JARVIS: Suggested reply to Mishwa: "hey 😄 what's up?"  —  say 'send it' to confirm.

> cancel
JARVIS: Reply cancelled, Boss.
```

### Confirmation Commands

| Command | Action |
|---------|--------|
| `send it` | Send the pending reply |
| `send reply` | Send the pending reply |
| `yes send` | Send the pending reply |
| `confirm send` | Send the pending reply |
| `send now` | Send the pending reply |
| `cancel` | Discard the pending reply |
| `don't send` | Discard the pending reply |
| `discard` | Discard the pending reply |

These are intercepted at **Layer -1** — before logout detection, before routine handling, before everything else in `handle_command`.

### Detection Method

WhatsApp Web encodes the unread count in the Chrome tab title:

| Title format | Meaning |
|-------------|---------|
| `(3) WhatsApp` | 3 unread messages, sender unknown |
| `(2) Adish - WhatsApp` | 2 unread from Adish (chat is active) |
| `WhatsApp` | No unread |
| `Adish - WhatsApp` | Chat open, no new messages |

JARVIS reads this title every 10 seconds via `win32gui.EnumWindows` — no browser automation, no DOM scraping, no extra dependencies.

### Architecture

```
Background thread (every 10s)
    ↓
WhatsAppIntelligence.get_unread_chats()
  → win32gui scans all visible windows
  → finds title containing "WhatsApp"
  → parses "(N)" badge from title
    ↓
New message? (not in _seen set)
    ↓
WhatsAppIntelligence.handle_new_message(chat)
  → Is there already a pending reply? → skip
  → jarvis_say("{name} sent a message.")
  → jarvis_say("They said: {msg}")  ← skipped in PRIVACY_MODE
  → generate_reply(name, msg)
      → check _PERSONAL_REPLIES dict first
      → fallback: ChatManager.generate_ai_response()
  → set _pending_reply + _pending_timestamp
  → jarvis_say("Suggested reply: ... say 'send it' to confirm.")
    ↓
User types "send it"
    ↓
Layer -1 intercept in handle_command()
  → WhatsAppIntelligence.handle_confirmation(cmd)
  → expiry check (60 seconds)
  → WhatsAppMessenger.send(name, message)  ← existing verified sender
  → clear _pending_reply
```

### Safety Rules

| Rule | Detail |
|------|--------|
| No auto-send | Every reply requires explicit confirmation |
| One pending at a time | New messages ignored until current reply is resolved |
| 60-second expiry | Pending reply auto-clears after 60s |
| Contact verification | Uses `WhatsAppMessenger.send()` which verifies header ≥ 55% match |
| Thread-safe | `threading.Lock` protects `_pending_reply` state |
| Silent on no WA | If WhatsApp Web isn't open, monitor silently retries next cycle |

### Personalised Quick Replies

For known contacts, JARVIS skips AI generation and uses a preset reply:

```python
_PERSONAL_REPLIES = {
    "mishwa": "hey 😄 what's up?",
    "adish":  "bhai aa ja 😂",
}
```

Add your own contacts in `WhatsAppIntelligence._PERSONAL_REPLIES` in `jarvis.py`.

### Privacy Mode

When `WhatsAppIntelligence.PRIVACY_MODE = True`, JARVIS announces the sender but does **not** read the message text aloud. The suggestion is still generated and shown.

```python
# Enable in jarvis.py
WhatsAppIntelligence.PRIVACY_MODE = True
```

### Configuration

| Setting | Default | Description |
|---------|---------|-------------|
| `PRIVACY_MODE` | `False` | Suppress reading message text aloud |
| `REPLY_EXPIRY_SECS` | `60` | Seconds before pending reply expires |
| `POLL_INTERVAL_SECS` | `10` | How often to check for new messages |
| `_PERSONAL_REPLIES` | `{mishwa, adish}` | Contact-specific quick replies |

### Failure Handling

| Failure | Behaviour |
|---------|-----------|
| WhatsApp Web not open | Silent retry next poll cycle |
| No unread badge in title | Nothing happens |
| AI reply generation fails | Notify only, no suggestion |
| Send fails (contact mismatch) | Error message, pending cleared |
| Reply expired | Cleared silently, message shown on next command |

### Code Locations

| Component | Location |
|-----------|----------|
| `WhatsAppIntelligence` class | `jarvis.py` — before `JarvisEngine` |
| Monitor thread launch | `JarvisEngine.__init__()` |
| Confirmation intercept | `JarvisEngine.handle_command()` — Layer -1 |
| `WhatsAppMessenger.send()` | `jarvis.py` — `WhatsAppMessenger` class |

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

**Last updated:** 2026-05-04
