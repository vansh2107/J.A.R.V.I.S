# Real-World Operational Examples

This document demonstrates how the J.A.R.V.I.S. subsystems interact to handle complex, asynchronous operational scenarios.

## Example 1: The "Meeting Mode" Degradation & Healing

**Context:** The user goes into a meeting, and the FRIDAY mobile app disconnects due to a Wi-Fi drop.

**Execution Flow:**
1. **VISION** detects `Teams.exe` is fullscreen and the microphone is active.
2. VISION emits `vision_signal` to the `EventBus`.
3. The **Presence Engine** ingests this and resolves the user state from `IDLE` to `MEETING_MODE`.
4. The **Automation Engine** catches `MEETING_MODE`, triggers the meeting workflow, and dispatches an `update_internal_state` action to suppress all non-critical notifications.
5. FRIDAY's Wi-Fi drops. `HeartbeatTracker` registers 180 seconds of silence.
6. **HealthManager** degrades FRIDAY to `STALLED` and eventually `DISCONNECTED`.
7. **RecoveryCoordinator** triggers the Circuit Breaker logic, emitting a `restart_subsystem` hook specific to the FRIDAY module.
8. The **DashboardManager** instantly reflects the Presence state as `MEETING_MODE` and FRIDAY health as a red `DISCONNECTED` badge.

## Example 2: Proactive Coding Session Construction

**Context:** The user routinely opens Visual Studio Code, starts Spotify, and mutes their phone around 10:00 PM.

**Execution Flow:**
1. The user manually opens VSCode.
2. The **Operational Memory Engine** evaluates the recent events. It notices that `app_opened:vscode` is strongly associated with the `night` temporal bucket and previously tracked habits.
3. The Memory Engine emits a `habit_identified` event with high confidence.
4. The **Automation Engine** intercepts the habit trigger. It bypasses the manual `jarvis_say` CLI and immediately constructs an `ExecutionPlan` for the "Coding Session" workflow.
5. Since "mass-opening apps" is marked with `requires_confirmation = True` in `workflows.py`, it emits an `automation_confirmation_requested` to the HUD.
6. The user clicks "Approve" on the Dashboard.
7. The **ActionExecutor** natively launches Spotify, pushes a WebSocket payload to FRIDAY to silence the Android phone, and JARVIS's voice system states: "Coding environment initialized, Boss."

## Example 3: The CLI Web Query Pass-Through

**Context:** The user asks a live question requiring internet context, bypassing routine automation.

**Execution Flow:**
1. User types in the CLI: `What is the price of Bitcoin?`
2. `jarvis.py` routes the command via `IntentRouter`.
3. The `IntentRouter` correctly identifies this as a `real_time` query.
4. Instead of attempting a blind LLM hallucination, it falls through to `SearchManager.answer_with_realtime()`.
5. The `SearchManager` fetches live search results, extracts the semantic answer, and JARVIS speaks/prints the exact current price.

## Example 4: A Command That Survives a Bad AI Classification

**Context:** The AI provider is rate-limited; the Intent Router is degraded.

**Execution Flow:**
1. User says (by voice or text): `lock my computer`.
2. The degraded `IntentRouter` returns `type: chat` — the command would be answered as conversation.
3. The rescue classifier (`cognition/command_intent.py`) recognises the imperative phrasing, reclassifies it as `system_action: lock`, and routes it to the execution layer.
4. The sandbox compiles and validates the verb, `SystemActions` locks the workstation, and the HUD shows SUCCESS.

## Example 5: Hands-Free Voice Conversation

**Context:** The user wants to talk to JARVIS without typing.

**Execution Flow:**
1. The user clicks the mic button on the HUD (or the VOICE button on `/dashboard/chat`). Both toggle the same continuous session in `modules/voice_input.py`.
2. JARVIS waits while it is speaking, then listens. The user says: `draft a mail to Raj about the invoice`.
3. The natural-language Google layer composes the draft, asks for confirmation, and sends only after an explicit "send it".
4. The loop keeps listening for the next phrase until the user clicks the toggle off.
