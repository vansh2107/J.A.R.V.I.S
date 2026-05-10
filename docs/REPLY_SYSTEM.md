# Reply System

Unified documentation for all platform-specific messaging integrations in JARVIS.

---

## Action Context Integration

The Reply System is integrated with the **Action Context Memory** system. When JARVIS suggests a reply, it registers a `PendingAction` so follow-up commands resolve instantly:

```
JARVIS: Suggested reply to Jilay Sg: "Etlu thi khabar padi che" — say 'send it' to confirm.
> send it
JARVIS: Reply sent to Jilay Sg.
```

This works because Layer -1A in `handle_command` checks `action_ctx` before anything else. See [Action Context](ACTION_CONTEXT.md) for full details.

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
| `send this` / `send that` | Send the pending reply |
| `send reply` | Send the pending reply |
| `yes send` / `confirm send` / `send now` | Send the pending reply |
| `do it` / `go ahead` / `proceed` | Send the pending reply |
| `yes` / `yeah` / `sure` / `confirm` | Send (only when pending reply exists) |
| `don't send` / `cancel reply` | Discard the pending reply |
| `never mind` / `forget it` / `abort` | Discard the pending reply |
| `no` / `cancel` | Discard (only when pending reply exists) |

These are intercepted at **Layer -1A** (action context) — before WhatsApp confirmation, before logout detection, before everything else in `handle_command`.

### Detection Method

JARVIS uses the **Windows Notification Listener API** (`winsdk`) as the primary detection method, with Chrome title polling as an automatic fallback.

#### Primary: Windows Notification Listener

| Property | Detail |
|----------|--------|
| Library | `winsdk` — `UserNotificationListener` |
| Latency | ~0–1 second (event-driven, no polling) |
| Works when | Chrome minimised, background, any state |
| Reads | Sender name + full message text from toast |
| Requires | Windows 10 1803+, notification access granted |

On first run, Windows shows a one-time consent prompt. Once granted, JARVIS receives a `notification_changed` event the instant a WhatsApp toast appears.

#### Fallback: Chrome Title Polling

If `winsdk` is unavailable or access is denied, JARVIS falls back to reading the Chrome window title every 2 seconds:

| Title format | Meaning |
|-------------|---------|
| `(3) WhatsApp` | 3 unread messages, sender unknown |
| `(2) Adish - WhatsApp` | 2 unread from Adish (chat is active) |
| `WhatsApp` | No unread |

Uses count-delta detection — fires only when the unread count increases, resets cleanly when messages are read.

### Architecture

```
JarvisEngine.__init__()
  → self.whatsapp_intelligence = WhatsAppIntelligence()
  → threading.Thread(target=monitor_loop, daemon=True).start()
    ↓
monitor_loop() tries notification listener first:
    ↓
whatsapp_listener.listen_notifications(callback)
  → UserNotificationListener.current
  → request_access_async() → ALLOWED?
      ├─ YES → register notification_changed event
      │        scan existing notifications (initial pass)
      │        wait for change event (or 5s timeout)
      │        on change → scan → find new WhatsApp toasts
      │            → extract sender + message from ToastGeneric binding
      │            → callback(sender, message)
      │                → handle_new_message(sender, message)
      │                    → pending reply check (1 at a time)
      │                    → jarvis_say("{sender} sent you a message.")
      │                    → jarvis_say("They said: {message}")
      │                    → generate_reply(sender, message)
      │                    → set _pending_reply + _pending_timestamp
      │                    → jarvis_say("Suggested reply: ...")
      └─ NO  → fall back to title polling (2s interval)
    ↓
User types "send it"
    ↓
Layer -1: handle_confirmation("send it") → True (consumed)
  → expiry check (60s)
  → WhatsAppMessenger.send(name, message)
  → _pending_reply = None
```

### Limitations

| Limitation | Detail |
|-----------|--------|
| Grouped notifications | WhatsApp may send "3 new messages" instead of individual texts |
| Dismissed toasts | Once dismissed from Action Center, content cannot be retrieved |
| Chrome Web vs App | Works for both WhatsApp Web (Chrome) and WhatsApp Desktop app |
| Message content | Only available via notification — JARVIS cannot read chat history |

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
| `POLL_INTERVAL_SECS` | `2` | Fallback polling interval (used only if winsdk unavailable) |
| `_PERSONAL_REPLIES` | `{mishwa, adish}` | Contact-specific quick replies (skip AI) |

### Failure Handling

| Failure | Behaviour |
|---------|-----------|
| `winsdk` not installed | Auto-falls back to title polling |
| Notification access denied | Auto-falls back to title polling |
| WhatsApp Web not open (polling) | Resets count, retries next cycle |
| Grouped notification ("3 new messages") | Notifies with count, generates generic reply |
| AI reply generation fails | Notify only, no suggestion |
| Send fails (contact mismatch) | Error message, pending cleared |
| Reply expired | Cleared silently, message shown on next command |

### Implementation Details

The Reply System is now integrated into the Multi-Agent Architecture via the **NotificationAgent**.

| Component | Location |
|-----------|----------|
| `whatsapp_listener.py` | Windows Notification Listener service |
| `modules/whatsapp.py` | Core WhatsApp messaging logic |
| `agents/notification_agent.py` | Agent orchestrating the reply flow |

---

## 🤖 Multi-Agent Integration

- **NotificationAgent**: Monitors incoming messages and coordinates suggestions.
- **ActionAgent**: Executes browser automation for sending.
- **ReasoningAgent**: Generates intelligent reply suggestions.

---

**Last updated:** 2026-05-09
