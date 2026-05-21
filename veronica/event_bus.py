"""
Asynchronous Event Bus Bridge for the VERONICA subsystem.
Subscribes to the central J.A.R.V.I.S event bus and routes events to an internal asyncio-based queue.
This prevents high-frequency events from blocking the core execution threads.
"""

from __future__ import annotations
import asyncio
import inspect
from typing import Any, Callable, Dict, List, Optional, Union
from veronica.interfaces import IEventBus, IEvent, ILifecycle
from veronica.logging import VeronicaLogger

# Lazy load JARVIS event bus to prevent top-level import locks
def _get_jarvis_bus() -> Any:
    try:
        from event_bus import bus
        return bus
    except ImportError:
        VeronicaLogger.warning("Could not import central JARVIS EventBus. Operating in standalone mode.")
        return None


class VeronicaEventBusBridge(IEventBus, ILifecycle):
    """Bridges J.A.R.V.I.S event bus with VERONICA's async queue."""

    def __init__(self) -> None:
        self._subs: Dict[str, List[Callable[..., Any]]] = {}
        self._queue: Optional[asyncio.Queue] = None
        self._worker_task: Optional[asyncio.Task] = None
        self._running = False
        self._lock = asyncio.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    async def initialize(self) -> None:
        """Initialize the event bus bridge (ILifecycle implementation)."""
        await self.start()

    async def shutdown(self) -> None:
        """Shutdown the event bus bridge (ILifecycle implementation)."""
        await self.stop()

    async def start(self) -> None:
        """Start the async queue worker and hook into JARVIS event bus."""
        async with self._lock:
            if self._running:
                return

            VeronicaLogger.debug("Starting VERONICA Event Bus Bridge...")
            self._queue = asyncio.Queue()
            self._running = True
            self._loop = asyncio.get_running_loop()
            self._worker_task = asyncio.create_task(self._queue_worker())

            # Register standard bridge subscription to central JARVIS bus
            jarvis_bus = _get_jarvis_bus()
            if jarvis_bus is not None:
                # Subscriptions route everything to bridge callback
                jarvis_bus.subscribe("*", self._on_jarvis_event)
                # Register the current loop to ensure thread-safety
                jarvis_bus.set_async_loop(self._loop)

            VeronicaLogger.debug("VERONICA Event Bus Bridge is online.")

    async def stop(self) -> None:
        """Stop processing and unhook from the central bus."""
        async with self._lock:
            if not self._running:
                return

            VeronicaLogger.debug("Stopping VERONICA Event Bus Bridge...")
            self._running = False
            
            # Unsubscribe from JARVIS bus
            jarvis_bus = _get_jarvis_bus()
            if jarvis_bus is not None:
                jarvis_bus.unsubscribe("*", self._on_jarvis_event)

            # Cancel worker task
            if self._worker_task is not None:
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except asyncio.CancelledError:
                    pass
                self._worker_task = None

            self._queue = None
            VeronicaLogger.debug("VERONICA Event Bus Bridge is offline.")

    def subscribe(self, event_type: str, callback: Callable[..., Any], handler_order: int = 100) -> None:
        """Subscribe to a VERONICA event topic."""
        # Clean topic canonical names
        key = event_type.lower().strip()
        if key not in self._subs:
            self._subs[key] = []
        self._subs[key].append(callback)
        VeronicaLogger.debug(f"EventBus: registered subscription for topic '{key}'")

    def unsubscribe(self, event_type: str, callback: Callable[..., Any]) -> None:
        """Unsubscribe from a VERONICA event topic."""
        key = event_type.lower().strip()
        if key in self._subs and callback in self._subs[key]:
            self._subs[key].remove(callback)
            VeronicaLogger.debug(f"EventBus: unregistered subscription for topic '{key}'")

    def publish(
        self,
        event: Union[IEvent, str],
        payload: Optional[Dict[str, Any]] = None,
        priority: Any = None,
        source: str = "veronica",
        correlation_id: Optional[str] = None,
        subsystem: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Publish an event. Broadcasts to both local async handlers and central JARVIS bus."""
        jarvis_bus = _get_jarvis_bus()

        if isinstance(event, str):
            event_type = event
            ev_payload = payload or {}
        else:
            event_type = event.event_type
            ev_payload = event.payload
            source = event.source_agent
            correlation_id = event.correlation_id
            session_id = event.session_id

        # Publish to central JARVIS bus
        event_id = ""
        if jarvis_bus is not None:
            try:
                event_id = jarvis_bus.publish(
                    event=event_type,
                    payload=ev_payload,
                    source=source,
                    correlation_id=correlation_id,
                    subsystem=(subsystem or "veronica"),
                    session_id=session_id
                )
            except Exception as e:
                VeronicaLogger.debug(f"Failed to publish to JARVIS bus: {e}")

        # Route locally (immediately queue it so local handlers get it async)
        if self._running and self._queue is not None:
            # Reconstruct structured Dict for queue
            local_event = {
                "event_type": event_type.lower().strip(),
                "payload": ev_payload,
                "event_id": event_id,
                "source_agent": source,
                "correlation_id": correlation_id,
                "session_id": session_id,
                "subsystem": subsystem or "veronica"
            }
            # Put event in queue without blocking publisher thread
            asyncio.get_running_loop().call_soon_threadsafe(
                self._queue.put_nowait, local_event
            )

        return event_id

    def _on_jarvis_event(self, event_or_name: Any) -> None:
        """Handler triggered by the central J.A.R.V.I.S event bus."""
        if not self._running or self._queue is None:
            return

        # Reconstruct standard event format from J.A.R.V.I.S bus
        # Note: JARVIS bus could pass in the Event object or (name, payload) depending on wrap
        if hasattr(event_or_name, "event_type"):
            event_type = event_or_name.event_type
            ev_payload = event_or_name.payload
            source = event_or_name.source_agent
            correlation_id = event_or_name.correlation_id
            session_id = event_or_name.session_id
            subsystem = event_or_name.subsystem
            event_id = event_or_name.event_id
        else:
            event_type = str(event_or_name)
            ev_payload = {}
            source = "jarvis_bus"
            correlation_id = None
            session_id = None
            subsystem = "jarvis"
            event_id = ""

        # Filter out echo events published by VERONICA herself to avoid loops
        if subsystem == "veronica" and source == "veronica":
            return

        local_event = {
            "event_type": event_type.lower().strip(),
            "payload": ev_payload,
            "event_id": event_id,
            "source_agent": source,
            "correlation_id": correlation_id,
            "session_id": session_id,
            "subsystem": subsystem
        }

        # Put event into the queue in a thread-safe manner
        if self._loop is not None and self._loop.is_running():
            try:
                self._loop.call_soon_threadsafe(self._queue.put_nowait, local_event)
            except Exception as e:
                VeronicaLogger.error(f"EventBus Bridge: Failed to queue event thread-safely: {e}")
        else:
            try:
                loop = asyncio.get_running_loop()
                loop.call_soon_threadsafe(self._queue.put_nowait, local_event)
            except RuntimeError:
                # Catch event loops that aren't running yet during early bootstrap
                pass

    async def _queue_worker(self) -> None:
        """Continuous async worker that pulls events from queue and dispatches them."""
        while self._running:
            try:
                event = await self._queue.get()
                topic = event["event_type"]

                # Resolve subscribers (exact match + wildcards)
                handlers = []
                if topic in self._subs:
                    handlers.extend(self._subs[topic])
                if "*" in self._subs:
                    handlers.extend(self._subs["*"])

                # Dispatch concurrently to handlers
                if handlers:
                    tasks = []
                    for handler in handlers:
                        # Determine how to call this handler based on its signature
                        try:
                            sig = inspect.signature(handler)
                            params = [
                                p
                                for p in sig.parameters.values()
                                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                            ]
                            num_params = len(params)
                        except Exception:
                            num_params = 1

                        if num_params >= 2:
                            args = (event.get("payload", {}), event.get("source_agent", "unknown"))
                        else:
                            args = (event,)

                        if asyncio.iscoroutinefunction(handler):
                            tasks.append(handler(*args))
                        else:
                            # Run synchronous callbacks in executor to avoid blocking queue
                            tasks.append(asyncio.to_thread(handler, *args))
                    
                    if tasks:
                        results = await asyncio.gather(*tasks, return_exceptions=True)
                        for res, h in zip(results, handlers):
                            if isinstance(res, Exception):
                                VeronicaLogger.error(f"EventBus Bridge: Exception in handler {h}: {res}", exc_info=res)

                self._queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                VeronicaLogger.error(f"Error in EventBus Bridge worker: {e}")
                await asyncio.sleep(1)  # Throttle crash loops
