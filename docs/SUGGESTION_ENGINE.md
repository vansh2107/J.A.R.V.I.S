# Post-Execution Suggestion Engine

After every command JARVIS executes, it analyzes your behavior history and offers **one smart suggestion** for what you might want to do next. Suggestions are domain-aware, context-filtered, short, and never repeat back-to-back.

---

## How It Looks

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

> bengal elections 2026
JARVIS: [AI election summary]
JARVIS: You may want to read full article.

> avengers trailer
JARVIS: [AI answer]
JARVIS: You may want to watch trailer.

> translate hola
JARVIS: "hola" in English is "hello"
[no suggestion — translate has no relevant follow-up]

> analyze sales.csv
JARVIS: Dataset: 120 rows, 5 columns...
[no suggestion — analyze has no relevant follow-up]
```

---

## Suggestion Sources (Priority Order)

| Priority | Source | Applies to | Example |
|----------|--------|-----------|---------|
| **0** | **Domain-specific** | `information_query`, `get_weather` | "check live score" |
| 1 | **App chaining** | `open_app` (whatsapp) | "open instagram" |
| 2 | **Music preference** | Any music-compatible intent | "play halka halka" |
| 3 | **Top command** | Any intent (freq > 10, same category) | Most-used command |
| 4 | **Time-based** | Music-compatible intents, 22:00–02:00 | "play music" |

Only **one suggestion** is ever shown. Domain suggestions short-circuit — if a domain match is found, sources 1–4 are skipped entirely.

---

## Domain Rules

For `information_query` and `get_weather` intents, JARVIS scans the query text for domain keywords and returns a targeted follow-up:

| Domain | Keywords (sample) | Suggestion |
|--------|------------------|------------|
| Sports | ipl, match, score, cricket, football, nba, wicket | `check live score` |
| Weather | weather, temperature, rain, forecast, humidity | `check weekly forecast` |
| Finance | stock, market, crypto, bitcoin, nifty, price | `view detailed chart` |
| News / Politics | news, headline, latest, breaking, election, vote | `read full article` |
| Movies / Entertainment | movie, film, trailer, series, cast, release | `watch trailer` |

If no domain keyword matches, `None` is returned — no irrelevant suggestion is shown.

---

## Context Filtering (VALID_FOLLOWUPS)

Every suggestion is checked against the allowed categories for the last intent before being shown. This prevents cross-domain noise:

| Last Intent | Allowed Categories | Effect |
|-------------|-------------------|--------|
| `open_app` | open, play | Can suggest opening another app or playing music |
| `play_song` | play | Can only suggest playing something else |
| `translate` | translate | Can only suggest another translation |
| `analyze_data` | analyze | Can only suggest analyzing another file |
| `information_query` | domain only | Domain suggestion or nothing |
| `get_weather` | domain only | Domain suggestion or nothing |
| `get_system_info` | *(none)* | Never suggests anything |

---

## Anti-Repetition

`SuggestionEngine.last_suggestion` stores the last suggestion shown. The same suggestion is never shown twice in a row:

```
Query 1 (ipl score) → "check live score"
Query 2 (ipl score) → "check live score" filtered → None
Query 3 (weather)   → "check weekly forecast"
```

---

## Suggestion Phrases

Each suggestion is wrapped in a randomly chosen phrase:

```
"You usually follow this with 'check live score'."
"Might I suggest check live score?"
"Based on your pattern, check live score seems likely."
"You may want to check live score."
```

---

## When Suggestions Fire

Suggestions appear **after** command execution, memory update, and logging — never before.

| Command path | Suggestion fires? |
|-------------|-------------------|
| Manual commands (open, play, close, etc.) | ✅ Yes |
| AI-routed commands (open_app, play_song via AI) | ✅ Yes |
| Query automation (information queries) | ✅ Yes — domain-aware |
| Chat responses | ❌ No |
| Routine steps | ❌ No (internal execution) |
| Scheduled tasks | ❌ No (headless mode) |

---

## Data Sources

Domain suggestions use only the query text from `entities` — no memory read, no API call, instant.

Behavior-based suggestions (sources 1–4) read from `memory.json`:

```json
{
  "command_frequency": { "open instagram": 8, "open whatsapp": 10 },
  "music_preferences": { "halka halka": 4, "sawaal": 3 }
}
```

---

## Technical Reference

### SuggestionEngine Class

```python
SuggestionEngine.generate(memory, last_intent: str, entities: dict) -> str | None
# entities for information_query must include "query_text" key
# Returns suggestion string or None

SuggestionEngine._domain_suggestion(query_text: str) -> str | None
# Scans query text against _DOMAIN_RULES, returns suggestion or None

SuggestionEngine.last_suggestion  # class variable — anti-repetition state
```

### Adding a Domain Rule

Edit `SuggestionEngine._DOMAIN_RULES` in `jarvis.py`:

```python
_DOMAIN_RULES: list = [
    # Add new domain before the catch-all news rule
    (["your", "keywords", "here"], "your suggestion text"),
    ...
]
```

Rules are checked in order — put more specific domains first.

### Adding a Behavior Rule

Edit `SuggestionEngine.generate()` in `jarvis.py`, in the Sources 1–4 section:

```python
# Example: suggest "open crex" after opening a sports app
if last_intent == "open_app":
    if entities.get("app") in ("espn", "crex"):
        if memory.command_frequency.get("open crex", 0) > 2:
            suggestions.append("open crex")
```

### Disable Suggestions

Comment out the suggestion blocks in `handle_command()` and `execute_manual()`.

---

**See also:**
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — How usage data is collected
- [Query Automation](QUERY_AUTOMATION.md) — Real-time query flow
- [Architecture](ARCHITECTURE.md) — Command execution flow
