# Post-Execution Suggestion Engine

After every command JARVIS executes, it analyzes your behavior history and offers **one smart suggestion** for what you might want to do next. The engine has been upgraded to a **Hybrid AI + Rule-Based System** that combines strict behavior matching, session-based domain rules, and dynamic LLM prediction.

---

## How It Looks

```text
> open whatsapp
JARVIS: Opening WhatsApp, Boss.
JARVIS: You usually follow this with 'open instagram'.

> analyze sales.csv
JARVIS: Dataset: 120 rows, 5 columns...
JARVIS: You may want to export results.

> play sawaal
JARVIS: Playing your favourite, 'sawaal'. Good choice, Boss.
JARVIS: Might I suggest play next song?

> who won the ipl today
JARVIS: [AI answer]
JARVIS: You may want to check scorecard.
```

---

## Suggestion Pipeline (Priority Order)

| Priority | Source | Description | Example |
|----------|--------|-------------|---------|
| **1** | **Behavior Match** | Checks `memory.patterns` for sequences you frequently perform. | You often open instagram after opening whatsapp. |
| **2** | **Domain Rules** | Strict rules based on the active `session_mode` (work, entertainment) or query text keywords. | "export results" in work mode. |
| **3** | **AI Suggestion** | Dynamic prediction via LLM using context of your recent actions. Filtered for bad keywords. | LLM predicts the most logical continuation. |

Only **one suggestion** is ever shown. The engine evaluates in priority order and returns the first valid suggestion.

---

## 1. Input Context
Before generation, the engine gathers the current context:
- `last_intent`: The command you just ran.
- `entities`: Any extracted parameters.
- `recent_intents`: A rolling window of your last 10 commands.
- `session_mode`: Current active mode (general, work, entertainment).

---

## 2. Behavior Match (Priority 1)
The engine checks the last 2 intents against `memory.patterns`. If you repeatedly execute a specific command sequence, JARVIS will suggest the learned follow-up action automatically.

---

## 3. Domain Rules (Priority 2)
If your `session_mode` dictates specific workflows, JARVIS enforces them:
- `work` → suggests "export results"
- `entertainment` → suggests "play next song"

**Information & Weather Queries:**
JARVIS scans query text for domain keywords and returns targeted follow-ups:
- Sports (ipl, score, match) → `check live score`
- Weather (rain, forecast) → `check weekly forecast`
- Finance (stock, bitcoin) → `view detailed chart`
- News (election, headline) → `read full article`

---

## 4. AI Suggestion (Priority 3)
If rules don't trigger, JARVIS falls back to the LLM (`call_llm`) with a strict prompt:
```text
User just did: {last_intent}
Recent actions: {recent_intents}
Domain: {session_mode}

Suggest ONE useful next action.
Rules:
- Keep it short (max 5 words)
- No random suggestions
- Must be logical continuation
```

### Filtering AI Output
The AI output is stripped of any `bad_keywords` (e.g., "play music", "open chrome") to ensure high-quality suggestions.

---

## Anti-Spam
`SuggestionEngine.last_suggestion` stores the last suggestion shown. The same suggestion is **never** shown twice in a row.

---

## 🤖 Multi-Agent Integration

The Suggestion Engine is now integrated with the **ProactiveAgent** and **ReasoningAgent**.

- **ProactiveAgent**: Gathers post-execution context and determines if a suggestion is appropriate.
- **ReasoningAgent**: Generates dynamic AI suggestions via `ChatManager`.
- **MemoryAgent**: Provides behavior patterns and session history.

---

## Storage & Implementation

- **Logic**: `modules/behavior.py` and `agents/proactive_agent.py`
- **Agent**: `agents/proactive_agent.py`

---

## Configuration

Suggestions are governed by the `ProactiveAgent`. To disable or adjust frequencies, refer to the agent configuration.

---

**See also:**
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — How usage data is collected
- [Architecture](ARCHITECTURE.md) — Command execution flow
