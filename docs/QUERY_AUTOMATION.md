# Query Automation System

## Overview

Intent-type classification system that selects platforms based on **what kind of answer the query needs**, not just what topic it's about. Zero unnecessary tabs. Domain-specific sources when applicable.

---

## 4 Intent Types

| Type | Definition | Examples |
|------|-----------|---------|
| `real_time` | Needs live/current data | scores, prices, elections, breaking news |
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
_detect_domain(query_text) → domain string
    ↓
INTENT_PLATFORM_MAP[intent_type][domain] → platform list (max 2)
    ↓
if open_platforms == false → AI answer only, skip browser
    ↓
AI answer first → then open platforms
    ↓
JarvisLogger with intent_type + platforms_opened
```

---

## Platform Selection Rules

```python
INTENT_PLATFORM_MAP = {
    "real_time": {
        "default":  ["google_news", "google"],
        "sports":   ["google_search_sports", "espn"],
        "finance":  ["google_finance"],
        "weather":  [],           # answered inline — no browser
        "politics": ["google_news"],
    },
    "factual": {
        "default":  [],           # answered inline — no browser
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

## AI Output Fields (additive — no breaking changes)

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

- `intent_type` — one of the 4 types above
- `open_platforms` — `false` means AI answer only, no browser tabs
- `query_category` — unchanged (backward compat)

---

## Test Cases (12/12 passing)

| Input | Intent Type | Domain | Platforms | Open? |
|-------|------------|--------|-----------|-------|
| capital of france | factual | general | none | No — inline |
| ipl score today | real_time | sports | Google Sports + ESPN | Yes |
| how does black hole work | explanation | general | Google + YouTube | Yes |
| best funny reels | entertainment | social | Instagram + YouTube | Yes |
| python list comprehension error | factual | coding | Stack Overflow | Yes |
| weather in ahmedabad | real_time | weather | none | No — inline |
| bitcoin price today | real_time | finance | Google Finance | Yes |
| symptoms of dengue | factual | medical | WebMD | Yes |
| lofi music playlist | entertainment | music | YouTube + Spotify | Yes |
| modi election 2024 | real_time | politics | Google News | Yes |
| what is recursion | explanation | coding | Stack Overflow + YouTube | Yes |
| best action movies 2025 | entertainment | movies | YouTube | Yes |

---

## Platforms

| Key | URL |
|-----|-----|
| `google` | google.com/search |
| `google_news` | news.google.com/search |
| `youtube` | youtube.com/results |
| `instagram_search` | instagram.com/explore/search |
| `maps` | google.com/maps/search |
| `espn` | espn.com/search |
| `google_search_sports` | google.com/search?sports=1 |
| `google_finance` | google.com/search?tbm=fin |
| `webmd` | webmd.com/search |
| `stackoverflow` | stackoverflow.com/search |
| `spotify_search` | open.spotify.com/search |

---

## Key Rules

- Max **2 platforms** per query — never more
- **0 platforms** for high-confidence factual queries (`open_platforms: false`)
- **Weather** answered inline — no browser needed
- YouTube only opened for `explanation` or `entertainment` — never for `real_time`/`factual`
- Instagram only for `social` domain entertainment queries
- Confidence threshold **85%** unchanged

---

## JARVIS Feedback

Feedback reflects the actual platform chosen:

```
"Opening ESPN and Google Sports for that, Boss."   ← sports query
"Opening WebMD for that, Boss."                    ← medical query
"Opening Stack Overflow and YouTube for that, Boss." ← coding explanation
```

Not the old generic: `"Opened Google News and YouTube, Boss."`

---

## Backward Compatibility

- `should_automate()` — unchanged
- `query_category` field — still present in all AI output
- All command handling (open_app, play_song, media_control) — untouched
- `ChatManager`, `SearchManager` — untouched
- `intent_type` and `open_platforms` are **additive** new fields

---

**Last updated:** 2026-05-02
