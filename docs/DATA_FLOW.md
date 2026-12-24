# J.A.R.V.I.S. — Actual Data & Execution Flows

> Verified against the current implementation (`jarvis.py`, `dashboard/manager.py`, `core/sandbox.py`, `core/conversation_bus.py`, `event_bus.py`).

## 1. Entry Channels & Common Dispatch

All user input converges on `JarvisEngine.handle_command(command: str)`. There is currently **no multi-user session ID or serialization lock** — CLI, dashboard HTTP, HUD callback, and continuous voice each invoke `handle_command()` directly on their respective thread.

| Channel | Entry Point | Threading | Pre-Echo to `conversation_bus` |
|---|---|---|---|
| Terminal CLI | `jarvis.py` `__main__` (`live_input`) | Main thread | Yes (`publish_user`, `publish_typing(True)`) |
| Web Chat | `POST /dashboard/chat/send` (`dashboard/manager.py`) | Spawns `ChatCommand` daemon thread | Yes (`publish_user`, `publish_typing(True)`) |
| Dashboard Voice | `POST /dashboard/voice/toggle` → `voice_manager` | Spawns `VoiceCommand` daemon thread | Yes (`publish_user`, `publish_typing(True)`) |
| HUD Widget | `jarvis_hud.py` callback | HUD thread | No (relies on `handle_command` echo) |
| Headless `--run` | `jarvis.py --run "<cmd>"` | Main thread (`_headless = True`) | Yes (inside `handle_command`) |

`ConversationBus.publish_user()` deduplicates identical text within a 2.0-second window so call-site echoes and `handle_command()` echoes do not appear twice in `chat.html`.

## 2. `handle_command()` Layer Order (Top-to-Bottom)

1. Publishes `UserCommand` to `event_bus` and mirrors input to `conversation_bus`.
2. **Layer -0 / -0B:** `vision ...` → `VisionAgent`; `friday ...` → `FridayAgent`.
3. **Layer -1B:** `continuity_engine.resolve_and_execute(cmd_lower)` — resolves pending `ConversationProposal` (including privileged sandbox confirmations and proactive proposals).
4. **Layer -1A:** `action_ctx.resolve(cmd_lower)` — pronoun/follow-up resolution (`confirm`, `cancel`, `play_it`, `open_it`, `close_it`, `reply_it`).
5. **Layer -1 / -1c / -1d / -1b:** `WhatsAppIntelligence.handle_confirmation`, `_pending_task_delete`, `automation_engine.pending_confirmations`, `YouTubeSubscriptions.handle_play_it`.
6. **Layer 0:** Logout, mute/unmute voice, `stop pro` / `start pro` / `pro status`, `_handle_google_command` (regex prefixes), `google_command_layer.handle()` (NL Google actions).
7. **Context logging & resolution:** `BehaviorTracker.track_command`, `context_engine.log_command`, `proactive_intelligence.notify_command`, `context_engine.resolve_with_plan()`.
8. **Deterministic intercepts:** WhatsApp send/reply, `play <query>`, `open/launch/start <target>`, media playback controls, `classify_command()` quick primitives (`browser_tab`, `window_manage`, `type_text`, `press_key`, `scroll`, `find_file`).
9. **System query intercepts:** active app, time, health status, context status, date, battery, CPU, RAM, now playing, task reminders, routines, scheduler, weather.
10. **Knowledge / continuity / search intercepts:** `_handle_known_entity`, `_handle_model_question`, `_handle_fix_yourself`, `_handle_contextual_reply`, `SearchManager.is_search_query` + `answer_with_realtime`.
11. **Layer 1.5:** Unresolved affirmative/negative/soft-ack guard — checks `continuity_engine.take_awaiting_reply()` first; otherwise replies honestly that nothing is pending instead of calling the LLM.
12. **Layer 2 (AI Routing):**
    - Multi-step gate: if `cognition.execution_planner.is_multi_step_candidate(command)` is true, `plan_multi_step()` builds an ordered `ExecutionPlan` and `ExecutionOrchestrator.execute_plan()` runs it; `handle_command()` returns without calling the single-intent classifier or LLM router. The deterministic clause splitter handles comma/semicolon/question-mark separated commands, connectors (`and`, `then`, `after that`, `meanwhile`, `also`, `plus`), bare app lists after `open`, and informational clauses; unclassifiable multi-command inputs fall back to the LLM planner.
    - Calls `classify_command(command)` (pre-parse). If executable, skips LLM intent router entirely.
    - Otherwise calls `IntentRouter.route(command)` (NVIDIA → Groq → xAI → Ollama fallback), then rescues misclassified executable commands if `classify_command` matched.
    - Dispatches to one of: `QueryAutomation` (mixed), `ChatManager.generate_ai_response` (AI-only / conceptual `information_query`), `SecureExecutionSandbox` (command), or `ChatManager.get_fast_response` / fallback AI response.
13. Post-execution `SuggestionEngine.generate()` and `JarvisLearner.update_preferences_from_logs()`.

## 3. Flow-by-Flow Diagrams

### A. AI-Only Request
```mermaid
sequenceDiagram
    participant U as User
    participant J as jarvis.py handle_command
    participant IR as cognition/intent_router.py
    participant AP as core/ai_providers.py
    participant CM as interfaces/chat_manager.py
    participant V as veronica (optional)
    participant CB as core/conversation_bus.py
    participant TTS as core/speech_engine.py

    U->>J: "Explain how GIL works"
    J->>J: Intercept layers miss; classify_command() returns None
    J->>IR: route(command) [LLM call #1, 20s timeout]
    IR->>AP: chat_completion(...)
    AP-->>IR: {"type": "chat" | "query/information_query"}
    J->>CM: generate_ai_response(command, _build_ai_context())
    CM-->>V: run_coroutine_threadsafe(generate_prompt_augment(), 0.6s timeout)
    CM->>AP: chat_completion(...) [LLM call #2, 15s timeout]
    AP-->>CM: reply text
    J->>CB: jarvis_say() -> publish_jarvis + publish_typing(False)
    J->>TTS: speak() -> SAPI daemon queue
    J->>J: _record_turn() -> dialogue_state + dialogue_continuity
```

### B. Direct Execution (No LLM Call)
Example: `"open brave"`, `"pause"`, `"mute volume"`, `"read my emails"`.
- Caught by deterministic intercepts (Steps 6, 8, or 9) or by Layer 2 pre-parse (`classify_command()` returning an executable intent before `IntentRouter.route()`).
- Dispatches directly to `LauncherOrchestrator`, `MediaController`, `SystemActions`, `GoogleServices`, or `SecureExecutionSandbox` (for low-risk audio verbs like `mute`/`volume_down`, executes without a confirmation prompt).

### C. AI-Initiated Execution & Tiered Sandbox Approval
```mermaid
sequenceDiagram
    participant J as jarvis.py
    participant SBX as core/sandbox.py
    participant DC as core/dialogue_continuity.py
    participant U as User

    J->>SBX: set_approval_handler(lambda a, p: False)
    J->>SBX: compile_intent(ai_data) -> (intent_name, clean_params)
    alt requires_approval() is False (open_app/open_url/play_song/screenshot/audio verbs)
        J->>SBX: execute_action(intent_name, clean_params)
        SBX-->>J: True / False
    else requires_approval() is True (lock/sleep/shutdown/close_app/unknown)
        alt _headless is True (--run)
            J-->>U: Denied in headless mode (no proposal created)
        else interactive session
            J->>SBX: issue_approval_token(intent_name, clean_params)
            J->>DC: propose_action(on_accept=execute with approval_token)
            J-->>U: "Confirm <desc>, Boss? Say yes to proceed or no to cancel."
            U->>J: "yes"
            J->>DC: Layer -1B resolve_and_execute("yes")
            DC->>SBX: execute_action(intent_name, clean_params, approval_token=tok)
            SBX-->>DC: token consumed once -> True / False
            DC-->>U: "Confirmed — executed <desc>, Boss."
        end
    end
```

### D. Mixed Request (Live Search + Optional Browser Tabs)
- `QueryAutomation.should_automate(ai_data)` is `True`.
- Calls `SearchManager.answer_with_realtime(query_text)`.
- If live data is valid (no `INSUFFICIENT_DATA`), speaks and records it.
- If `open_platforms` is true (or `intent_type == "real_time"`), calls `QueryAutomation.execute_automation()` and reports **truthfully** based on the returned `{"opened": [...], "failed": [...], "skipped_reason": ...}` dict.
- In the final fallback block (`jarvis.py`), `ChatManager.generate_ai_response()` runs **only** when `not rt_response` (the duplicate `else:` branch was removed in Phase 0.2).

### E. Proactive Conversation
1. `ProactiveScheduler` (`modules/proactive_intelligence.py`), `context_engine` alerts, or `veronica_initiative_fired` checks `startup_orchestrator.is_boot_complete()` (and `AttentionManager` priority threshold).
2. Calls `jarvis_say()` (publishes to `conversation_bus` + speaks).
3. Proactive check-ins record the assistant line in `continuity_engine.record_assistant_turn()` and optionally call `continuity_engine.set_awaiting_input(question)` (TTL 300s).
4. On the user's next turn:
   - `"yes"` / `"no"` / `"good"` / `"nothing"` → `continuity_engine.take_awaiting_reply()` (Layer 1.5).
   - `"you"` / `"why"` / `"explain"` → `_handle_contextual_reply()` passes `assistant_only` lines from `continuity_engine` into `ChatManager.generate_ai_response()`.
   - Proposals with actions → resolved in Layer -1B (`resolve_and_execute()`).

### F. Shutdown Sequence
1. Triggered by `exit`/`quit`, `KeyboardInterrupt`, logout phrase (`BehaviorTracker.is_logout_command`), or end of `--run` (`finally: _jarvis.stop()`).
2. `JarvisEngine.stop()` (idempotent via `_stopped` flag):
   1. `self._vision_agent.stop()` (if started)
   2. `self.environment_awareness.stop()` (stops 6 collectors + `focus_engine`, `activity_classifier`, `state_aggregator` — note: remaining ~42 engines have no stop call yet)
   3. `self._veronica_loop.call_soon_threadsafe(vloop.stop)` + `join(timeout=5.0)`
   4. `self.dashboard_manager.stop()` (stops broadcast bridge, unsubscribes from `conversation_bus`, sets `uvicorn.Server.should_exit = True`, joins server thread up to 3s)
   5. `event_bus.bus.shutdown(wait=False)` (marks closed, joins dispatcher, shuts down thread pool)
3. Known gaps not yet wired into `JarvisEngine.stop()`: `proactive_intelligence`, `context_engine`, `self_healing`, `whatsapp_intelligence`, `youtube_watcher`, `voice_manager`, and `core.speech_engine`.
