# YouTube Subscription Updates

JARVIS monitors your subscribed YouTube channels using **RSS feeds** (via `feedparser`) — no API key, no quota, no Google Cloud account required. New videos are announced on startup and checked every 30 minutes in the background while JARVIS is running.

---

## How It Looks

```
[Startup — new videos found while offline]

JARVIS: Boss, you have 2 new videos while you were away.
JARVIS: Boss, you have new video 'GTA 6 Gameplay - First Look' from TechnoGamerzOfficial.
JARVIS: Boss, you have new video 'iPhone 16 Pro Max Review!' from TechBurner.
JARVIS: Say 'play it' to watch the first one, Boss.

> play it
JARVIS: Opening 'GTA 6 Gameplay - First Look' by TechnoGamerzOfficial, Boss.
[YouTube opens with the video]
```

```
[Real-time — new video detected while JARVIS is running]

JARVIS: New video detected: 'New Song 2026' from Sidhu Moosewala.
JARVIS: Say 'play it' to watch the first one, Boss.
```

```
[No new videos at startup]

[Silent — no message shown]
```

---

## Setup

### Step 1 — Install feedparser

```bash
pip install feedparser==6.0.11
```

Already included in `requirements.txt`. Run `pip install -r requirements.txt` to install everything at once.

---

### Step 2 — Get Channel IDs with RSSextractor.py

Every YouTube channel has a unique **channel ID** that starts with `UC` (e.g. `UCo8bcnLyZH8tBIH9V1mLgqQ`). JARVIS needs these IDs — not channel names or URLs — to fetch the RSS feed.

`RSSextractor.py` is a standalone tool included in the project that extracts the correct ID from any YouTube URL format automatically.

#### How to use it

**1. Open `RSSextractor.py` and edit the `channels` list at the bottom:**

```python
channels = [
    "https://www.youtube.com/@TechnoGamerzOfficial",
    "https://www.youtube.com/@TechBurner",
    "https://www.youtube.com/@SidhuMoosewalaOfficial",
    # Add as many as you want — any URL format works
]
```

**2. Run the script:**

```bash
python RSSextractor.py
```

**3. Read the output:**

```
============================================================
  JARVIS — YouTube Channel ID Extractor
============================================================

[1/3] Processing: https://www.youtube.com/@TechnoGamerzOfficial
  ✔  Channel : TechnoGamerzOfficial
     ID      : UCo8bcnLyZH8tBIH9V1mLgqQ
     RSS     : https://www.youtube.com/feeds/videos.xml?channel_id=UCo8bcnLyZH8tBIH9V1mLgqQ

[2/3] Processing: https://www.youtube.com/@TechBurner
  ✔  Channel : TechBurner
     ID      : UCldiyVKQMpFBMiMkMEYFnEg
     RSS     : https://www.youtube.com/feeds/videos.xml?channel_id=UCldiyVKQMpFBMiMkMEYFnEg

[3/3] Processing: https://www.youtube.com/@SidhuMoosewalaOfficial
  ✔  Channel : Sidhu Moosewala
     ID      : UCbmNph6atAoGfqLoCL_duAg
     RSS     : https://www.youtube.com/feeds/videos.xml?channel_id=UCbmNph6atAoGfqLoCL_duAg

============================================================
  Done — 3 succeeded, 0 failed
============================================================

Copy these IDs into memory.json → youtube_channels:

  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",   // TechnoGamerzOfficial
    "UCldiyVKQMpFBMiMkMEYFnEg",   // TechBurner
    "UCbmNph6atAoGfqLoCL_duAg",   // Sidhu Moosewala
  ]
```

**4. Copy the IDs into `memory.json`** (see Step 3 below).

#### Supported URL formats

| Format | Example |
|--------|---------|
| Handle URL | `https://www.youtube.com/@TechnoGamerzOfficial` |
| Direct channel URL | `https://www.youtube.com/channel/UCo8bcnLyZH8tBIH9V1mLgqQ` |
| Video URL | `https://www.youtube.com/watch?v=dQw4w9WgXcQ` |
| Short video URL | `https://youtu.be/dQw4w9WgXcQ` |
| Legacy custom URL | `https://www.youtube.com/c/ChannelName` |

#### How RSSextractor.py works internally

```
Input URL
    │
    ├─ STEP 1: Is it a /channel/UC... URL?
    │       └─ YES → extract ID from path → validate via RSS → return
    │
    ├─ STEP 2: Is it a video URL? (watch?v= or youtu.be/)
    │       └─ YES → call YouTube oEmbed API (free, no key)
    │                → get author_url → extract channel ID → return
    │
    └─ STEP 3: Handle / custom URL (@username or /c/Name)
            └─ Fetch channel page HTML
               → search for "externalId":"UC..." in page source
               → validate via RSS → return

validate_channel(id):
    feedparser.parse(RSS_URL) → len(entries) > 0 → True/False
```

- **Step 1** is instant — no HTTP request needed.
- **Step 2** uses YouTube's free oEmbed endpoint (no API key).
- **Step 3** fetches the channel page HTML and parses it — works for all `@handle` URLs.
- A **1.5-second delay** is added between channels to avoid hammering YouTube.

---

### Step 3 — Add Channel IDs to memory.json

Open `memory.json` and paste the IDs into the `youtube_channels` list:

```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",
    "UCldiyVKQMpFBMiMkMEYFnEg",
    "UCbmNph6atAoGfqLoCL_duAg"
  ]
}
```

No restart needed — changes take effect on the next JARVIS launch.

> **Tip:** To add more channels later, just run `RSSextractor.py` again with the new URLs and append the IDs to the list.

---

## Commands

| Command | Action |
|---------|--------|
| `play it` | Open the first announced video on YouTube |
| `play the video` | Same as above |
| `play first` | Same as above |
| `play the first one` | Same as above |
| `yes play it` | Same as above |
| `open it` | Same as above |

These are intercepted at **Layer -1b** — before all other command routing — so they always work immediately after an announcement.

---

## Behaviour

| Scenario | Result |
|----------|--------|
| New videos found at startup | Announces up to 3, marks all as seen |
| New videos found during runtime | Announces up to 3, marks all as seen |
| No new videos | Silent — no message |
| No channels configured | Silent — no message |
| Network failure | Silent — logged at DEBUG level, no crash |
| Malformed RSS feed | Silent — logged at DEBUG level, no crash |
| Same video seen before | Never announced again |

---

## Startup Sequence

YouTube catch-up runs **after** the boot UI and **before** the daily briefing:

```
Boot UI  (greeting + SYSTEM ONLINE)
    ↓
run_youtube_catchup()          ← offline catch-up, startup=True phrasing
    ↓
run_briefing()                 ← weather / news / trends
    ↓
youtube_watcher thread starts  ← real-time polling, every 30 minutes
```

---

## Background Watcher

A daemon thread polls all channels every **30 minutes** while JARVIS is running:

```python
threading.Thread(
    target=YouTubeSubscriptions.youtube_watcher,
    args=(memory,),
    daemon=True
).start()
```

Each cycle: `check_new_uploads()` → `notify_new_videos()` → `update_memory()`.  
If no new videos are found, the watcher stays completely silent.

---

## Memory Schema

Three fields in `memory.json`:

```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ"
  ],
  "youtube_seen_videos": [
    "dQw4w9WgXcQ",
    "9bZkp7q19f0"
  ],
  "last_youtube_check": "2026-05-05 14:32:11"
}
```

| Field | Type | Purpose |
|-------|------|---------|
| `youtube_channels` | `list[str]` | Channel IDs to monitor |
| `youtube_seen_videos` | `list[str]` | Video IDs already announced — never shown again |
| `last_youtube_check` | `str` | ISO timestamp of last successful check |

`youtube_seen_videos` is capped at **500 entries** (oldest removed first when exceeded).

> **To reset and re-announce all videos:** clear `youtube_seen_videos` to `[]` in `memory.json`.

---

## RSS Feed Details

| Property | Value |
|----------|-------|
| Feed URL | `https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID` |
| Format | YouTube Atom feed (parsed by `feedparser`) |
| Entries fetched per channel | Latest 3 per cycle |
| Delay between channels | 1 second |
| Request timeout | 10 seconds per channel |
| API key required | **No** |
| Quota limits | **None** |

---

## Technical Reference

### YouTubeSubscriptions Class

```python
# Fetch latest videos for one channel via RSS
YouTubeSubscriptions.get_latest_videos(channel_id: str) -> list
# Returns: [{"id", "title", "link", "channel"}, ...]

# Fetch all channels, return only unseen videos, update memory in-place
YouTubeSubscriptions.check_new_uploads(memory) -> list

# Announce new videos
# startup=True  → "Boss, you have new video …"  (offline catch-up)
# startup=False → "New video detected: …"        (real-time)
YouTubeSubscriptions.notify_new_videos(new_videos: list, startup: bool = False)

# Persist youtube_seen_videos + last_youtube_check to memory.json
YouTubeSubscriptions.update_memory(memory)

# Intercept "play it" etc. — opens first pending video in browser
YouTubeSubscriptions.handle_play_it(cmd_lower: str) -> bool

# Background loop — polls every 1800 seconds (30 min)
YouTubeSubscriptions.youtube_watcher(memory, interval: int = 1800)

# Compat wrapper: check_new_uploads → notify → update_memory
YouTubeSubscriptions.show_updates(memory) -> bool
```

### Video Dict Structure

```python
{
    "id":      "dQw4w9WgXcQ",
    "title":   "Never Gonna Give You Up",
    "link":    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "channel": "Rick Astley"
}
```

### RSSextractor.py Functions

```python
# Master extractor — tries all 3 strategies, returns UC... ID or None
get_channel_id(url: str) -> str | None

# Strategy 1 — direct /channel/UC... URL
extract_from_channel_url(url: str) -> str | None

# Strategy 2 — video URL via oEmbed API
extract_from_video_url(url: str) -> str | None

# Strategy 3 — handle/@username via HTML scraping
extract_from_handle_url(url: str) -> str | None

# Validate a channel ID by checking its RSS feed
validate_channel(channel_id: str) -> bool

# Process a list of URLs and print results
run(channels: list)
```

---

## Troubleshooting

| Problem | Cause | Fix |
|---------|-------|-----|
| No announcements at startup | No channels in `youtube_channels` | Run `RSSextractor.py` and add IDs |
| RSSextractor returns "Failed" | YouTube blocked the request | Wait 30 seconds and retry |
| Channel ID not working | Wrong format or private channel | Re-run `RSSextractor.py` to get correct ID |
| All videos already seen | `youtube_seen_videos` has them | Clear the list in `memory.json` to reset |
| Feed returns empty | Channel has no public videos | Verify channel is public on YouTube |
| Network error | No internet | JARVIS continues silently, retries next cycle |

---

## 🤖 Multi-Agent Integration

The YouTube Subscription system is now managed by the **WorkflowAgent** and **ActionAgent**.

- **WorkflowAgent**: Coordinates background polling and startup catch-up sequences.
- **ActionAgent**: Handles the `play it` command and physical browser automation for opening videos.
- **NotificationAgent**: Formats and delivers the video alerts via voice and HUD.
- **MemoryAgent**: Tracks `youtube_seen_videos` and channel IDs in `memory.json`.

---

## Storage & Implementation

- **Logic**: `modules/youtube.py` and `agents/workflow_agent.py`
- **RSS**: Managed via `feedparser` in background daemon threads.
- **Agent**: `agents/workflow_agent.py`

---

## Configuration

Channel IDs and seen-video caps are managed in `memory.json` and handled by the `MemoryAgent`.

---

**See also:**
- [Architecture](ARCHITECTURE.md) — Multi-agent coordination flow
- [Daily Briefing](DAILY_BRIEFING.md) — Full startup sequence
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Daily tracking system managed by MemoryAgent
