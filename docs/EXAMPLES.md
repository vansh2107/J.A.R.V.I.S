# JARVIS — Real-World Examples

Practical examples covering every feature. Each section shows exact input and expected output.

- [Media & Music](#media--music)
- [App & Website Control](#app--website-control)
- [Conversational Continuity](#conversational-continuity)
- [File & Folder Opening](#file--folder-opening)
- [Translation](#translation)
- [Data Analysis](#data-analysis)
- [WhatsApp Messaging](#whatsapp-messaging)
- [Vision System](#vision-system)
- [Routines](#routines)
- [Scheduling](#scheduling)
- [Behavior Tracking](#behavior-tracking)
- [Daily Briefing](#daily-briefing)
- [Task Reminder](#task-reminder)
- [YouTube Subscriptions](#youtube-subscriptions)
- [Proactive Intelligence](#proactive-intelligence)
- [Suggestion Engine](#suggestion-engine)

---

## Media & Music

```
> play halka halka
JARVIS: Playing your favourite, 'halka halka'. Good choice, Boss.
[YouTube opens, video plays, window minimizes]

> play sawaal on brave
JARVIS: Playing 'sawaal', Boss.
[Brave opens YouTube, video plays]

> pause
JARVIS: Pausing playback, Boss.

> next
JARVIS: Skipping to next track, Boss.

> play lofi on spotify
JARVIS: Playing 'lofi', Boss.
[Spotify opens or reuses existing session]
```

---

## App & Website Control

```
> open kiro app
JARVIS: Opening Kiro locally, Boss.

> open instagram app
JARVIS: Opening Instagram, Boss.
[Opens https://www.instagram.com in Chrome]

> open github.com/user/repo
JARVIS: Opening https://github.com/user/repo, Boss.

> open whatsapp on chrome
JARVIS: Opening WhatsApp, Boss.
[Opens WhatsApp Web in Chrome]

> close chrome
JARVIS: Closing Chrome, Boss.

> close youtube
JARVIS: Closing YouTube, Boss.
[Closes YouTube tab, not the whole browser]

> close tab
JARVIS: Closing current tab, Boss.

> go to kiro
JARVIS: Switching to Kiro, Boss.
[Focuses existing Kiro window]
```

---

## Conversational Continuity

JARVIS maintains dialogue state, resolves references (this, that, it), and handles interruptions.

#### Reference Resolution & Context Carry-forward
```
> search for 'Interstellar' on youtube
JARVIS: Showing results for 'Interstellar' on YouTube, Boss.

> play it
JARVIS: Playing 'Interstellar' on YouTube, Boss.
[Resolves 'it' to 'Interstellar' from previous turn]

> close it
JARVIS: Closing YouTube, Boss.
[Resolves 'it' to active app/context]
```

#### Intent Correction
```
> open spotify
JARVIS: Opening Spotify...
> no wait, youtube
JARVIS: Cancelling Spotify... Opening YouTube, Boss.
```

#### Interruption & Resumption
```
> compose an email to John
JARVIS: Sure, what's the subject?
> wait, what time is it?
JARVIS: It's 10:30 PM.
JARVIS: Resuming your email to John... What's the subject?
```

#### Vision Continuity
```
> what's on my screen?
JARVIS: I see a VS Code window and a Spotify popup.
> close that popup
JARVIS: Closing the Spotify popup, Boss.
```

---

---

## File & Folder Opening

```
> open jarvis.py
JARVIS: Found jarvis.py in ~/Desktop. Opening now, Boss.

> open resume.pdf
JARVIS: Found resume.pdf in ~/Documents. Opening now, Boss.

> open downloads
JARVIS: Opening folder: Downloads, Boss.

> open d drive
JARVIS: Opening folder: D:\, Boss.

> open jarvis docx
JARVIS: Found 2 matches. Opening the most recent one, Boss.
        Found jarvis.docx in ~/Desktop. Opening now, Boss.
```

---

## Translation

```
> translate hola
JARVIS: "hola" in English is "hello"

> translate hello to hindi
JARVIS: "hello" in Hindi is "नमस्ते"

> translate नमस्ते to french
JARVIS: "नमस्ते" in French is "Bonjour"

> translate good morning to japanese
JARVIS: "good morning" in Japanese is "おはようございます"
```

---

## Data Analysis

```
> analyze sales.csv
JARVIS: Dataset: 120 rows, 5 columns.
JARVIS: Revenue: avg=45000.0, max=90000, min=10000
JARVIS: Units: avg=320.5, max=800, min=50
JARVIS: Chart saved: C:\...\chart.png
JARVIS: Predicted next Revenue: 47250.0
[chart.png opens automatically]

> analyze report.xlsx
JARVIS: Dataset: 365 rows, 6 columns.
JARVIS: Amount: avg=1250.5, max=8500, min=50
JARVIS: Chart saved: C:\...\chart.png
JARVIS: Predicted next Amount: 1380.25
```

---

## WhatsApp Messaging

### Manual Send

```
> reply to mishwa on whatsapp that hi this is JARVIS
JARVIS: Opening WhatsApp Web for Mishwa, Boss.
JARVIS: Message sent to Mishwa, Boss.

> reply to adish that laale aaja niche FF khelne
JARVIS: Opening WhatsApp Web for Adish, Boss.
JARVIS: Message sent to Adish, Boss.

> send message to mom on whatsapp that reached home
JARVIS: Opening WhatsApp Web for Mom, Boss.
JARVIS: Message sent to Mom, Boss.
```

---

### WhatsApp Message Intelligence

JARVIS monitors WhatsApp Web in the background every 10 seconds. When new messages arrive, it notifies you and suggests a reply. You confirm or cancel — nothing is ever sent automatically.

#### Scenario 1 — Confirm and send

```
[Background — JARVIS detects unread badge in Chrome title: "(3) Adish - WhatsApp"]

JARVIS: Adish sent 3 new messages.
JARVIS: Suggested reply to Adish: "bhai aa ja 😂"  —  say 'send it' to confirm.

> send it
JARVIS: Message sent, Boss.
```

#### Scenario 2 — Cancel the suggestion

```
[Background — JARVIS detects: "(1) WhatsApp"]

JARVIS: Someone sent you a message.
JARVIS: Suggested reply: "on my way!"  —  say 'send it' to confirm.

> cancel
JARVIS: Reply cancelled, Boss.
```

#### Scenario 3 — Personalised quick reply (no AI needed)

```
[Background — JARVIS detects: "(2) Mishwa - WhatsApp"]

JARVIS: Mishwa sent 2 new messages.
JARVIS: Suggested reply to Mishwa: "hey 😄 what's up?"  —  say 'send it' to confirm.

> send it
JARVIS: Message sent, Boss.
```

#### Scenario 4 — Reply expires before confirmation

```
JARVIS: Adish sent you a message.
JARVIS: Suggested reply to Adish: "coming soon"  —  say 'send it' to confirm.

[60 seconds pass — no response]

> open youtube
JARVIS: The reply suggestion expired. Ask me again if you want to respond.
JARVIS: Opening YouTube, Boss.
[Command routes normally after expiry message]
```

#### Scenario 5 — New message arrives while one is pending

```
JARVIS: Adish sent you a message.
JARVIS: Suggested reply to Adish: "bhai aa ja 😂"  —  say 'send it' to confirm.

[Mishwa also sends a message — JARVIS ignores it until Adish reply is resolved]

> send it
JARVIS: Message sent, Boss.
[Now free to detect Mishwa's message on next poll]
```

#### Scenario 6 — WhatsApp Web not open

```
[Background — Chrome has no WhatsApp tab]
[Monitor silently skips, retries in 10 seconds — no notification, no error]
```

#### Scenario 7 — No reply suggestion available

```
JARVIS: Someone sent you a message.
JARVIS: No reply suggestion available. Open WhatsApp to respond, Boss.
[AI generation failed — notification only, no pending reply set]
```

#### All confirmation phrases

```
send it          → send the pending reply
send reply       → send the pending reply
yes send         → send the pending reply
confirm send     → send the pending reply
send now         → send the pending reply

cancel           → discard the pending reply
don't send       → discard the pending reply
discard          → discard the pending reply
```

---

## Information Queries

### Real-Time Queries (live data always fetched + sources always opened)

```
> what's the current score between GT vs PBKS
JARVIS: Let me get that for you, Boss...
JARVIS: GT are currently 145/3 in 16 overs against PBKS.
[Google Sports + CREX open automatically]

> which ipl match today
JARVIS: Let me get that for you, Boss...
JARVIS: MI vs LSG is scheduled at 7:30 PM IST today at Wankhede.
[Google Sports + CREX open automatically]

> weather in ahmedabad
JARVIS: Let me get that for you, Boss...
JARVIS: Hot and sunny in Ahmedabad, 38°C. Feels like 41°C.
[Google opens automatically — shows live weather card]

> bitcoin price today
JARVIS: Let me get that for you, Boss...
JARVIS: Bitcoin is currently trading at $62,450 USD, up 2.3% today.
[Google Finance + Google open automatically]

> bengal elections 2026
JARVIS: Let me get that for you, Boss...
JARVIS: [AI summary of latest election news]
[Google News + Google open automatically]
```

### When live data is unavailable

```
> what's the score of RR vs DC
JARVIS: Let me get that for you, Boss...
JARVIS: Couldn't verify live data right now, Boss. Opening sources for you.
[Google Sports + CREX open automatically — user can check directly]
```

### Factual Queries (answered inline, no browser)

```
> capital of france
JARVIS: Paris.
[No browser opened — stable factual answer]

> what is black hole
JARVIS: [Explanation]
[Google + YouTube open]

> petrol pumps near gota
JARVIS: [AI answer]
[Google Maps opens with nearby results]
```

---

## Routines

```
> set routine work mode
JARVIS: Creating routine 'Work Mode'. Enter commands one by one.
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > open kiro
  Step 4 > done
JARVIS: Routine 'Work Mode' created with 3 steps, Boss.

> activate work mode
JARVIS: Starting routine: Work Mode, Boss.
  Step 1: Open brave
  Step 2: Play lofi hip hop
  Step 3: Open kiro
JARVIS: Routine completed, Boss.

> list routines
JARVIS: Saved routines:
  • Work Mode — 3 step(s)

> add "open discord" to routine work mode
JARVIS: Added new step 'open discord' to Work Mode, Boss.

> remove "lofi" from routine work mode
JARVIS: Removed step 'play lofi hip hop' from Work Mode, Boss.

> delete routine work mode
JARVIS: Routine 'Work Mode' deleted successfully, Boss.
```

---

## Scheduling

```
> schedule play lofi everyday at 21:00
JARVIS: Scheduled daily at 21:00, Boss.

> schedule activate work mode weekdays at 9:00
JARVIS: Scheduled for weekdays at 09:00, Boss.

> schedule open youtube saturday at 12:15
JARVIS: Scheduled for SAT at 12:15, Boss.

> list scheduled
JARVIS: Scheduled JARVIS tasks:
  • JARVIS_play_lofi
  • JARVIS_activate_work_mode

> delete scheduled play lofi
JARVIS: Scheduled task 'play lofi' deleted, Boss.
```

---

## Volume & System

```
> increase volume 20
JARVIS: Volume increased, Boss.

> decrease volume 10
JARVIS: Volume decreased, Boss.

> set volume 50
JARVIS: Volume adjusted, Boss.

> mute
JARVIS: [Voice stops immediately]
[Terminal prints: Voice muted, Boss.]

> unmute
JARVIS: Voice restored, Boss.
```

---

## Screenshot

```
> take screenshot
JARVIS: Screenshot captured, Boss. Saved as screenshot_2026-05-06_14-32-11.png
[HUD hidden → screen captured → HUD restored → file saved to screenshots/]

> capture screen
JARVIS: Screenshot captured, Boss. Saved as screenshot_2026-05-06_14-33-05.png

> screenshot this
JARVIS: Screenshot captured, Boss. Saved as screenshot_2026-05-06_14-34-22.png
```

The JARVIS HUD overlay is automatically excluded from every screenshot.  
Files are saved in `screenshots/` with timestamp filenames.

---

## Behavior & Daily Briefing

```
[First launch of the day]
JARVIS: You are 12 minutes late today, Boss. Noted.
JARVIS: For context, Sir — you primarily use Brave,
        you've played 47 songs in total,
        'halka halka' is your most played track.
JARVIS: Good to see you, Sir. Here's your daily briefing.
JARVIS: Hot and sunny in Ahmedabad, 38°C...
JARVIS: Here are the latest updates: ...
JARVIS: Trending right now: IPL 2026 playoffs...
JARVIS: Boss, you have 2 pending tasks today:
  1. [overdue] finish project report
  2. practice maths

[Logout]
> goodnight jarvis
JARVIS: You are 47 minutes late for sleep, Boss. Don't make a habit of it.
JARVIS: System going offline, good night Boss.
```

---

## Task Reminder

### Setting tasks

```
> set tasks for tomorrow
JARVIS: Alright Boss. Enter tasks one by one. Say "done" when finished.
  Task 1 > work on remonk reminder
  ✓ Added: work on remonk reminder
  Task 2 > practice maths
  ✓ Added: practice maths
  Task 3 > solve data analytics questions
  ✓ Added: solve data analytics questions
  Task 4 > done
JARVIS: Done Boss. 3 tasks scheduled for tomorrow. I will remind you tomorrow.

> set tasks for 09-05-2026
JARVIS: Alright Boss. Enter tasks one by one. Say "done" when finished.
  Task 1 > review pull requests
  ✓ Added: review pull requests
  Task 2 > done
JARVIS: Done Boss. 1 task scheduled for 09-05-2026. I will remind you on 09-05-2026.
```

### Viewing tasks

```
> show tasks
JARVIS: Boss, you have 3 pending tasks today:
  1. [overdue] finish project report
  2. practice maths
  3. solve data analytics questions
```

### Completing a task

```
> task 2 is done
JARVIS: So Boss, "practice maths" is done, right?
        Should I remove it from task reminders?

> yes
JARVIS: Task deleted successfully, Boss.

> task-1 is done
JARVIS: So Boss, "finish project report" is done, right?
        Should I remove it from task reminders?

> no
JARVIS: Alright, task kept, Boss.
```

### No tasks

```
> show tasks
JARVIS: No pending tasks for today, Boss.
```

---

## Post-Execution Suggestions

```
> open whatsapp
JARVIS: Opening WhatsApp, Boss.
JARVIS: You usually follow this with 'open instagram'.

> play sawaal
JARVIS: Playing your favourite, 'sawaal'. Good choice, Boss.
JARVIS: Might I suggest play halka halka?

> which ipl match today
JARVIS: MI vs LSG is scheduled at 7:30 PM IST today.
JARVIS: You may want to check live score.

> weather in ahmedabad
JARVIS: Hot and sunny in Ahmedabad, 38°C.
JARVIS: You may want to check weekly forecast.

> bitcoin price today
JARVIS: Bitcoin is currently at $62,450 USD.
JARVIS: You may want to view detailed chart.

> latest news india
JARVIS: [AI news summary]
JARVIS: You may want to read full article.

> translate hola
JARVIS: "hola" in English is "hello"
[no suggestion — translate has no relevant follow-up]

> analyze sales.csv
JARVIS: Dataset: 120 rows, 5 columns...
[no suggestion — analyze has no relevant follow-up]
```

---

## Query Automation — Command vs Query Distinction

| Input | Type | Action |
|-------|------|--------|
| `open youtube` | command | Opens YouTube homepage |
| `youtube trending videos` | query | Opens Google Search with results |
| `play lofi` | command | Plays lofi on YouTube |
| `best lofi channels` | query | Opens Google + YouTube search |
| `close chrome` | command | Terminates Chrome |
| `chrome alternatives` | query | Opens Google Search |

---

## Voice Input

```
> voice
JARVIS: Adjusting for background noise...
JARVIS: Listening... (Speak now)
[User speaks: "play halka halka"]
JARVIS: Processing...
[Input pre-filled as "play halka halka" — press Enter to execute]
```

---

---

## Vision System

```
> what's on my screen?
JARVIS: You have VS Code open with 'jarvis.py', a browser tab with YouTube, and Spotify in the background.

> read the error message in the terminal
JARVIS: The error says: "IndentationError: expected an indented block at line 42".

> find the 'Submit' button on this page
JARVIS: Found the 'Submit' button at coordinates (450, 720), Boss.

> click the blue icon in the center
JARVIS: Clicking the blue icon at (640, 480), Boss.
[Cursor moves and clicks precisely]

> read the text in this window
JARVIS: The window contains: "Welcome to J.A.R.V.I.S. Multi-Agent System..."
```

---

**See also:**
- [Media Controls](MEDIA_CONTROLS.md)
- [Query Automation](QUERY_AUTOMATION.md)
- [Routines](ROUTINES.md)
- [Scheduling](SCHEDULING.md)
- [Translation](TRANSLATION.md)
- [Data Analysis](DATA_ANALYSIS.md)
- [Daily Briefing](DAILY_BRIEFING.md)
- [Task Reminder](TASK_REMINDER.md)
- [Vision System](VISION_SYSTEM.md)
- [Reply System](REPLY_SYSTEM.md)
- [Suggestion Engine](SUGGESTION_ENGINE.md)
- [Screenshot](SCREENSHOT.md)
