# Query Automation System

## Overview

Intent-type classification system that selects platforms based on **what kind of answer the query needs**. For real-time queries (sports, weather, news, finance, politics), JARVIS always fetches live data via Serper API and always opens a trusted source — it never relies on AI guessing for live information.

---

## 4 Intent Types

| Type | Definition | Examples |
|------|-----------|---------|
| `real_time` | Needs live/current data | scores, prices, elections, weather, breaking news |
| `factual` | Stable correct answer | capital of France, definitions, history |
| `explanation` | Conceptual understanding | how does X work, what is black hole |
| `entertainment` | Content consumption | funny reels, lofi music, movie trailer |

---

## Execution Flow

```
User Query
    ↓
IntentRouter.route() → adds intent_type + open_platforms
    ↓
QueryAutomation.should_automate() → confidence gate (≥85%)
    ↓
handle_command():
  SearchManager.answer_with_realtime(query)
    → Serper API → live data → AI summary
    ↓
  Validate response:
    ├─ Live data confirmed → jarvis_say(response, GREEN)
    └─ INSUFFICIENT_DATA  → jarvis_say("Couldn't verify...", YELLOW)
    ↓
  Force open_platforms = True for ALL real_time queries
    ↓
QueryAutomation.execute_automation()
  → _detect_domain(query_text) → domain string
  → INTENT_PLATFORM_MAP[intent_type][domain] → platform list (max 2)
  → open platforms in Chrome
    ↓
JarvisLogger with intent_type + domain + live_data_ok
```

---

## Real-Time Data Rule

For any query with `intent_type == "real_time"`, JARVIS:

1. **Always** calls `SearchManager.answer_with_realtime()` — never uses AI training data
2. **Always** opens at least one trusted source — `open_platforms` is forced to `True` regardless of what the AI returned
3. **Validates** the response — if Serper returns no usable data, shows a yellow warning instead of silently displaying stale or hallucinated information

This prevents JARVIS from confidently stating wrong scores, outdated prices, or incorrect weather.

---

## Platform Selection Rules

```python
INTENT_PLATFORM_MAP = {
    "real_time": {
        "default":  ["google_news", "google"],
        "sports":   ["google_search_sports", "crex"],   # CREX for live scores
        "finance":  ["google_finance", "google"],
        "weather":  ["google"],          # Google shows live weather card
        "politics": ["google_news", "google"],
    },
    "factual": {
        "default":  [],                  # answered inline — no browser
        "medical":  ["webmd"],
        "coding":   ["stackoverflow"],
        "legal":    ["google"],
    },
    "explanation": {
        "default":  ["google", "youtube"],
        "science":  ["google", "youtube"],
        "coding":   ["stackoverflow", "youtube"],
    },
    "entertainment": {
        "default":  ["youtube"],
        "social":   ["instagram_search", "youtube"],
        "music":    ["youtube", "spotify_search"],
        "movies":   ["youtube"],
    },
}
```

Key changes from previous version:
- **Weather** now opens `["google"]` — Google's search result page shows a live weather card. Previously `[]` (no browser), which left users with no source when AI data was insufficient.
- **Finance** now opens `["google_finance", "google"]` — two sources for better coverage.
- **Politics** now opens `["google_news", "google"]` — broader than just Google News.

---

## Domain Detection

`_detect_domain(query_text)` scans keywords and returns one of:
`sports`, `finance`, `medical`, `coding`, `legal`, `music`, `social`, `movies`, `weather`, `politics`, `general`

| Domain | Keywords (sample) |
|--------|------------------|
| sports | score, match, ipl, cricket, football, nba |
| finance | stock, share, market, bitcoin, crypto |
| medical | symptom, disease, medicine, doctor, cure |
| coding | code, error, bug, python, debug, recursion |
| legal | lawsuit, court case, judgment, lawyer |
| music | song, album, lyrics, playlist, music |
| social | reel, meme, viral, hashtag, tiktok |
| movies | movie, film, trailer, review, cast |
| weather | weather, temperature, rain, forecast |
| politics | election, vote, government, parliament |

---

## Response Validation

```python
live_response = SearchManager.answer_with_realtime(query_text)

if live_response and "INSUFFICIENT_DATA" not in live_response:
    jarvis_say(live_response, Colors.GREEN)      # confirmed live data
else:
    jarvis_say(
        "Couldn't verify live data right now, Boss. Opening sources for you.",
        Colors.YELLOW
    )
```

`INSUFFICIENT_DATA` is returned by the AI when Serper results don't contain enough verified information to answer the query. In that case JARVIS:
- Shows a yellow warning (never silently displays bad data)
- Still opens the trusted platforms so the user can check directly

---

## AI Output Fields

```json
{
  "type": "query",
  "intent": "information_query",
  "intent_type": "real_time",
  "open_platforms": true,
  "entities": {
    "query_text": "ipl score today",
    "query_category": "news"
  },
  "confidence": 95
}
```

Note: `open_platforms` from the AI is **overridden to `True`** for all `real_time` queries. The field is still used for `factual` queries where inline answers are appropriate.

---

## Test Cases

| Input | Intent Type | Domain | Platforms | Live Data Forced? |
|-------|------------|--------|-----------|-------------------|
| ipl score today | real_time | sports | Google Sports + CREX | ✅ Yes |
| which ipl match today | real_time | sports | Google Sports + CREX | ✅ Yes |
| weather in ahmedabad | real_time | weather | Google | ✅ Yes |
| bitcoin price today | real_time | finance | Google Finance + Google | ✅ Yes |
| bengal elections 2026 | real_time | politics | Google News + Google | ✅ Yes |
| latest news india | real_time | general | Google News + Google | ✅ Yes |
| capital of france | factual | general | none (inline) | — |
| how does black hole work | explanation | general | Google + YouTube | — |
| best funny reels | entertainment | social | Instagram + YouTube | — |
| python list comprehension error | factual | coding | Stack Overflow | — |
| symptoms of dengue | factual | medical | WebMD | — |
| lofi music playlist | entertainment | music | YouTube + Spotify | — |

---

## Platforms

| Key | URL |
|-----|-----|
| `google` | google.com/search |
| `google_news` | news.google.com/search |
| `google_search_sports` | google.com/search?sports=1 |
| `google_finance` | google.com/search?tbm=fin |
| `crex` | crex.live (homepage) |
| `youtube` | youtube.com/results |
| `instagram_search` | instagram.com/explore/search |
| `maps` | google.com/maps/search |
| `webmd` | webmd.com/search |
| `stackoverflow` | stackoverflow.com/search |
| `spotify_search` | open.spotify.com/search |

---

## Key Rules

- Max **2 platforms** per query — never more
- **`real_time` queries always open platforms** — `open_platforms` override is unconditional
- **`factual` queries answered inline** — no browser for high-confidence stable answers
- **Response validated** — `INSUFFICIENT_DATA` triggers yellow warning, never silent bad output
- YouTube only for `explanation` or `entertainment` — never for `real_time`/`factual`
- Instagram only for `social` domain entertainment queries
- Confidence threshold **85%** unchanged

---

## JARVIS Feedback

```
"Opening Google Sports and CREX for that, Boss."   ← sports query
"Opening Google for that, Boss."                   ← weather query
"Opening Google Finance and Google for that, Boss." ← finance query
"Opening Google News and Google for that, Boss."   ← politics/news query
"Opening WebMD for that, Boss."                    ← medical query
"Opening Stack Overflow and YouTube for that, Boss." ← coding explanation
```

---

## Logging

Every query automation logs `live_data_ok` so you can track Serper reliability:

```json
{
  "command": "ipl score today",
  "intent": "query_automation_with_answer",
  "intent_type": "real_time",
  "domain": "sports",
  "live_data_ok": true,
  "success": true,
  "timestamp": "2026-05-04 15:32:11"
}
```

---

**Last updated:** 2026-05-04
