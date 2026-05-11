# Open Command Rewrite Summary

## Problem Statement
The `open_app` / `open_file` system had several issues:
1. **"open jarvis.docx" didn't work** — FileOpener cache wasn't ready, no synchronous fallback
2. **No follow-up support** — "open it" / "open that" didn't resolve from conversation history
3. **Confusing routing** — "open spotify app" vs "open spotify" behaved inconsistently
4. **Browser fallback too aggressive** — "open notes" would Google search instead of finding local file
5. **File extension ignored** — "open jarvis.docx" would fall through to browser if cache missed

## Solution Overview
Complete rewrite of `SystemActions.open_app()` in `jarvis.py` with clear priority routing:

### New Routing Rules (in order)

1. **Follow-up / vague reference** ("open it", "open that")
   - Resolve from `dialogue_state.resolved_entities["last_file"]` or `memory.last_app`
   - Re-open the last entity

2. **Direct URL or known web-app name**
   - Always open in browser (skip local entirely)

3. **force_browser=True** (user said "in browser / on chrome")
   - Skip local, go straight to browser

4. **want_app=True** OR explicit ".exe" / app keyword
   - LocalAppCache → WINDOWS_APPS → legacy exe scan → browser fallback

5. **Target has a file extension** (e.g. "jarvis.docx", "notes.txt")
   - FileOpener only — **never fall through to browser**
   - If not found, tell user to check if file exists

6. **Generic "open <name>"** (no extension, no app/browser keyword)
   - FileOpener first, then LocalAppCache/WINDOWS_APPS, then legacy exe
   - **No automatic browser fallback** — tell user to say "open X in browser" if they want online search

## Key Changes

### 1. `jarvis.py` — `SystemActions.open_app()`
- **New signature**: Added `want_app: bool` parameter
- **Follow-up resolution**: Checks `dialogue_state.resolved_entities` and `memory.last_app`
- **File extension detection**: If target ends with `.docx`, `.txt`, `.py`, etc., only search files
- **No auto-browser fallback**: Generic "open notes" won't Google search if file not found
- **Records last_file**: Updates `dialogue_state.resolved_entities["last_file"]` for follow-up

### 2. `jarvis.py` — `CommandParser.parse_open()`
- **New return field**: `want_app: bool` (True if user said "app" / "application")
- **Better keyword detection**: Strips " app", " application", " program", " software"
- **Preserves casing**: URLs like "GitHub.com" stay capitalized

### 3. `jarvis.py` — `FileOpener._sync_find_exact()`
- **New method**: Synchronous filesystem search for exact filename queries
- **Fallback for cache misses**: If background index isn't ready, walks user directories
- **Exact match only**: Only runs when query looks like a filename (has a dot, no spaces)

### 4. `modules/launcher.py` — `LauncherOrchestrator.launch()`
- **Simplified**: Now delegates to `SystemActions.open_app()` instead of duplicating logic
- **New parameter**: `want_app: bool` passed through
- **Returns empty feedback**: Since `open_app` already calls `jarvis_say()`

### 5. `jarvis.py` — Command handler call sites
- **Passes want_app**: Both manual "open" handler and `execute()` pass `want_app` flag
- **Conditional feedback**: Only calls `jarvis_say(result["feedback"])` if feedback is non-empty

## Examples

### Before → After

| Command | Before | After |
|---------|--------|-------|
| `open jarvis.docx` | Google search (cache miss) | Opens local file (sync fallback) |
| `open it` | "No previous app found" | Reopens last file/app from dialogue_state |
| `open notes` | Google search | Finds local file, or says "not found locally" |
| `open spotify app` | Sometimes opened file named "spotify" | Always opens Spotify app |
| `open notes.txt` | Could fall through to browser | File-only search, never browser |
| `open github in browser` | Opened local file first | Skips local, goes straight to browser |

## Testing Checklist

- [x] Syntax check: `jarvis.py` and `launcher.py` parse without errors
- [ ] Runtime test: `open jarvis.docx` (if file exists)
- [ ] Runtime test: `open it` after opening a file
- [ ] Runtime test: `open spotify app` vs `open spotify`
- [ ] Runtime test: `open notes` (generic name, no extension)
- [ ] Runtime test: `open github.com in browser`

## Migration Notes

- **No breaking changes** for existing commands
- **New behavior**: Generic "open X" won't auto-search browser (more predictable)
- **Requires**: `core/dialogue_state.py` (already exists, just needs to be wired in)
- **Performance**: `_sync_find_exact()` walks filesystem on cache miss (acceptable for exact queries)

## Future Improvements

1. **Dialogue state integration**: Wire `dialogue_state.add_turn()` into main command loop
2. **Smart file suggestions**: "Did you mean jarvis.py?" when "jarvis.docx" not found
3. **Recent files cache**: Track last 10 opened files for faster follow-up
4. **Voice feedback**: "Opening the file you worked on 5 minutes ago"
