from __future__ import annotations

import asyncio
import dataclasses
import inspect
import itertools
import json
import logging
import os
import queue
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from core.ecosystem_events import Subsystem, Topics, canonical_topic

__all__ = [
    "EventPriority",
    "Event",
    "EventBus",
    "bus",
    "Subsystem",
    "Topics",
    "canonical_topic",
]


class EventPriority(Enum):
    CRITICAL = 0
    HIGH = 1
    MEDIUM = 2
    LOW = 3
    BACKGROUND = 4


@dataclass
class Event:
    event_type: str
    payload: Dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    source_agent: str = "unknown"
    priority: EventPriority = EventPriority.MEDIUM
    correlation_id: Optional[str] = None
    session_id: Optional[str] = None
    subsystem: str = field(default_factory=lambda: Subsystem.JARVIS.value)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["priority"] = self.priority.name
        return d


class EventBus:
    """
    Central async pub/sub for JARVIS, VISION, and FRIDAY.

    * Topics are canonical snake_case internally; legacy PascalCase still works.
    * Handlers run off the publisher thread (thread pool or asyncio loop).
    * Cross-event ordering respects Event.priority (lower enum value = sooner).
    * JSONL history for observability and replay.
    """

    def __init__(self, log_file: str = "logs/event_history.jsonl", max_workers: int = 16):
        self._subs: Dict[str, List[Tuple[int, int, Callable[[Event], None], Callable[..., Any]]]] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="EventBus")
        self.log_file = log_file
        self._async_loop: Optional[asyncio.AbstractEventLoop] = None
        self._async_loop_lock = threading.Lock()

        self._pq: queue.PriorityQueue = queue.PriorityQueue()
        self._seq = itertools.count()
        self._dispatch_thread: Optional[threading.Thread] = None
        self._dispatch_alive = threading.Event()
        self._shutdown = False

        os.makedirs(os.path.dirname(self.log_file) or ".", exist_ok=True)

    def set_async_loop(self, loop: Optional[asyncio.AbstractEventLoop]) -> None:
        """Register the main asyncio loop so async handlers can be scheduled safely."""
        with self._async_loop_lock:
            self._async_loop = loop

    def subscribe(
        self,
        event_type: str,
        callback: Callable[..., Any],
        handler_order: int = 100,
    ) -> None:
        """Subscribe; callbacks may be ``(event: Event)`` or legacy ``(name, payload)``."""
        key = canonical_topic(event_type) if event_type != "*" else "*"
        wrapped = self._wrap_callback(callback)
        with self._lock:
            lst = self._subs.setdefault(key, [])
            seq = len(lst)
            lst.append((handler_order, seq, wrapped, callback))
            lst.sort(key=lambda t: (t[0], t[1]))
        logging.debug("EventBus: subscribed %s (canonical=%s)", event_type, key)

    def unsubscribe(self, event_type: str, callback: Callable[..., Any]) -> None:
        key = canonical_topic(event_type) if event_type != "*" else "*"
        with self._lock:
            if key not in self._subs:
                return
            # Compare by equality, not identity: a bound method such as
            # `handler.on_event` is a fresh object on every attribute access,
            # so an identity check would never match and the subscriber would
            # stay registered after unsubscribing.
            self._subs[key] = [t for t in self._subs[key] if t[3] != callback]

    def publish(
        self,
        event: Union[Event, str],
        payload: Optional[Dict[str, Any]] = None,
        priority: EventPriority = EventPriority.MEDIUM,
        source: str = "system",
        correlation_id: Optional[str] = None,
        subsystem: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        if isinstance(event, str):
            ev = Event(
                event_type=canonical_topic(event),
                payload=payload or {},
                priority=priority,
                source_agent=source,
                correlation_id=correlation_id,
                session_id=session_id,
                subsystem=(subsystem or Subsystem.JARVIS.value),
            )
        else:
            ev = dataclasses.replace(
                event,
                event_type=canonical_topic(event.event_type),
                subsystem=subsystem if subsystem is not None else event.subsystem,
            )

        self._ensure_dispatcher()
        self._executor.submit(self._log_event, ev)

        with self._lock:
            cbs = [t[2] for t in self._subs.get(ev.event_type, [])]
            cbs.extend(t[2] for t in self._subs.get("*", []))

        self._pq.put((ev.priority.value, next(self._seq), ev, cbs))
        return ev.event_id

    def _ensure_dispatcher(self) -> None:
        with self._lock:
            if self._shutdown:
                return
            if self._dispatch_thread is not None and self._dispatch_thread.is_alive():
                return
            self._dispatch_alive.set()
            self._dispatch_thread = threading.Thread(
                target=self._dispatcher_loop,
                daemon=True,
                name="JARVISEventBusDispatcher",
            )
            self._dispatch_thread.start()

    def _dispatcher_loop(self) -> None:
        while self._dispatch_alive.is_set() and not self._shutdown:
            try:
                _prio, _seq, ev, cbs = self._pq.get(timeout=0.35)
            except queue.Empty:
                continue
            for cb in cbs:
                self._invoke_handler(cb, ev)

    def _invoke_handler(self, callback: Callable[[Event], None], event: Event) -> None:
        original = getattr(callback, "__wrapped__", callback)
        if inspect.iscoroutinefunction(original):
            loop: Optional[asyncio.AbstractEventLoop]
            with self._async_loop_lock:
                loop = self._async_loop
            if loop is not None and loop.is_running():
                try:
                    asyncio.run_coroutine_threadsafe(callback(event), loop)
                except Exception as exc:
                    logging.error("EventBus: async schedule failed %s: %s", event.event_type, exc)
            else:
                logging.debug(
                    "EventBus: async handler skipped (no loop) for %s", event.event_type
                )
            return
        self._executor.submit(self._safe_dispatch, callback, event)

    @staticmethod
    def _wrap_callback(callback: Callable[..., Any]) -> Callable[[Event], None]:
        try:
            sig = inspect.signature(callback)
            params = [
                p
                for p in sig.parameters.values()
                if p.kind
                in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            ]
        except (TypeError, ValueError):
            params = []

        if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values()):

            def wrapped_star(ev: Event) -> Any:
                return callback(ev)

            wrapped_star.__wrapped__ = callback
            return wrapped_star

        if len(params) >= 2:

            def wrapped_legacy(ev: Event) -> Any:
                return callback(ev.event_type, ev.payload)

            wrapped_legacy.__wrapped__ = callback
            return wrapped_legacy

        def wrapped_one(ev: Event) -> Any:
            return callback(ev)

        wrapped_one.__wrapped__ = callback
        return wrapped_one

    def _safe_dispatch(self, callback: Callable[[Event], None], event: Event) -> None:
        try:
            callback(event)
        except Exception as exc:
            logging.error("EventBus: callback error on %s: %s", event.event_type, exc)

    # Rotate the event history once it grows past this many lines, so a
    # long-running instance cannot fill the disk with event logs.
    _EVENT_LOG_MAX_LINES = 20000
    _event_log_lines = 0
    _event_log_checked_at = 0.0

    def _log_event(self, event: Event) -> None:
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(event.to_dict()) + "\n")
            self._event_log_lines += 1
            self._maybe_rotate_event_log()
        except OSError as exc:
            logging.debug("EventBus: logging failed: %s", exc)

    def _maybe_rotate_event_log(self) -> None:
        """Trim the JSONL event history when it exceeds the size cap."""
        now = time.time()
        if now - self._event_log_checked_at < 60:
            return
        self._event_log_checked_at = now
        if self._event_log_lines < self._EVENT_LOG_MAX_LINES:
            return
        try:
            with open(self.log_file, "r", encoding="utf-8") as f:
                lines = f.readlines()
            keep = lines[-(self._EVENT_LOG_MAX_LINES // 2):]
            with open(self.log_file, "w", encoding="utf-8") as f:
                f.writelines(keep)
            self._event_log_lines = len(keep)
            logging.info("EventBus: rotated event history (%d lines kept)", len(keep))
        except OSError as exc:
            logging.debug("EventBus: rotation failed: %s", exc)

    def replay(self, correlation_id: str) -> List[Event]:
        events: List[Event] = []
        if not os.path.exists(self.log_file):
            return events
        try:
            with open(self.log_file, "r", encoding="utf-8") as f:
                for line in f:
                    data = json.loads(line)
                    if data.get("correlation_id") != correlation_id:
                        continue
                    raw_type = data.get("event_type", "")
                    ev = Event(
                        event_type=canonical_topic(raw_type),
                        payload=data.get("payload") or {},
                        event_id=data.get("event_id", str(uuid.uuid4())),
                        timestamp=data.get("timestamp", time.time()),
                        source_agent=data.get("source_agent", "unknown"),
                        priority=EventPriority[data.get("priority", "MEDIUM")],
                        correlation_id=data.get("correlation_id"),
                        session_id=data.get("session_id"),
                        subsystem=data.get("subsystem") or Subsystem.JARVIS.value,
                    )
                    events.append(ev)
        except (OSError, json.JSONDecodeError, KeyError) as exc:
            logging.error("EventBus: replay error: %s", exc)
        return events


bus = EventBus()
