# Action Context Memory

JARVIS maintains a structured, expiry-aware action memory so follow-up commands like "send it", "open it", "play that", and "close it" resolve instantly — no AI call, no clarification.

---

## The Problem It Solves

Without action context, JARVIS behaves like a stateless chatbot:

```
JARVIS: Suggested reply to Jilay Sg: "Etlu thi khabar padi che" — say 'send it' to confirm.
> send it
JARVIS: What do you want me to send?   ← WRONG
```

With action context:

```
JARVIS: Suggested reply to Jilay Sg: "Etlu thi khabar padi che" — say 'send it' to confirm.
> send it
JARVIS: Reply sent to Jilay Sg.        ← CORRECT
```

---

## Architecture

```
modules/action_context.py
├── ActionType          — enum of all action categories
├── PendingAction       — structured executable record
├── SessionContext      — live session state (app, media, chat, file, URL)
├── ReferenceResolver   — maps vague phrases to categories
└── ActionContextManager— singleton store + resolver (action_ctx)
```

---

## Action Types

| Type | Example trigger |
|---|---|
| `WHATSAPP_REPLY` | JARVIS suggests a reply → "send it" |
| `TASK_CONFIRMATION` | "task 1 is done" → "yes" |
| `APP_LAUNCH` | "open spotify" → "open it again" |
| `FILE_OPEN` | "open jarvis.py" → "open it" |
| `MEDIA_PLAY` | "play lofi" → "play it" / "play that" |
| `MEDIA_CONTROL` | pause/resume context |
| `BROWSER_TARGET` | "open github.com" → "open it" |
| `SEARCH_QUERY` | last search → "search that again" |
| `TASK_CONFIRMATION` | task deletion confirmation |
| `AUTOMATION_CONFIRM` | routine/schedule confirmation |
| `CALL_REQUEST` | call context |
| `DOWNLOAD_ACTION` | download confirmation |

---

## Expiry Times

Each action type expires after a different window:

| Type | Expires |
|---|---|
| `WHATSAPP_REPLY` | 2 minutes |
| `TASK_CONFIRMATION` | 2 minutes |
| `MEDIA_PLAY` | 10 minutes |
| `APP_LAUNCH` / `FILE_OPEN` | 5 minutes |
| `BROWSER_TARGET` | 5 minutes |
| `CALL_REQUEST` | 1 minute |
| `MEDIA_CONTROL` | 1 minute |

When a pending action expires, it is archived to history and the slot is freed.

---

## Follow-Up Resolution

Layer -1A in `handle_command` runs **before** any other handler — before WhatsApp confirmation, before AI routing:

```
User input
    │
    ▼
Layer -1A: action_ctx.resolve(cmd)
    │
    ├── "confirm"  → execute pending action directly
    ├── "cancel"   → clear pending, confirm cancellation
    ├── "play_it"  → replay last media
    ├── "open_it"  → reopen last URL / file / app
    ├── "close_it" → close active app
    └── "reply_it" → prompt for message to last sender
    │
    ▼ (if none matched)
Layer -1: WhatsApp confirmation
    ▼
Layer -1c: Task deletion confirmation
    ▼
... normal routing
```

### Confirm phrases (always match when pending action exists)

```
send it   send this   send that   do it   go ahead   proceed
send reply   yes send   confirm send   send now   confirm it
```

### Ambiguous phrases (only match when pending action exists AND command is exact)

```
yes   yeah   yep   sure   confirm   ok   okay
```

### Cancel phrases

```
don't send   cancel reply   never mind   forget it   abort
cancel it   cancel that
```

### Play it

```
play it   play that   play this   play again
play the song   play the video   resume that
```

### Open it

```
open it   open that   open this   open again
launch it   start it   reopen it
```

### Close it

```
close it   close this   close that   close the app
shut it   exit it
```

### Reply to him/her

```
reply to him   reply to her   reply to them
reply back   reply to it
```

---

## Session Context

The `SessionContext` tracks live state updated by multiple subsystems:

| Field | Updated by |
|---|---|
| `active_app` | Context engine `AppChanged` event |
| `active_browser_tab` | Context engine `BrowserTabChanged` event |
| `active_media` | Play song handler |
| `active_media_url` | YouTube subscription handler |
| `last_opened_url` | Open URL handler |
| `last_opened_file` | File open handler |
| `last_sender` | WhatsApp intelligence |
| `active_chat` | WhatsApp intelligence |
| `last_search_query` | Web search handler |

---

## Priority Rules

When a new pending action arrives while one already exists:

1. If the existing action is **expired** → replace it
2. If the existing action is a high-priority confirmation (`WHATSAPP_REPLY`, `TASK_CONFIRMATION`, `AUTOMATION_CONFIRM`) and the incoming action has lower priority → **keep existing**
3. Otherwise → replace with the newer action (newer context wins)

This means: if JARVIS suggested a WhatsApp reply and you then open an app, "send it" still refers to the WhatsApp reply — not the app.

---

## WhatsApp Reply Flow

```
1. New WhatsApp message arrives
2. WhatsAppIntelligence.handle_new_message() generates AI reply
3. action_ctx.set_pending(PendingAction(
       type=WHATSAPP_REPLY,
       target="Jilay Sg",
       payload={"message": "Etlu thi khabar padi che"},
       execute_fn=WhatsAppMessenger.send,
   ))
4. action_ctx.update_ctx(last_sender="Jilay Sg")
5. JARVIS announces: "Suggested reply — say 'send it' to confirm."

6. User: "send it"
7. Layer -1A: action_ctx.resolve("send it") → ("confirm", action, 0.98)
8. action.execute() → WhatsAppMessenger.send("Jilay Sg", "Etlu thi khabar padi che")
9. action_ctx.clear_pending()
10. JARVIS: "Reply sent to Jilay Sg."
```

---

## Status Command

```
> context status
> pending action
> what's pending
```

Output example:
```
Pending: WHATSAPP_REPLY → Jilay Sg (14.3s old)
Active app: brave
Active media: lofi hip hop
Last sender: Jilay Sg
```

---

## Implementation

| File | Role |
|---|---|
| `modules/action_context.py` | Full system + singleton `action_ctx` |
| `jarvis.py` | Layer -1A intercept, all `action_ctx.set_pending()` / `update_ctx()` calls |
| `modules/whatsapp_listener.py` | Triggers `handle_new_message` which registers pending reply |
