# Media & App Controls

Complete guide to opening, closing, and controlling media playback in JARVIS.

---

## Media Playback

### Play Music/Videos

| Command | Action |
|---------|--------|
| `play <song>` | Play on YouTube (default) |
| `play <song> on spotify` | Play on Spotify |
| `play <song> on brave` | Play on YouTube in Brave browser |

**Examples:**
```
> play lofi hip hop
> play blinding lights on spotify
> play jazz on brave
```

**How it works:**
- **YouTube:** Searches YouTube, opens first result, reuses existing tab if found
- **Spotify:** Searches Spotify API, opens `spotify:track:` URI
- **Browser selection:** Supports Chrome, Brave, Edge (remembers last used)

---

### Playback Controls

| Command | Action |
|---------|--------|
| `pause` | Pause playback |
| `resume` | Resume playback |
| `next` / `skip` | Next track |
| `previous` | Previous track |

**Technical Details:**
- Uses OS-level SMTC (System Media Transport Controls) keys
- Works in background without focusing window
- Auto-fallback: If no response after 0.5s, focuses media window and sends keyboard shortcuts
  - YouTube: `k` (pause), `l` (next), `j` (previous)
  - Spotify: Media keys

---

## App Management

### Open Apps

| Command | Action |
|---------|--------|
| `open <app/url>` | Launch app or website |
| `go to <app>` | Focus existing window (no relaunch) |
| `open it again` | Reopen last app from memory |

**Smart Resolution Order:**
1. **Local install** — Searches Windows Start Menu
2. **Direct URL** — `github.com/user`, `https://example.com`
3. **Pre-mapped web apps** — 55+ shortcuts (see list below)
4. **Domain guess** — Tries `<target>.com`
5. **Google search** — Last resort fallback

**Examples:**
```
> open vscode                    # Local app
> open github.com/user/repo      # Direct URL
> open notion                    # Pre-mapped web app
> open stackoverflow             # Domain guess (stackoverflow.com)
> open best python ide           # Google search
```

---

### Pre-Mapped Web Apps (55+)

```python
"youtube": "https://www.youtube.com",
"gmail": "https://mail.google.com",
"github": "https://github.com",
"notion": "https://www.notion.so",
"chatgpt": "https://chat.openai.com",
"claude": "https://claude.ai",
"spotify": "https://open.spotify.com",
"netflix": "https://www.netflix.com",
"twitter": "https://twitter.com",
"linkedin": "https://www.linkedin.com",
"instagram": "https://www.instagram.com",
"facebook": "https://www.facebook.com",
"reddit": "https://www.reddit.com",
"stackoverflow": "https://stackoverflow.com",
"medium": "https://medium.com",
"discord": "https://discord.com",
"slack": "https://slack.com",
"trello": "https://trello.com",
"figma": "https://www.figma.com",
"canva": "https://www.canva.com",
"drive": "https://drive.google.com",
"docs": "https://docs.google.com",
"sheets": "https://sheets.google.com",
"slides": "https://slides.google.com",
"calendar": "https://calendar.google.com",
"maps": "https://www.google.com/maps",
"translate": "https://translate.google.com",
"amazon": "https://www.amazon.com",
"flipkart": "https://www.flipkart.com",
"myntra": "https://www.myntra.com",
"zomato": "https://www.zomato.com",
"swiggy": "https://www.swiggy.com",
"hotstar": "https://www.hotstar.com",
"primevideo": "https://www.primevideo.com",
"zoom": "https://zoom.us",
"meet": "https://meet.google.com",
"teams": "https://teams.microsoft.com",
"whatsapp": "https://web.whatsapp.com",
"telegram": "https://web.telegram.org",
# ... and more
```

**Add your own:**
Edit `SystemActions.WEB_APPS` in `jarvis.py`:
```python
"myapp": "https://myapp.com",
```

---

### Close Apps

| Command | Action |
|---------|--------|
| `close <app>` | Terminate app process |
| `close <website>` | Close browser tab (tries tab first, then app) |
| `close tab` | Close current tab (Ctrl+W) |
| `close this app` | Terminate focused window |

**Examples:**
```
> close chrome                   # Terminates Chrome process
> close youtube                  # Closes YouTube tab
> close tab                      # Closes active tab
> close this app                 # Closes focused window
```

**How it works:**

#### Close App (Process Termination)
1. Finds process via `psutil` (case-insensitive match)
2. Terminates gracefully with 3s timeout
3. Escalates to force kill if needed
4. **Protected processes** (cannot close):
   - `explorer.exe`, `winlogon.exe`, `csrss.exe`
   - `lsass.exe`, `services.exe`, `smss.exe`, `wininit.exe`

#### Close Tab (Browser Tab)
1. Searches browser windows for matching title
2. Cleans URL (removes `https://`, `www.`, trailing slashes)
3. Case-insensitive fuzzy matching
4. Focuses window and sends `Ctrl+W`
5. **Supported browsers:**
   - Chrome, Brave, Edge, Firefox, Opera

---

## Browser Selection

JARVIS remembers your preferred browser and uses it automatically.

**Supported Browsers:**
- Chrome (`chrome`)
- Brave (`brave`)
- Edge (`edge`)
- Firefox (`firefox`)
- Opera (`opera`)

**Specify browser:**
```
> play lofi on brave
> open github on chrome
```

**Memory:**
- Last used browser saved to `memory.json`
- Used as default for future commands
- Override anytime by specifying browser

---

## Browser Selection Rule

All browser selection goes through `resolve_browser()`:

```python
resolve_browser(intent, entities) → str
# entities["browser"] set → use it
# intent == "play_song"   → Brave (music-only rule)
# everything else         → Chrome (default)
```

This applies to manual play commands, AI play_song, and query automation.

---

## Tab Reuse

JARVIS intelligently reuses existing tabs instead of creating duplicates.

**How it works:**
1. Searches all browser windows for matching URL
2. If found, focuses existing tab
3. If not found, opens new tab

**Example:**
```
> play lofi hip hop              # Opens new YouTube tab
> play jazz                      # Reuses same YouTube tab
> play classical on brave        # Opens new tab in Brave
```

---

## Media Search

### YouTube Search
- Uses `youtube-search-python` library
- Searches for query, gets first result
- Opens video URL in browser
- Reuses existing YouTube tab if found

### Spotify Search
- Searches Spotify API (no auth required for public search)
- Gets track URI (`spotify:track:...`)
- Opens in Spotify app or web player
- Falls back to YouTube if Spotify not available

---

## Keyboard Shortcuts

### YouTube
- `k` — Play/Pause
- `l` — Next (skip 10s forward)
- `j` — Previous (skip 10s backward)
- `f` — Fullscreen
- `m` — Mute

### Spotify
- `Space` — Play/Pause
- Media keys — Next/Previous track

### Browser
- `Ctrl+W` — Close tab
- `Ctrl+T` — New tab
- `Ctrl+Shift+T` — Reopen closed tab

---

## Troubleshooting

### Media controls not working?
1. Check if media is playing (SMTC requires active media)
2. Try manual focus: Click media window, then use JARVIS
3. Check browser: Some browsers don't support SMTC
4. Fallback: JARVIS auto-focuses window and sends keyboard shortcuts

### App not opening?
1. Check if app is installed locally
2. Try full URL: `open https://example.com`
3. Check spelling: `open vscode` not `open vs code`
4. Add to web apps map if frequently used

### Tab not closing?
1. Check browser is supported (Chrome, Brave, Edge, Firefox, Opera)
2. Try exact title: `close YouTube - Video Title`
3. Try domain: `close youtube.com`
3. Fallback: `close chrome` (closes entire browser)

---

## Advanced Usage

### Chain Commands
```
> open brave
> play lofi hip hop
> open vscode
```

### Use with Routines
```
> set routine work mode
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > open vscode
  Step 4 > done

> activate work mode
```

### Use with Scheduling
```
> schedule play lofi everyday at 21:00
> schedule open vscode weekdays at 9:00
```

---

## API Reference

### SystemActions Methods

```python
# Open app or URL
SystemActions.open_app(app_name, browser_name=None)
SystemActions.open_url(url, browser_name=None, force_new=False)

# Close app or tab
SystemActions.close_app(app_name)
SystemActions.close_tab(target)

# Media controls
SystemActions.media_control(action)  # "playpause", "nexttrack", "prevtrack"

# Focus window
SystemActions.focus_window(app_name)
```

### MediaSearcher Methods

```python
# Play song
MediaSearcher.play_song(query, platform="youtube", browser_exec=None)

# Search
MediaSearcher.search_youtube(query)
MediaSearcher.search_spotify(query)
```

---

## Configuration

### Memory Settings
Edit `memory.json`:
```json
{
  "last_app": "vscode",
  "last_song": "lofi hip hop",
  "last_platform": "youtube",
  "last_browser": "brave"
}
```

## 🤖 Multi-Agent Integration

Media and App controls are now primarily managed by the **ActionAgent** and **VisionAgent**.

- **ActionAgent**: Executes deterministic commands (open, close, pause, skip) and browser automation.
- **VisionAgent**: Provides visual grounding for UI interactions (e.g., clicking the "Play" button if media keys fail).
- **ReasoningAgent**: Extracts song names, app names, and intent from natural language.
- **ContextAgent**: Infers the active workflow to determine if media should be paused (e.g., during a meeting).

---

## Storage & Implementation

- **Logic**: `modules/media.py` and `agents/action_agent.py`
- **Automation**: Uses `pyautogui` and `winrt` for OS-level controls.
- **Agent**: `agents/action_agent.py`

---

## Configuration

Pre-mapped web apps and browser preferences are managed in `modules/media.py` and synced to `memory.json` by the `MemoryAgent`.

---

**See also:**
- [Architecture](ARCHITECTURE.md) — Multi-agent coordination flow
- [Routines](ROUTINES.md) — Automate sequences of commands
- [Scheduling](SCHEDULING.md) — Schedule commands to run automatically
- [Query Automation](QUERY_AUTOMATION.md) — Automatic platform opening for queries
