# YouTube Subscription Updates

JARVIS checks your subscribed YouTube channels on the **first launch of each day** and announces any new videos you haven't seen yet. Say `play it` to open the first one immediately.

---

## How It Looks

```
[First launch of the day — channels configured]

JARVIS: Checking your YouTube subscriptions...
JARVIS: You have 3 new videos from your subscriptions.
JARVIS: TechBurner uploaded: iPhone 16 Pro Max Review!
JARVIS: Technogamerz uploaded: GTA 6 Gameplay - First Look
JARVIS: Sidhu Moosewala uploaded: New Song 2026
JARVIS: Say 'play it' to watch the first one, Boss.

> play it
JARVIS: Opening 'iPhone 16 Pro Max Review!' by TechBurner, Boss.
[YouTube opens with the video]
```

```
[No new videos]

JARVIS: No new videos from your subscriptions, Boss.
```

```
[No channels configured or API key missing]

[Silent — no message shown]
```

---

## Setup

### Step 1 — Get a YouTube API Key

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a project (or use an existing one)
3. Enable **YouTube Data API v3**
4. Create an API key under Credentials
5. Add to `.env`:

```
YOUTUBE_API_KEY=your_key_here
```

**Free quota:** 10,000 units/day. Each channel fetch costs ~100 units, so 100 channels/day is well within the free tier.

### Step 2 — Add Channel IDs

Edit `memory.json` and add the channel IDs you want to monitor:

```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",
    "UCldiyVKQMpFBMiMkMEYFnEg",
    "UCbmNph6atAoGfqLoCL_duAg"
  ]
}
```

**Finding a channel ID:**
- Go to the channel page on YouTube
- View page source and search for `"channelId"`
- Or use a tool like [commentpicker.com/youtube-channel-id.php](https://commentpicker.com/youtube-channel-id.php)

---

## Commands

| Command | Action |
|---------|--------|
| `play it` | Open the first announced video on YouTube |
| `play the video` | Same as above |
| `play first` | Same as above |
| `open it` | Same as above |

These are intercepted at **Layer -1b** — before all other command routing.

---

## Behaviour

| Scenario | Result |
|----------|--------|
| New videos found | Announces up to 3, stores all as seen |
| No new videos | "No new videos from your subscriptions, Boss." |
| No channels configured | Silent — no message |
| API key missing | Silent — no message |
| API error / timeout | Silent — no crash |
| Second launch same day | Skipped — runs once per day only |

---

## Once-Per-Day Gate

YouTube subscription updates run inside `daily_briefing()`, which is called from `BehaviorTracker.handle_daily_start()`. That function already guards the once-per-day gate via `memory.last_active_date`. No separate date check is needed.

---

## Memory Schema

Two fields added to `memory.json`:

```json
{
  "youtube_seen_videos": [
    "dQw4w9WgXcQ",
    "9bZkp7q19f0"
  ],
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ"
  ]
}
```

| Field | Type | Purpose |
|-------|------|---------|
| `youtube_seen_videos` | `list[str]` | Video IDs already announced — never shown again |
| `youtube_channels` | `list[str]` | Channel IDs to monitor |

`youtube_seen_videos` is capped at **500 entries** (oldest removed first) to prevent unbounded growth.

---

## API Details

- **Endpoint:** `https://www.googleapis.com/youtube/v3/search`
- **Parameters:** `channelId`, `part=snippet`, `order=date`, `maxResults=3`, `type=video`
- **Per-channel cost:** ~100 quota units
- **Timeout:** 8 seconds per channel
- **Error handling:** Each channel fetch is independent — one failure doesn't stop others

---

## Technical Reference

### YouTubeSubscriptions Class

```python
YouTubeSubscriptions.show_updates(memory) -> bool
# Main entry point. Fetches, filters, announces, marks seen.
# Returns True if new videos were found.

YouTubeSubscriptions.fetch_latest_videos(channel_ids: list) -> list
# Calls YouTube Data API v3 for each channel.
# Returns [{"video_id", "title", "channel"}, ...]

YouTubeSubscriptions.get_new_videos(memory, videos: list) -> list
# Filters out already-seen video IDs.

YouTubeSubscriptions.mark_seen(memory, videos: list)
# Adds video IDs to memory.youtube_seen_videos and saves.

YouTubeSubscriptions.handle_play_it(cmd_lower: str) -> bool
# Intercepts "play it" etc. Opens first pending video.
# Returns True if command was consumed.

YouTubeSubscriptions._pending_videos  # class variable — queued for "play it"
```

### Adding More Channels

Edit `memory.json` directly:
```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",
    "UCnewchannelid"
  ]
}
```

No restart needed — changes take effect on the next first-launch of the day.

---

**See also:**
- [Daily Briefing](DAILY_BRIEFING.md) — Full first-launch sequence
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Once-per-day gate
- [Architecture](ARCHITECTURE.md) — Command pipeline
