# J.A.R.V.I.S. — Module Ownership & Status Matrix

> Distinguishes **active production modules**, **legacy shadow modules**, **stubs**, and **standalone subsystems**. Check this table before editing or adding code.

## Active Core & Root Modules

| Path | Owns | Notes |
|---|---|---|
| `jarvis.py` | CLI entry point, `JarvisEngine`, `handle_command()`, `jarvis_say()`/`speak()` wrappers, shutdown | God module (2,620 LOC); 25 modules import back into it lazily. **Do not add new back-imports.** |
| `jarvis_hud.py` | Tkinter arc-reactor widget, stats bar, mic toggle, position persistence (`logs/hud_position.json`) | Standalone GUI module (`JarvisHUD`). |
| `event_bus.py` | Internal priority pub/sub (`Event`, `EventPriority`, `EventBus`, `bus` singleton) + JSONL log rotation | Fan-in 79; disk-aware startup line count + atomic rotation at 20k lines. |
| `config.py` | Minimal env loader (`ENVIRONMENT`, `GROQ_API_KEY*`, `XAI_API_KEY`, `SERPER_API_KEY`, `NEWS_API_KEY`) + browser/platform constants | Flat name can be shadowed by `cv2` if imported late. |
| `core/ai_providers.py` | Multi-provider LLM HTTP routing (NVIDIA → Groq → xAI), cooldowns, vision probe | All outbound cloud LLM calls should go through `chat_completion()`. |
| `core/conversation_bus.py` | User-facing dialogue pub/sub (`conversation_bus` singleton) | Zero dependencies; never send telemetry here. |
| `core/dialogue_continuity.py` | Proposal state machine, `awaiting_input`, persisted sliding history (`logs/continuity_state.json`) | Also executes single-use sandbox confirmation callbacks. |
| `core/dialogue_state.py` | In-memory turn list + entity carry-forward + task stack | Second history store; synced by `JarvisEngine._record_turn()`. |
| `core/ecosystem_events.py` | `Subsystem`, `Topics`, `canonical_topic()`, legacy alias map | Imported by `event_bus.py`. |
| `core/http_service.py` | Pooled `requests.Session` with retries (`CentralHTTPService`) | Used by `core/ai_providers.py` and `cognition/intent_router.py`. |
| `core/loop_manager.py` | Shared asyncio loop holder (`CentralLoopManager`) | Used by `interfaces/chat_manager.py` to query VERONICA. |
| `core/prompt_registry.py` | Thread-safe loader/formatter for `config/prompts/prompts.json` | Singleton via `__new__`. |
| `core/sandbox.py` | `BrowserLaunchValidator`, `SecureExecutionSandbox`, URL/path zones, tiered approval + single-use tokens | Default-deny handler in `jarvis.py`. |
| `core/self_healing.py` | Watchdog, retry helper, resource guard, crash snapshots (`logs/snapshots.json`) | Overlaps `health/`. |
| `core/speech_engine.py` | Single-worker Windows SAPI TTS daemon queue | Wrapped by `jarvis.speak()` / `mute_voice()` / `unmute_voice()`. |
| `core/startup_guard.py` | Boot-time monkey-patch on `jarvis.jarvis_say` (now forwards `voice`) | Removed after `startup_orchestrator.run()`. |
| `core/startup_orchestrator.py` | 10-stage sequential boot, global `speech_lock`, deferred output queue, background subsystem startup | Does not own shutdown (`JarvisEngine.stop()` does). |
| `core/system_integration.py` | Win32 window/process/device/recent-file facade | Contains legacy bare `except:` blocks; overlaps `execution/system_actions.py`. |
| `core/briefing_engine.py` | Morning/startup briefing compilation (trends, news, weather, Google agenda/unread count) | Called by `startup_orchestrator` Stage 3. |
| `core/personality.py` | Tone/response helpers | Active helper. |

## Active Routing, Execution, Interface & Integration Packages

| Package | Key Modules | Owns |
|---|---|---|
| `cognition/` | `command_intent.py`, `command_parser.py`, `intent_router.py`, `data_analyzer.py` | Deterministic offline classifier, `open`/`play`/`whatsapp` parsers, LLM intent router + Ollama fallback. *(Note: `IntentRouter._get_ai_config()` is dead legacy code.)* |
| `execution/` | `system_actions.py`, `action_executor.py`, `query_automation.py`, `file_opener.py`, `media_controller.py`, `media_search.py`, `whatsapp_messenger.py` | Active OS, browser, window, media, file, weather, query-tab, and WhatsApp execution. |
| `integrations/google/` | `auth.py`, `service.py`, `commands.py`, `gmail.py`, `calendar_api.py`, `contacts.py`, `docs.py`, `drive_sheets.py`, `tasks.py`, `youtube_api.py` | Shared OAuth 2.0 (`secrets/` gitignored), speakable facade, NL command layer, per-API wrappers. |
| `integrations/` | `search_api.py`, `translator.py` | Live web search/synthesis (Serper/NewsAPI) and translation. |
| `interfaces/` | `chat_manager.py`, `loading_animation.py`, `voice_manager.py` | Fast greetings + LLM chat generation (with VERONICA augment), CLI spinner, voice wrapper. |
| `dashboard/` | `manager.py`, `bridge.py`, `aggregator.py`, `service_status.py`, `static/{chat.html,index.html,index.js,index.css}` | FastAPI server on `:8080`, chat WS (`/dashboard/chat/ws`), operational WS (`/dashboard/ws`), voice toggle, live status. |
| `awareness/` | `behavior_tracker.py`, `learner.py`, `reminders.py`, `whatsapp_intelligence.py`, `youtube_subscriptions.py` | Command/app tracking, reminders, WhatsApp monitor/confirmations, YouTube RSS alerts. |
| `orchestration/` | `routine_engine.py`, `scheduler.py`, `suggestion_engine.py` | Routine macros, Windows Task Scheduler wrapper, post-command suggestions. |
| `automation/` | `manager.py`, `executor.py`, `planner.py`, `triggers.py`, `workflows.py` | Event-triggered workflows with confirmation gate. |
| `memory/` | `persistent_memory.py` (`JarvisMemory`), `app_cache.py` | User preferences/tasks/last-app JSON store + local app cache. |
| `presence/` | `manager.py`, `aggregator.py`, `resolver.py`, `controller.py`, `models.py` | Derives user presence state from `event_bus`. |
| `operational_memory/` | `manager.py`, `engines.py`, `store.py` | SQLite event/association/temporal store (`logs/operational_memory.db`). |
| `health/` | `manager.py`, `tracker.py`, `recovery.py`, `models.py` | Secondary health/recovery subsystem (overlaps `core/self_healing.py`). |
| `trust/` | `rate_limiter.py` | Token budget rate limiter (`get_rate_limiter()` / `set_rate_limiter()`). |
| `utilities/` | `colors.py`, `confirm_phrases.py`, `day_boundary.py`, `logger.py`, `nl_datetime.py` | Shared ANSI colors, affirmation/negation vocab, day boundaries, action logger, NL date parser. |

## Mixed Active + Legacy Package: `modules/`

Do **not** assume files in `modules/` are current just because they exist.

- **Active (imported by production code):**
  - `modules/action_context.py` — volatile pending actions & pronoun resolution (fan-in 28)
  - `modules/context_engine.py` — polling world-state snapshot & alerts
  - `modules/launcher.py` — unified app/URL/file launch orchestrator
  - `modules/persistent_memory.py` — session history & habit analyzer *(distinct from `memory/persistent_memory.py`!)*
  - `modules/proactive_intelligence.py` — `AttentionManager`, `FocusTracker`, `IgnoreTracker`, `ProactiveScheduler`
  - `modules/anticipation.py` — calendar/mail/task/disk/weather proactive sources
  - `modules/voice_input.py` — shared continuous STT engine (`voice_manager`)
  - `modules/whatsapp_listener.py` — WhatsApp listener helper
  - `modules/RSSextractor.py` — standalone CLI utility for resolving YouTube RSS IDs
- **Legacy shadows (do not add features here):**
  - Unreferenced: `modules/behavior.py`, `modules/executor.py`, `modules/routine.py`, `modules/search.py`
  - Duplicate class names: `modules/ai.py` (`ChatManager`/`IntentRouter`), `modules/media.py` (`MediaController`), `modules/parser.py` (`CommandParser`), `modules/system.py` (`SystemActions`), `modules/whatsapp.py` (`WhatsAppMessenger`)

## Standalone / Partially Stubbed Subsystems

- **`veronica/` (38 files):** Autonomous cognitive companion with its own DI (`veronica/di.py`), event bus bridge (`veronica/event_bus.py`), lifecycle, and DB (`veronica/db.py` → `logs/veronica.db`). Cleanest internal layering in the repo; `veronica/integration.py` ↔ `veronica/orchestrator.py` form a 2-module deferred cycle.
- **`vision/` (11 files):** In-process screen perception & automation. Active path: `ScreenMonitor` (`monitor.py`, `mss` capture thread), `AIBrain` (`ai_brain.py`, multimodal planner via `core/ai_providers`), `ActionExecutor` (`actions.py` — sandbox-backed GUI verbs; class name collides with `execution/action_executor.py`), `VisionAgent` (`agent.py`, task/live-loop orchestrator wired at `jarvis.py` Layer -0). Supporting files: `config.py`, `ocr.py`, `accessibility.py`, `context.py`, `memory.py` (not all on the active path). See `docs/Vision.md`.
- **`FRIDAY/friday_core/` (10 files) + `FRIDAY/jarvis_mobile/`:** WebSocket bridge (`:8765`) for the Android Flutter companion app. `FRIDAY/friday_core/config.py` now resolves `_root_dir` to the repository root so `.env` and `logs/` resolve correctly.
- **`environment_awareness/` (62 files):**
  - **Active collectors (6):** `desktop_collector`, `browser_collector`, `idle_collector`, `system_metrics_collector`, `media_collector`, `input_collector`. (Also `audio_activity_collector` and `phone_collector` exist but are unreferenced by `EnvironmentManager`.)
  - **Active core:** `environment_manager.py`, `environment_events.py`, `environment_models.py`, `state_aggregator.py`, `focus_engine.py`, `activity_classifier.py`.
  - **Speculative / stub engines (~45 files):** Instantiated on boot by `EnvironmentManager`, many are 12–25-line placeholders (`autonomous_scheduler`, `multi_agent_coordinator`, `strategic_assistance_engine`, `wearable_integration_engine`, etc.). `EnvironmentManager.stop()` stops only collectors + 3 engines.

## Dead / Unused Files
- `core/lifecycle_manager.py` — 0 importers; contains unreachable `elif latency > 500.0:` after `if latency > 100.0:`.
- `core/ambient.py`, `core/emotional.py`, `core/operational.py` — 0 importers.
- `environment_awareness/utils/diagnostics.py` — 0 importers.

## Where to Put New Code
- New Google API operation → `integrations/google/<api>.py` + expose in `service.py` / `commands.py`.
- New deterministic command pattern → `cognition/command_intent.py` (+ `command_parser.py` if complex).
- New Windows OS action → `execution/system_actions.py` (or a dedicated file in `execution/`).
- New dashboard endpoint → `dashboard/manager.py` (under `/dashboard` router) + status helper in `dashboard/service_status.py`.
- New test → `tests/test_<feature>.py` (mock external APIs, Win32, and filesystem via `tmp_path`).
