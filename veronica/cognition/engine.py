"""
Asynchronous Cognitive Thought Engine and Reflection Loops for VERONICA.
Schedules silent reflection tasks, estimates uncertainty, and shifts HSL traits.
"""

from __future__ import annotations
import asyncio
import json
import time
from typing import Any, Dict, List, Optional
from veronica.interfaces import ICognitiveEngine, IDatabase, IBehavioralEngine, IMemoryEngine
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.cognition.interfaces import IInternalThoughtEngine
from veronica.cognition.models import UserStateModel, CognitiveThought
from veronica.cognition.tracker import VeronicaCognitiveStateTracker
from veronica.config import VeronicaConfig


class VeronicaCognitiveEngine(ICognitiveEngine, IInternalThoughtEngine):
    """Processes system observations, tracks user state, and runs periodic silent reflection thought cycles."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._behavior: Optional[IBehavioralEngine] = None
        self._memory: Optional[IMemoryEngine] = None
        self._tracker = VeronicaCognitiveStateTracker()
        
        self._running = False
        self._lock = asyncio.Lock()
        self._reflection_task: Optional[asyncio.Task] = None
        self._last_state = UserStateModel()

    async def initialize(self) -> None:
        """Acquire dependent services and start the reflection thought scheduler loop."""
        async with self._lock:
            if self._running:
                return

            self._db = container.resolve(IDatabase)
            self._behavior = container.resolve(IBehavioralEngine)
            self._memory = container.resolve(IMemoryEngine)
            self._running = True

            # Register tracker in DI container
            container.register_singleton(VeronicaCognitiveStateTracker, self._tracker)

            # Start reflection scheduler background loop
            self._reflection_task = asyncio.create_task(self._background_reflection_loop())

            # Register with Lifecycle Manager
            try:
                from veronica.lifecycle import VeronicaLifecycleManager
                lifecycle = container.resolve(VeronicaLifecycleManager)
                lifecycle.track_background_task(self._reflection_task)
            except Exception:
                pass

            VeronicaLogger.debug("Cognitive Thought Engine online.")

    async def shutdown(self) -> None:
        """Gracefully terminate reflection loops and release singleton handles."""
        async with self._lock:
            if not self._running:
                return

            self._running = False
            if self._reflection_task is not None:
                self._reflection_task.cancel()
                try:
                    await self._reflection_task
                except asyncio.CancelledError:
                    pass
                self._reflection_task = None

            self._db = None
            self._behavior = None
            self._memory = None
            VeronicaLogger.debug("Cognitive Thought Engine shut down.")

    # --- Legacy Compatibility Interface ---
    async def register_observation(self, obs_type: str, payload: Dict[str, Any], importance: float = 0.5) -> str:
        """Log a short-term observation record, routing through the Ingestion Pipeline."""
        try:
            from veronica.observation.interfaces import IObservationPipeline
            pipeline = container.resolve(IObservationPipeline)
            if pipeline:
                obs_id = await pipeline.ingest(
                    source="legacy_cognition",
                    category=obs_type,
                    raw_payload=payload
                )
                if obs_id:
                    return obs_id
        except Exception:
            pass

        # Fallback if pipeline is not yet fully active
        query = """
        INSERT INTO veronica_observations (id, timestamp, observation_type, payload, importance, consolidated)
        VALUES (:id, :timestamp, :observation_type, :payload, :importance, :consolidated)
        """
        row_id = str(uuid.uuid4())
        payload_str = json.dumps(payload)
        await self._db.execute(query, {
            "id": row_id,
            "timestamp": time.time(),
            "observation_type": obs_type,
            "payload": payload_str,
            "importance": importance,
            "consolidated": 0
        })
        return row_id

    async def formulate_thought(self, trigger_event: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Triggered context thought check. Feeds observations to state tracker and updates model."""
        if not self._running or not self._db:
            return {"thought": "System offline", "action": None}

        # 1. Fetch recent observations
        sql = """
        SELECT id, timestamp, observation_type, payload, importance, consolidated
        FROM veronica_observations
        ORDER BY timestamp DESC
        LIMIT 25
        """
        rows = await self._db.fetch_all(sql)
        
        # 2. Update user state model via Tracker
        obs_raw = []
        for r in rows:
            try:
                payload = json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            except Exception:
                payload = {}
            obs_raw.append({"category": r["observation_type"], "payload": payload})

        self._last_state = await self._tracker.update_user_state(obs_raw)

        # 3. Formulate instant cognitive action
        action = None
        thought_text = "All systems operational. Cognitive layers active."

        if self._last_state.frustration_loop_detected:
            thought_text = "Detecting high frustration loop. Raising interruption block threshold."
            action = {"type": "silence_notifications", "reason": "frustration_loop"}
        elif self._last_state.fatigue_level > 0.75:
            thought_text = "User exhibits high fatigue indexes. Suggesting a stretch break is highly advised."
            action = {"type": "suggest_break", "reason": "high_fatigue"}

        # 4. Trigger HSL dynamic trait drifts
        drift_trigger = "neutral"
        if self._last_state.active_workflow == "coding":
            drift_trigger = "professional"
        elif self._last_state.frustration_loop_detected:
            drift_trigger = "caring"

        await self._behavior.drift_personality(trigger=drift_trigger, magnitude=0.06)

        return {
            "thought": thought_text,
            "action": action,
            "persona_drift_trigger": drift_trigger
        }

    # --- IInternalThoughtEngine Implementation (Reflection Loops) ---
    async def reflect(self) -> Optional[CognitiveThought]:
        """Runs every 60s silently to parse trends, measure uncertainty, and adjust proactive limits."""
        if not self._running or not self._db:
            return None

        # 1. Fetch recent observations
        sql = """
        SELECT id, timestamp, observation_type, payload, importance, consolidated
        FROM veronica_observations
        WHERE consolidated = 0
        ORDER BY timestamp DESC
        LIMIT 40
        """
        rows = await self._db.fetch_all(sql)
        if not rows:
            return None

        obs_raw = []
        for r in rows:
            try:
                payload = json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            except Exception:
                payload = {}
            obs_raw.append({"category": r["observation_type"], "payload": payload})

        # Calculate user state
        self._last_state = await self._tracker.update_user_state(obs_raw)

        # 2. Uncertainty Calculation (probabilistic entropy score)
        # If goal confidence is low, uncertainty is high!
        confidence = self._last_state.goal_confidence
        uncertainty = round(1.0 - confidence, 2)

        # 3. Synthesize internal thoughts based on trends
        patterns = []
        thought_str = "Monitoring J.A.R.V.I.S parameters silently. Environmental rhythm nominal."
        action = None
        drift = "neutral"

        if self._last_state.frustration_loop_detected:
            thought_str = "Observation trend indicates repeated command execution errors. User might be locked in a debugging frustration loop."
            patterns.append("frustration_loop")
            drift = "caring"
            # Throttling J.A.R.V.I.S proactivity triggers to avoid creepy/annoying interruptions
            try:
                from veronica.initiative.engine import VeronicaInitiativeEngine
                initiative = container.resolve(VeronicaInitiativeEngine)
                if initiative:
                    await initiative.raise_cooldown_threshold(duration_sec=300)
            except Exception:
                pass
        
        elif self._last_state.fatigue_level > 0.70:
            thought_str = f"Continuous focus duration has hit high fatigue index: {self._last_state.fatigue_level}. Initiating silent timing monitoring."
            patterns.append("high_fatigue")
            drift = "caring"

        elif self._last_state.active_workflow == "coding":
            thought_str = f"User is deeply engaged in: {self._last_state.active_goal}. Focus is at {self._last_state.focus_level}."
            patterns.append("focus_lock")
            drift = "professional"

        # Check active dialogue proposals/state to integrate with continuity tracking
        try:
            from core.dialogue_continuity import continuity_engine, DialogueState
            if continuity_engine.state == DialogueState.PROPOSED:
                prop = continuity_engine.active_proposal
                if prop and not prop.is_expired():
                    thought_str = f"Active proposal pending user reply: '{prop.text}'. Monitoring user response carefully to preserve continuity."
                    patterns.append("pending_proposal")
        except Exception:
            pass

        # Create structured reflection thought
        thought = CognitiveThought(
            thought_text=thought_str,
            confidence_score=confidence,
            uncertainty_score=uncertainty,
            drift_trigger=drift,
            candidate_action=action,
            is_verbalized=False,  # Silent internal thought!
            observed_patterns=patterns
        )

        # 4. Save silent thought in Long-Term Memory to maintain companion continuity
        await self.record_thought(thought)

        # 5. Shift HSL dynamic baseline decays
        if drift != "neutral" and self._behavior:
            try:
                # Direct adjustment on baseline matrices based on thoughts
                await self._behavior.drift_personality(trigger=drift, magnitude=0.08)
            except Exception:
                pass

        VeronicaLogger.log_thought(f"[REFLECTION THOUGHT] {thought_str} (Uncertainty: {uncertainty})")
        return thought

    async def record_thought(self, thought: CognitiveThought) -> None:
        """Store thought as an episodic memory node in the database."""
        if not self._memory:
            return

        try:
            # We record thought directly as episodic memory
            await self._memory.record_episodic_memory(
                event_summary=f"VERONICA Reflection: {thought.thought_text}",
                details=json.dumps(thought.to_dict()),
                emotional_tone=thought.drift_trigger,
                importance=0.55
            )
        except Exception as e:
            VeronicaLogger.error(f"Failed to record internal thought in memory: {e}")

    # --- Reflection Loop Worker ---
    async def _background_reflection_loop(self) -> None:
        """Periodic silent background task executing reflection thought checks."""
        # Initial sleep warmup
        await asyncio.sleep(40)

        while self._running:
            try:
                await self.reflect()
            except asyncio.CancelledError:
                break
            except Exception as e:
                VeronicaLogger.error(f"Error in background reflection thought loop: {e}")

            # Run reflection check every 60 seconds (production interval)
            await asyncio.sleep(VeronicaConfig.COGNITIVE_THOUGHT_INTERVAL_SEC)
import uuid
