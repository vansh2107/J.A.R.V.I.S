"""
Lifecycle Manager for VERONICA.
Coordinates the initialization and teardown of registered cognitive subsystem engines in correct dependency order.
"""

from __future__ import annotations
import asyncio
from typing import Dict, List, Optional
from veronica.interfaces import ILifecycle
from veronica.logging import VeronicaLogger


class ServiceState:
    DORMANT = "dormant"
    INITIALIZING = "initializing"
    ACTIVE = "active"
    FAILED = "failed"
    SHUTTING_DOWN = "shutting_down"


class VeronicaLifecycleManager(ILifecycle):
    """Manages start, stop, and status tracking for all VERONICA subsystems."""

    def __init__(self) -> None:
        self._services: List[ILifecycle] = []
        self._service_states: Dict[ILifecycle, str] = {}
        self._background_tasks: List[asyncio.Task] = []
        self._is_active = False
        self._lock = asyncio.Lock()

    def register_service(self, service: ILifecycle) -> None:
        """Register a service with the lifecycle coordinator."""
        if service not in self._services:
            self._services.append(service)
            self._service_states[service] = ServiceState.DORMANT
            VeronicaLogger.debug(f"Lifecycle: Registered service {service.__class__.__name__}")

    def track_background_task(self, task: asyncio.Task) -> None:
        """Register a background task so it can be monitored and cancelled on shutdown."""
        self._background_tasks.append(task)
        # Clean up already completed tasks
        self._background_tasks = [t for t in self._background_tasks if not t.done()]

    async def initialize(self) -> None:
        """Boot sequence: Starts all services in the exact order they were registered."""
        async with self._lock:
            if self._is_active:
                VeronicaLogger.warning("Lifecycle: Subsystem is already active. Skipping duplicate boot.")
                return

            VeronicaLogger.info("Starting VERONICA Cognitive Companion boot sequence...")
            self._is_active = True

            for service in self._services:
                service_name = service.__class__.__name__
                try:
                    self._service_states[service] = ServiceState.INITIALIZING
                    VeronicaLogger.debug(f"Lifecycle: Initializing service '{service_name}'...")
                    
                    # Initialize the service
                    await service.initialize()
                    
                    self._service_states[service] = ServiceState.ACTIVE
                    VeronicaLogger.debug(f"Lifecycle: Service '{service_name}' is active.")
                except Exception as e:
                    self._service_states[service] = ServiceState.FAILED
                    VeronicaLogger.error(f"Lifecycle: Boot failed for service '{service_name}': {e}")
                    # In production, we keep going or trigger self-healing, but we log the critical issue
                    raise RuntimeError(f"Service {service_name} failed to boot: {e}") from e

            VeronicaLogger.info("VERONICA is fully loaded and integrated with J.A.R.V.I.S.")

    async def shutdown(self) -> None:
        """Shutdown sequence: Tear down services in reverse registration order."""
        async with self._lock:
            if not self._is_active:
                return

            VeronicaLogger.info("Initiating VERONICA graceful shutdown sequence...")
            self._is_active = False

            # 1. Cancel background loop tasks
            VeronicaLogger.debug(f"Lifecycle: Cancelling {len(self._background_tasks)} background workers...")
            for task in self._background_tasks:
                if not task.done():
                    task.cancel()
            
            if self._background_tasks:
                await asyncio.gather(*self._background_tasks, return_exceptions=True)
                self._background_tasks.clear()

            # 2. Shutdown services in reverse order
            for service in reversed(self._services):
                service_name = service.__class__.__name__
                if self._service_states.get(service) != ServiceState.ACTIVE:
                    continue

                try:
                    self._service_states[service] = ServiceState.SHUTTING_DOWN
                    VeronicaLogger.debug(f"Lifecycle: Shutting down service '{service_name}'...")
                    
                    # Call shutdown
                    await service.shutdown()
                    
                    self._service_states[service] = ServiceState.DORMANT
                    VeronicaLogger.debug(f"Lifecycle: Service '{service_name}' is dormant.")
                except Exception as e:
                    self._service_states[service] = ServiceState.FAILED
                    VeronicaLogger.error(f"Lifecycle: Teardown failed for service '{service_name}': {e}")

            VeronicaLogger.info("VERONICA graceful teardown complete.")

    def get_service_states(self) -> Dict[str, str]:
        """Get the current state of all registered services."""
        return {service.__class__.__name__: state for service, state in self._service_states.items()}
