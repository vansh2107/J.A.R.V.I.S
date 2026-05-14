# Cognitive Systems Architecture

## Overview
J.A.R.V.I.S. distinguishes between "Perception" (raw sensory data like window titles and battery levels) and "Cognition" (semantic understanding of user intent). The cognitive layer comprises three interconnected engines that upgrade J.A.R.V.I.S. from a simple chatbot to a proactive operational assistant.

## 1. Presence Engine (`/presence/`)
Translates noisy, high-frequency telemetry into stable behavioral states.
- **Aggregator:** Caches the latest signals from FRIDAY and VISION thread-safely.
- **Resolver:** Uses deterministic, priority-based heuristics (no LLMs) to convert raw data (e.g., "Code.exe active", "Spotify playing") into explicit contexts (e.g., `CODING`, `MEETING_MODE`, `AWAY`).
- **Controller:** Implements Debounce and Cooldown tracking. It prevents "state thrashing" (e.g., switching from CODING to AWAY just because the user alt-tabbed for 2 seconds).

## 2. Operational Memory Engine (`/operational_memory/`)
Long-term behavioral tracking. Distinct from conversational LLM memory.
- **Memory Store:** A lightweight SQLite database tracking historical semantic events without bloating JSON files.
- **Pattern Detector:** Observes sequential actions. If the user habitually opens Chrome immediately followed by VSCode, the engine mathematically increases the associative weight between the two.
- **Habit Tracker:** When an association crosses a confidence threshold, the engine publishes a `habit_identified` event.

## 3. Proactive Automation Engine (`/automation/`)
Takes intelligence from Presence and Memory to execute proactive orchestration.
- **Workflow Registry:** Defines strict action plans. Workflows require predefined triggers (e.g., `presence_changed` to `coding`).
- **Action Planner:** Ensures workflows do not loop infinitely by enforcing strict temporal cooldowns (e.g., the Coding Routine can only trigger once per hour).
- **Execution Engine:** Dispatches actions safely. For high-impact workflows, it hooks into an `automation_confirmation_requested` cycle to ensure the user consents before apps are launched or states are modified.

## Cognitive Flow
```mermaid
graph TD
    RAW[Raw Telemetry] --> PRES[Presence Engine]
    PRES -->|Stable State| BUS[Event Bus]
    BUS --> MEM[Memory Engine]
    MEM -->|Pattern Weights| BUS
    BUS --> AUTO[Automation Engine]
    AUTO -->|Action Plan| EXEC[Execution Engine]
```
