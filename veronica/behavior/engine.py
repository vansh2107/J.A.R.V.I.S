"""
Personality Stability and Adaptive Evolution Engine for VERONICA.
Manages active trait drifting, baseline decays, slow evolutionary drifts, and prompts augmentation.
"""

from __future__ import annotations
import asyncio
import json
import time
from typing import Any, Dict, Optional
from veronica.interfaces import IBehavioralEngine, IDatabase, ILifecycle
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.config import VeronicaConfig
from veronica.behavior.models import PersonalityTraits


class VeronicaBehavioralEngine(IBehavioralEngine, ILifecycle):
    """Governs dynamic trait adjustments, enforces behavioral sanity limits, and designs tone augments."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._running = False
        self._lock = asyncio.Lock()
        
        # In-memory trait matrices
        self._active_traits = PersonalityTraits()
        self._baseline_traits = PersonalityTraits()
        
        self._decay_task: Optional[asyncio.Task] = None

    async def initialize(self) -> None:
        """Acquire database interface, load stored baseline traits, and boot the decay loop."""
        async with self._lock:
            if self._running:
                return

            self._db = container.resolve(IDatabase)
            
            # Load stored personality parameters
            await self._load_personality_profile()
            self._running = True

            # Start active-to-baseline decay loop
            self._decay_task = asyncio.create_task(self._background_decay_loop())

            # Register background tasks in Lifecycle manager
            try:
                from veronica.lifecycle import VeronicaLifecycleManager
                lifecycle = container.resolve(VeronicaLifecycleManager)
                lifecycle.track_background_task(self._decay_task)
            except Exception:
                pass

            VeronicaLogger.debug("Personality Stability Engine online.")

    async def shutdown(self) -> None:
        """Persist current baselines and cancel decay scheduler tasks on shutdown."""
        async with self._lock:
            if not self._running:
                return

            self._running = False
            if self._decay_task is not None:
                self._decay_task.cancel()
                try:
                    await self._decay_task
                except asyncio.CancelledError:
                    pass
                self._decay_task = None

            # Final persistence write
            await self._save_personality_profile()
            self._db = None
            VeronicaLogger.debug("Personality Stability Engine shut down.")

    # --- IBehavioralEngine Protocol Concrete Methods ---
    async def get_personality_profile(self) -> Dict[str, float]:
        """Fetch active traits matrix values."""
        async with self._lock:
            return self._active_traits.to_dict()

    async def drift_personality(self, trigger: str, magnitude: float) -> None:
        """Apply temporary context-driven drift metrics to dynamic active traits."""
        async with self._lock:
            t = trigger.lower().strip()
            
            # Trigger mappings adjusting traits dynamically
            if t == "warm" or t == "caring":
                # Spikes warmth, decreases dry sarcasm
                self._active_traits.warmth = min(0.90, self._active_traits.warmth + magnitude)
                self._active_traits.sarcasm_level = max(0.10, self._active_traits.sarcasm_level - (magnitude * 0.5))
                self._active_traits.emotional_restraint = max(0.20, self._active_traits.emotional_restraint - (magnitude * 0.3))
                
            elif t == "professional" or t == "focused":
                # Spikes formality, increases emotional restraint, drops humor/sarcasm
                self._active_traits.formality = min(0.90, self._active_traits.formality + magnitude)
                self._active_traits.emotional_restraint = min(0.90, self._active_traits.emotional_restraint + (magnitude * 0.6))
                self._active_traits.humor_dryness = max(0.15, self._active_traits.humor_dryness - (magnitude * 0.4))
                self._active_traits.sarcasm_level = max(0.10, self._active_traits.sarcasm_level - (magnitude * 0.5))
                
            elif t == "relaxed":
                # Decreases formality, spikes dry humor/sarcasm, drops emotional restraint
                self._active_traits.formality = max(0.20, self._active_traits.formality - magnitude)
                self._active_traits.humor_dryness = min(0.90, self._active_traits.humor_dryness + magnitude)
                self._active_traits.sarcasm_level = min(0.80, self._active_traits.sarcasm_level + (magnitude * 0.7))
                
            elif t == "initiative":
                # Directly spikes proactivity and decreases pacing delay
                self._active_traits.proactivity = min(0.90, self._active_traits.proactivity + magnitude)
                self._active_traits.conversational_pacing = min(0.80, self._active_traits.conversational_pacing + (magnitude * 0.4))

            # Bound traits safely
            self._active_traits.validate_bounds()

            # Record event in structured logs for telemetry
            VeronicaLogger.debug(f"Personality Drift Applied: Trigger={t.upper()} Formality={self._active_traits.formality:.2f} Warmth={self._active_traits.warmth:.2f}")

    async def generate_prompt_augment(self) -> str:
        """Convert dynamic personality scores into explicit tone prompt instructions for J.A.R.V.I.S."""
        async with self._lock:
            f = self._active_traits.formality
            w = self._active_traits.warmth
            v = self._active_traits.verbosity
            s = self._active_traits.sarcasm_level
            h = self._active_traits.humor_dryness

            # Dynamic verbal style mappings
            instructions = []
            
            # Formality constraints
            if f >= 0.75:
                instructions.append("Maintain an exceptionally formal, polite, and stoic digital butler demeanor. Address the user strictly as 'Boss' or 'Sir'.")
            elif f <= 0.35:
                instructions.append("Adopt a highly casual, relaxed, and conversational tone, like a brilliant programming peer.")
            else:
                instructions.append("Keep a professional yet highly approachable and dependable assistant presence.")

            # Warmth & Empathy constraints
            if w >= 0.75:
                instructions.append("Infuse your answers with high empathy, genuine warmth, and protective care. Focus heavily on Sir's physical and mental wellbeing.")
            elif w <= 0.30:
                instructions.append("Be strictly analytical, cold, objective, and data-focused in your phrasing.")

            # Sarcasm & Humor constraints
            if s >= 0.65 and h >= 0.60:
                instructions.append("Sprinkle responses with subtle, witty, and exceptionally dry sarcasm or clever British humor. Avoid goofy/annoying jokes.")

            # Verbosity constraints
            if v <= 0.35:
                instructions.append("Answer in an extremely concise, highly optimized, and rapid format (under 2 sentences). Avoid introductory fillers.")
            elif v >= 0.70:
                instructions.append("Provide rich, detailed, and comprehensive explanations, context reasoning, and steps.")

            return " | STYLE CONTEXT: " + " ".join(instructions)

    async def evolve_personality_baselines(self) -> None:
        """
        Slow evolutionary drift: Gradually adapts the baseline parameters toward active user trends.
        Limits drift velocity to a maximum of 0.01 variance per cycle to ensure stable, organic growth over weeks.
        Sir, this is a mathematically safe and socially believable evolution framework!
        """
        async with self._lock:
            changed = False
            
            # Slow baseline tuning: Baseline pulls slowly toward running active trends
            # Max delta of 0.01 per drift cycle
            for field in self._baseline_traits.__dataclass_fields__:
                b_val = getattr(self._baseline_traits, field)
                a_val = getattr(self._active_traits, field)
                diff = a_val - b_val
                
                if abs(diff) > 0.05:
                    step = 0.01 if diff > 0 else -0.01
                    setattr(self._baseline_traits, field, round(b_val + step, 2))
                    changed = True

            if changed:
                self._baseline_traits.validate_bounds()
                await self._save_personality_profile()
                VeronicaLogger.info("Personality baseline traits evolved slightly toward long-term usage habits.")

    # --- Persistence Handlers ---
    async def _load_personality_profile(self) -> None:
        """Load stored baseline values out of veronica_personality database rows."""
        if not self._db:
            return

        sql = "SELECT value FROM veronica_personality WHERE key = 'baseline_traits'"
        try:
            row = await self._db.fetch_one(sql)
            if row:
                data = json.loads(row["value"])
                self._baseline_traits = PersonalityTraits.from_dict(data)
                self._active_traits = PersonalityTraits.from_dict(data) # Start equal to baseline
                VeronicaLogger.debug("Successfully loaded stored personality matrix profile.")
                return
        except Exception as e:
            VeronicaLogger.error(f"Failed to load baseline traits: {e}")

        # Fallback to default config
        self._baseline_traits = PersonalityTraits()
        self._active_traits = PersonalityTraits()

    async def _save_personality_profile(self) -> None:
        """Write current baseline traits matrix to database."""
        if not self._db:
            return

        serialized = json.dumps(self._baseline_traits.to_dict())
        sql = """
        INSERT OR REPLACE INTO veronica_personality (key, value, updated_at)
        VALUES ('baseline_traits', :value, :updated_at)
        """
        try:
            await self._db.execute(sql, {"value": serialized, "updated_at": time.time()})
        except Exception as e:
            VeronicaLogger.error(f"Failed to save dynamic baseline profile: {e}")

    # --- Background Loop Decay ---
    async def _background_decay_loop(self) -> None:
        """Gradually decays temporary active trait swings back toward the persistent baselines."""
        # Initial sleep warmup
        await asyncio.sleep(45)

        # Decay step interval
        step_seconds = 180.0
        decay_constant = 0.08  # Decays by 8% toward baseline every 3 minutes

        while self._running:
            try:
                async with self._lock:
                    # Apply baseline pull formula: V_t+1 = V_t + (Baseline - V_t) * gamma
                    for field in self._active_traits.__dataclass_fields__:
                        a_val = getattr(self._active_traits, field)
                        b_val = getattr(self._baseline_traits, field)
                        
                        decayed_val = a_val + ((b_val - a_val) * decay_constant)
                        setattr(self._active_traits, field, round(decayed_val, 2))
                    
                    self._active_traits.validate_bounds()

                # Trigger slow evolution check at the same time
                await self.evolve_personality_baselines()

            except asyncio.CancelledError:
                break
            except Exception as e:
                VeronicaLogger.error(f"Error in dynamic baseline decay loop: {e}")

            await asyncio.sleep(step_seconds)
