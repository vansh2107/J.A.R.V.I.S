# Intelligent Launcher

JARVIS uses a structured intent-based launcher that correctly distinguishes between apps, files, websites, and follow-up references — and routes each to the right handler without guessing.

---

## The Problem It Solves

A naive launcher treats every "open X" the same way. This causes:

- `open lovable.dev` → opens a random local file named "lovable"
- `open spotify app` → opens a Spotify folder in Documents
- `open it` → asks "open what?"

The intelligent launcher classifies intent first, then routes.

---

## Architecture

```
modules/launcher.py
├── IntentClassifier      — classifies command into APP/FILE/WEB/FOLLOWUP
├── ContextMemory         — tracks last opened entity for follow-up
├── AppLauncher           — opens installed apps
├── FileResolver          — opens local files and folders
├── BrowserLauncher       — opens URLs in the right browser
└── LauncherOrchestrator  — single entry point
```

---

## Intent Classification

The classifier uses a priority signal chain:

| Priority | Signal | Intent |
|---|---|---|
| 1 | `" app"`, `" application"` keyword | `APP` |
| 2 | `"in chrome"`, `"website"`, `"online"` keyword | `WEB` |
| 3 | `force_browser=True` (browser named in command) | `WEB` |
| 4 | Target looks like a URL (`lovable.dev`, `github.com/user`) | `WEB` |
| 5 | Target is in the known web-app map | `WEB` |
| 6 | Target found in `LocalAppCache` | `APP` |
| 7 | Target is in `WINDOWS_APPS` | `APP` |
| 8 | Target has a file extension (`.py`, `.pdf`, …) | `FILE` |
| 9 | Default for generic `"open X"` | `FILE` (local-first) |

---

## App Launch Priority

When intent is `APP`:

1. `LocalAppCache` — Start Menu + Program Files scan (built at startup)
2. `WINDOWS_APPS` — UWP shell IDs, URI schemes (`ms-settings:`, `ms-clock:`)
3. Legacy `_find_local_path` — PATH + targeted exe scan
4. `WEB_APPS` map — web-only apps (ChatGPT, Instagram, etc.) open in browser
5. Domain guess — tries `https://{name}.com`

---

## URL Detection

`is_url()` recognises:

```
https://github.com/user/repo    ← explicit scheme
www.instagram.com               ← www prefix
github.com/user                 ← dot + valid TLD + no spaces
lovable.dev                     ← non-.com TLD
```

Rejects:
```
vscode          ← no dot
file.txt        ← known file extension
open brave      ← space before dot
```

URL detection runs at **Priority 0.5** — before `LocalAppCache` — so domain names never reach the file search.

---

## Follow-Up Resolution

`ContextMemory` tracks the last opened entity. When the user says "open it" or "open that again", the launcher re-opens it:

```
> open github.com
JARVIS: Opening github.com, Boss.

> open it
JARVIS: Opening github.com, Boss.   ← same URL, no AI needed
```

The `action_ctx` system (see [Action Context](ACTION_CONTEXT.md)) handles broader follow-up resolution including "play it", "close it", and "send it".

---

## Commands

```
open spotify app          → APP intent  → LocalAppCache → Spotify.exe
open spotify              → FILE intent → LocalAppCache → Spotify.exe (fallback)
open spotify website      → WEB intent  → open.spotify.com
open youtube in brave     → WEB intent  → youtube.com in Brave
open lovable.dev          → WEB intent  → https://lovable.dev (URL detected early)
open lovable.dev in chrome→ WEB intent  → https://lovable.dev in Chrome
open jarvis.py            → FILE intent → FileOpener → opens in default editor
open downloads            → FILE intent → FileOpener → opens Downloads folder
open it                   → FOLLOWUP   → re-opens last entity
launch vscode             → APP intent  → Code.exe
```

---

## Known Web Apps

55+ pre-mapped names → URLs. Examples:

| Name | URL |
|---|---|
| `chatgpt` | chat.openai.com |
| `instagram` | instagram.com |
| `github` | github.com |
| `gmail` | mail.google.com |
| `figma` | figma.com |
| `notion` | notion.so |
| `vercel` | vercel.com |
| `replit` | replit.com |

Full list in `SystemActions.WEB_APPS` in `jarvis.py`.

---

## Implementation

| File | Role |
|---|---|
| `modules/launcher.py` | `LauncherOrchestrator`, `IntentClassifier`, `AppLauncher`, `FileResolver`, `BrowserLauncher`, `ContextMemory` |
| `jarvis.py` | Open intercept in `handle_command` + `ActionExecutor.execute()` both route through `LauncherOrchestrator` |
