"""
Autonomous Initiative and Interaction Engine for VERONICA.
Implements Silence Intelligence, Dynamic Cooldown lockouts, and Adaptive Pacing.
"""

from __future__ import annotations
import asyncio
import time
from typing import Any, Dict, Optional, Tuple
from veronica.interfaces import IInitiativeEngine, IDatabase, IBehavioralEngine, IEventBus
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.config import VeronicaConfig
from veronica.memory.models import InitiativeRecord
from veronica.initiative.interfaces import IInterruptionSystem, IInitiativeScorer, IOpportunityDetector
from veronica.initiative.models import InitiativeCandidate, InterruptionPriority
from veronica.initiative.rules import VeronicaBehavioralTriggerEngine


class VeronicaInitiativeEngine(IInitiativeEngine, IInterruptionSystem, IInitiativeScorer, IOpportunityDetector):
    """Decides intelligently when to speak, stay silent, intervene, or assist proactively."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._behavior: Optional[IBehavioralEngine] = None
        self._event_bus: Optional[IEventBus] = None
        self._last_initiative_time: float = 0.0
        self._silenced_until: float = 0.0
        self._running = False
        self._lock = asyncio.Lock()
        
        # Adaptive Pacing variables
        self._global_cooldown_interval = VeronicaConfig.GLOBAL_INITIATIVE_COOLDOWN_SEC
        self._consecutive_ignored = 0

    async def initialize(self) -> None:
        """Fetch interfaces and restore active cooldown checkpoints."""
        async with self._lock:
            if self._running:
                return

            self._db = container.resolve(IDatabase)
            self._behavior = container.resolve(IBehavioralEngine)
            self._event_bus = container.resolve(IEventBus)
            
            # Load last proactivity checkpoint
            await self._load_last_initiative_time()
            self._running = True
            
            VeronicaLogger.debug("Initiative Interaction Engine online.")

    async def shutdown(self) -> None:
        """Release resources on teardown."""
        async with self._lock:
            if not self._running:
                return

            self._db = None
            self._behavior = None
            self._event_bus = None
            self._running = False
            VeronicaLogger.debug("Initiative Interaction Engine shut down.")

    # --- IInitiativeEngine Interface Implementation ---
    async def evaluate_initiative(self, context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Intelligently score workspace context to trigger proactive voice interventions or silent logs."""
        if not self._running:
            return None

        # Gather user state model
        active_user_state = {}
        try:
            from veronica.cognition.tracker import VeronicaCognitiveStateTracker
            tracker = container.resolve(VeronicaCognitiveStateTracker)
            if tracker:
                state_model = await tracker.get_current_state()
                active_user_state = state_model.to_dict()
        except Exception:
            pass

        observation = context.get("event_type", "unknown")
        score = 0.0
        focus = active_user_state.get("focus_level", 0.5)
        threshold = VeronicaConfig.INITIATIVE_THRESHOLD + (focus * 0.20)
        cooldown_active = self._is_cooldown_active()

        # 1. Rules assessment
        raw_ctx = dict(context)
        
        # Pull pending tasks count from JARVIS memory if possible for context evaluation
        try:
            from memory.persistent_memory import JarvisMemory
            jarvis_mem = JarvisMemory.get_instance()
            raw_ctx["pending_tasks_count"] = len([t for t in jarvis_mem.tasks if not t.get("completed", False)])
        except Exception:
            pass

        candidate = VeronicaBehavioralTriggerEngine.evaluate_rules(active_user_state, raw_ctx)
        if not candidate:
            self._log_initiative_decision(
                observation=observation,
                score=0.0,
                threshold=0.0,
                cooldown_active=cooldown_active,
                decision="SILENT",
                reason="no_matching_rules"
            )
            return None

        # 2. Interruption boundaries validation
        if not self.allows_interruption(candidate.priority, active_user_state):
            # Silence Intelligence: log thought silently to memory instead of speaking!
            self._log_initiative_decision(
                observation=observation,
                score=candidate.confidence,
                threshold=0.0,
                cooldown_active=cooldown_active,
                decision="SILENT",
                reason="interruption_blocked"
            )
            VeronicaLogger.debug(f"Silence Intelligence: Suppressed voice trigger for '{candidate.suggestion[:40]}...'. Logged silently.")
            return None

        # 3. Dynamic Scoring Engine Check
        profile = await self._behavior.get_personality_profile()
        proactivity = profile.get("proactivity", VeronicaConfig.DEFAULT_PROACTIVITY)

        score, passed = self.calculate_trigger_score(candidate.category, proactivity, active_user_state)
        if not passed:
            self._log_initiative_decision(
                observation=observation,
                score=score,
                threshold=threshold,
                cooldown_active=cooldown_active,
                decision="SILENT",
                reason="low_context_value"
            )
            return None

        # 4. Global pacing & anti-spam cooldown lock
        if cooldown_active:
            self._log_initiative_decision(
                observation=observation,
                score=score,
                threshold=threshold,
                cooldown_active=True,
                decision="SILENT",
                reason="cooldown_active"
            )
            return None

        # 5. Opportunity pacing check
        idle_time = 0.0
        if raw_context := context.get("payload"):
            idle_time = raw_context.get("seconds", 0.0)

        # Non-critical items require a natural window opportunity
        if candidate.priority != InterruptionPriority.CRITICAL:
            if not self.is_natural_opportunity(active_user_state, idle_time):
                self._log_initiative_decision(
                    observation=observation,
                    score=score,
                    threshold=threshold,
                    cooldown_active=False,
                    decision="SILENT",
                    reason="no_natural_opportunity"
                )
                return None

        # 6. Execute Proactive suggestion!
        record = InitiativeRecord(
            initiative_type=candidate.category,
            suggestion=candidate.suggestion,
            context_snapshot=context
        )
        
        insert_query = """
        INSERT INTO veronica_initiatives (id, timestamp, initiative_type, suggestion, user_response, context_snapshot)
        VALUES (:id, :timestamp, :initiative_type, :suggestion, :user_response, :context_snapshot)
        """
        await self._db.execute(insert_query, record.to_row())

        now = time.time()
        self._last_initiative_time = now

        # Fire voice notification to central event bus
        self._event_bus.publish(
            event="veronica_initiative_fired",
            payload={
                "initiative_id": record.id,
                "suggestion": candidate.suggestion,
                "type": candidate.category,
                "context": context
            },
            source="veronica"
        )

        self._log_initiative_decision(
            observation=observation,
            score=score,
            threshold=threshold,
            cooldown_active=False,
            decision="INITIATE"
        )
        VeronicaLogger.log_initiative(f"[{candidate.category.upper()}] {candidate.suggestion}")
        return candidate.to_dict()

    async def record_initiative_feedback(self, initiative_id: str, feedback: str) -> None:
        """Capture user reaction to suggestions, dynamically tuning pacing thresholds."""
        if not self._running:
            return

        f = feedback.lower().strip()
        if f not in ["accepted", "ignored", "rejected"]:
            return

        query = """
        UPDATE veronica_initiatives
        SET user_response = :feedback
        WHERE id = :id
        """
        await self._db.execute(query, {"feedback": f, "id": initiative_id})
        VeronicaLogger.debug(f"Initiative feedback: Recorded '{f}' for suggestion ID {initiative_id}")

        # Adaptive frequency calibration
        if f == "accepted":
            self._consecutive_ignored = 0
            # Increase trust! Lower pacing intervals (minimizing to 90s)
            self._global_cooldown_interval = max(90.0, self._global_cooldown_interval - 30.0)
            await self._behavior.drift_personality(trigger="initiative", magnitude=0.08)
        
        elif f == "rejected" or f == "ignored":
            self._consecutive_ignored += 1
            # Step back! Raise proactivity cooldown intervals to protect user workspace
            self._global_cooldown_interval = min(600.0, self._global_cooldown_interval + 60.0 * self._consecutive_ignored)
            # Drift proactivity down heavily
            await self._behavior.drift_personality(trigger="professional", magnitude=0.15)

    # --- IInterruptionSystem Implementation ---
    def allows_interruption(self, priority: str, active_user_state: Dict[str, Any]) -> bool:
        """Evaluate focus, fatigue, and frustration parameters to allow or block active interruptions."""
        p = priority.lower().strip()
        
        # Critical priority ALWAYS bypasses focus boundaries (e.g. laptop battery drops to 5%)
        if p == InterruptionPriority.CRITICAL:
            return True

        focus = active_user_state.get("focus_level", 0.5)
        frustration = active_user_state.get("frustration_level", 0.0)
        frustration_loop = active_user_state.get("frustration_loop_detected", False)

        # If user is in a deep focus state (focus >= 0.85) or locked in frustration,
        # block standard voice triggers entirely to prevent Annoying Assistant Syndrome!
        if focus >= 0.85 or frustration_loop or frustration >= 0.70:
            if p != InterruptionPriority.HIGH:
                return False

        return True

    # --- IInitiativeScorer Implementation ---
    def calculate_trigger_score(
        self,
        candidate_category: str,
        proactivity_level: float,
        active_user_state: Dict[str, Any]
    ) -> Tuple[float, bool]:
        """Compute proactivity thresholds based on trait levels and user focus coefficients."""
        # Calculate dynamic threshold coefficient
        focus = active_user_state.get("focus_level", 0.5)
        
        # High focus raises the required confidence bar!
        threshold = VeronicaConfig.INITIATIVE_THRESHOLD + (focus * 0.20)
        
        # Invert proactivity level to evaluate score pass gating
        score = proactivity_level

        # Category alignment
        if candidate_category == "safety":
            score += 0.20  # Always boost safety warnings

        passed = score >= threshold
        return score, passed

    # --- IOpportunityDetector Implementation ---
    def is_natural_opportunity(self, active_user_state: Dict[str, Any], idle_seconds: float) -> bool:
        """Verify if the user workspace is in a transition or idle state, representing a natural pacing window."""
        workflow = active_user_state.get("active_workflow", "idle")
        
        if workflow == "idle" or idle_seconds > 10.0:
            return True
            
        # Transition switches or finished tasks present ideal timing opportunities
        if workflow == "leisure":
            return True

        return False

    # --- Dynamic Interruption Suppressor (called by Cognitive Reflection loops) ---
    async def raise_cooldown_threshold(self, duration_sec: int) -> None:
        """Temporarily raise the cooldown time block to suppress proactive interruptions."""
        async with self._lock:
            now = time.time()
            self._silenced_until = max(self._silenced_until, now + duration_sec)
            self._silenced_until = min(self._silenced_until, now + 900.0)
            VeronicaLogger.debug(f"Initiative Engine: Cooldown locked. Silenced until {self._silenced_until - now:.1f} seconds from now.")

    def _is_cooldown_active(self) -> bool:
        now = time.time()
        if now < getattr(self, "_silenced_until", 0.0):
            return True
        elapsed = now - self._last_initiative_time
        if elapsed < self._global_cooldown_interval:
            return True
        return False

    def _log_initiative_decision(
        self,
        observation: str,
        score: float,
        threshold: float,
        cooldown_active: bool,
        decision: str,
        reason: Optional[str] = None
    ) -> None:
        """Create structured initiative debug log."""
        log_msg = (
            f"\n[VERONICA]\n"
            f"Observation: {observation}\n"
            f"Initiative Score: {score:.2f}\n"
            f"Threshold: {threshold:.2f}\n"
            f"Cooldown Active: {cooldown_active}\n"
            f"Decision: {decision}"
        )
        if decision == "SILENT" and reason:
            log_msg += f"\nReason: {reason}"
        VeronicaLogger.info(log_msg)

    # --- Persistence Helpers ---
    async def _load_last_initiative_time(self) -> None:
        """Restore cooldown checks from database."""
        query = """
        SELECT timestamp FROM veronica_initiatives
        ORDER BY timestamp DESC
        LIMIT 1
        """
        row = await self._db.fetch_one(query)
        if row:
            self._last_initiative_time = float(row["timestamp"])
        else:
            self._last_initiative_time = 0.0
