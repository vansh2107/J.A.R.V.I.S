"""
Ingestion Pipeline and Queue Processing Engine for VERONICA's Observation Nervous System.
Supports thread-safe queue buffering, deduplication, dynamic cooldowns, and transactional DB batching.
"""

from __future__ import annotations
import asyncio
import hashlib
import json
import time
from typing import Any, Dict, List, Optional
from veronica.interfaces import IDatabase, IBehavioralEngine, ILifecycle
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.observation.interfaces import IObservationPipeline, IObservationScorer
from veronica.observation.models import CognitiveObservation
from veronica.observation.scoring import VeronicaObservationScorer
from veronica.observation.adapters import VeronicaEventNormalizer
from veronica.config import VeronicaConfig


class VeronicaObservationPipeline(IObservationPipeline, ILifecycle):
    """The central nervous system core processing incoming events through queues and filters."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._behavior: Optional[IBehavioralEngine] = None
        self._scorer: IObservationScorer = VeronicaObservationScorer()
        self._queue: Optional[asyncio.Queue[CognitiveObservation]] = None
        self._worker_task: Optional[asyncio.Task] = None
        self._running = False
        self._lock = asyncio.Lock()
        
        # In-memory duplicate suppression and cooldown metrics
        self._last_event_hash: Dict[str, float] = {}  # event signature -> timestamp
        self._category_cooldowns: Dict[str, float] = {}  # category -> last triggered timestamp

        # Cooldown intervals in seconds to prevent log pollution
        self._cooldown_rules = {
            "app_changed": 1.5,
            "browser_tab_changed": 2.0,
            "periodic_check": 10.0,
            "battery_low": 60.0,
            "microphone_activity": 3.0,
            "env.raw.audio_activity": 4.0,
            "distraction_alert": 15.0
        }

    async def initialize(self) -> None:
        """Initialize database, behavior engine handles, queue, and background workers."""
        async with self._lock:
            if self._running:
                return

            self._db = container.resolve(IDatabase)
            self._behavior = container.resolve(IBehavioralEngine)
            self._queue = asyncio.Queue()
            self._running = True
            
            # Start background processing worker loop
            self._worker_task = asyncio.create_task(self._queue_worker_loop())

            # Register with LifecycleManager if available
            try:
                from veronica.lifecycle import VeronicaLifecycleManager
                lifecycle = container.resolve(VeronicaLifecycleManager)
                lifecycle.track_background_task(self._worker_task)
            except Exception:
                pass

            VeronicaLogger.debug("Observation Nervous System online.")

    async def shutdown(self) -> None:
        """Teardown background tasks and flush remaining queued events safely."""
        async with self._lock:
            if not self._running:
                return

            self._running = False
            
            # Cancel processing worker
            if self._worker_task is not None:
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except asyncio.CancelledError:
                    pass
                self._worker_task = None

            self._db = None
            self._behavior = None
            VeronicaLogger.debug("Observation Nervous System shut down.")

    async def ingest(self, source: str, category: str, raw_payload: Dict[str, Any]) -> Optional[str]:
        """Ingest event asynchronously: normalizes, applies suppressions, and pushes to queue."""
        if not self._running:
            return None

        # 1. Deduplication and Cooldown filters (fast in-memory path)
        if self._is_suppressed(category, raw_payload):
            return None

        # 2. Normalization Layer
        obs = VeronicaEventNormalizer.normalize_event(category, raw_payload, source)
        if not obs:
            return None

        # 3. Dynamic Cognitive Scoring
        active_personality = {}
        if self._behavior:
            try:
                active_personality = await self._behavior.get_personality_profile()
            except Exception:
                pass

        obs.importance_score = self._scorer.calculate_importance(obs.category, obs.source, obs.context)
        obs.emotional_weight = self._scorer.calculate_emotional_weight(obs.category, obs.context)
        obs.relevance_score = self._scorer.calculate_relevance(obs.category, obs.context, active_personality)

        # 4. Push to async queue (immediate, non-blocking for J.A.R.V.I.S execution thread)
        if self._queue:
            await self._queue.put(obs)
            return obs.id

        return None

    async def process_batch(self, observations: List[CognitiveObservation]) -> None:
        """Transactional batch writing using our high-performance execute_batch API."""
        if not observations or not self._db:
            return

        VeronicaLogger.debug(f"Nervous System: Writing batch of {len(observations)} observations...")
        
        query = """
        INSERT INTO veronica_observations (id, timestamp, observation_type, payload, importance, consolidated)
        VALUES (:id, :timestamp, :observation_type, :payload, :importance, :consolidated)
        """
        
        params_list = []
        for obs in observations:
            row = obs.to_db_row()
            params_list.append({
                "id": row["id"],
                "timestamp": row["timestamp"],
                "observation_type": row["observation_type"],
                "payload": row["payload"],
                "importance": row["importance"],
                "consolidated": row["consolidated"]
            })

        try:
            # Run atomic batch multi-insert transaction with rollback protection
            await self._db.execute_batch(query, params_list)
            
            # Post-processed alerts: notify J.A.R.V.I.S of critical triggers in real-time
            for obs in observations:
                if obs.importance_score >= 0.85:
                    VeronicaLogger.log_structured("critical_alert_triggered", obs.to_dict())
        except Exception as e:
            VeronicaLogger.error(f"Failed to execute batch observations write: {e}")

    # --- Suppressions & Filtering ---
    def _is_suppressed(self, category: str, payload: Dict[str, Any]) -> bool:
        """Check duplicate matrix signatures and dynamic cooldown periods."""
        now = time.time()
        c = category.lower().strip()

        # 1. Cooldown limits check
        cooldown_limit = self._cooldown_rules.get(c, 0.0)
        if cooldown_limit > 0.0:
            last_trig = self._category_cooldowns.get(c, 0.0)
            if now - last_trig < cooldown_limit:
                # Still within cooldown limit, drop event to suppress noise
                return True
            
        # Update cooldown timestamp
        self._category_cooldowns[c] = now

        # 2. Duplicate Suppression: calculate semantic fingerprint of payload to drop identical logs
        serialized_payload = json.dumps(payload, sort_keys=True)
        fingerprint = hashlib.md5(f"{c}:{serialized_payload}".encode("utf-8")).hexdigest()

        last_hash_time = self._last_event_hash.get(fingerprint, 0.0)
        if now - last_hash_time < 5.0:  # Suppress exact identical alerts for 5 seconds
            return True

        self._last_event_hash[fingerprint] = now
        
        # In-memory size caps for duplicate hash cache
        if len(self._last_event_hash) > 500:
            # Purge older keys
            self._last_event_hash = {k: v for k, v in self._last_event_hash.items() if now - v < 10.0}

        return False

    # --- Background Processing Worker Loop ---
    async def _queue_worker_loop(self) -> None:
        """Absorbs queue items and groups them into micro-batches for efficient database writes."""
        batch: List[CognitiveObservation] = []
        last_flush = time.time()
        
        target_batch_size = 5
        max_wait_seconds = 3.0

        while self._running:
            try:
                # Calculate remaining wait before flushing
                elapsed = time.time() - last_flush
                wait_time = max(0.1, max_wait_seconds - elapsed)

                try:
                    # Non-blocking wait for items in queue
                    obs = await asyncio.wait_for(self._queue.get(), timeout=wait_time)
                    batch.append(obs)
                    self._queue.task_done()
                except asyncio.TimeoutError:
                    # Timeout reached, prepare to flush whatever is inside the batch
                    pass

                # Flush conditions
                if len(batch) >= target_batch_size or (batch and time.time() - last_flush >= max_wait_seconds):
                    # Perform database write batch transaction
                    await self.process_batch(batch)
                    batch.clear()
                    last_flush = time.time()

            except asyncio.CancelledError:
                # Shutdown triggered
                break
            except Exception as e:
                VeronicaLogger.error(f"Error in Observation Nervous System queue loop: {e}")
                await asyncio.sleep(1.0)

        # Flush any remaining items before completely terminating
        if batch:
            try:
                await self.process_batch(batch)
            except Exception:
                pass
