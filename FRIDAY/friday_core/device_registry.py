"""
friday/device_registry.py — Tracks connected Android devices.

Each device that completes the HELLO/WELCOME handshake gets a
DeviceRecord entry.  The registry is the single source of truth for
"which phones are online right now".

Thread-safety: all mutations go through asyncio.Lock so the registry
is safe to use from multiple WebSocket handler coroutines.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine

log = logging.getLogger("friday.registry")


# ── Device record ─────────────────────────────────────────────────────────────

@dataclass
class DeviceRecord:
    device_id:    str
    device_name:  str
    platform:     str                    # "android", "ios", …
    app_version:  str
    connected_at: float = field(default_factory=time.time)
    last_seen:    float = field(default_factory=time.time)
    last_ping_at: float = field(default_factory=time.time)
    metadata:     dict[str, Any] = field(default_factory=dict)

    # websocket handle — not serialised, set by the server
    _ws: Any = field(default=None, repr=False, compare=False)

    @property
    def is_alive(self) -> bool:
        """True if the device sent a pong within the heartbeat timeout window."""
        from friday_core.config import Config
        return (time.time() - self.last_seen) < Config.HEARTBEAT_TIMEOUT

    def touch(self) -> None:
        """Update last-seen timestamp (called on every inbound message)."""
        self.last_seen = time.time()

    def to_dict(self) -> dict:
        return {
            "device_id":   self.device_id,
            "device_name": self.device_name,
            "platform":    self.platform,
            "app_version": self.app_version,
            "connected_at": self.connected_at,
            "last_seen":   self.last_seen,
            "metadata":    self.metadata,
            "alive":       self.is_alive,
        }


# ── Event hook type ───────────────────────────────────────────────────────────

# Hooks receive the DeviceRecord as their only argument.
DeviceHook = Callable[[DeviceRecord], Coroutine[Any, Any, None]]


# ── Registry ──────────────────────────────────────────────────────────────────

class DeviceRegistry:
    """
    Async-safe registry of connected FRIDAY mobile devices.

    Usage
    ─────
        registry = DeviceRegistry()

        # register hooks
        registry.on_connect(my_async_handler)
        registry.on_disconnect(my_async_handler)

        # add / remove devices
        await registry.register(record)
        await registry.unregister(device_id)

        # query
        device = registry.get("device-uuid")
        all_devices = registry.all()
    """

    def __init__(self) -> None:
        self._devices: dict[str, DeviceRecord] = {}
        self._lock = asyncio.Lock()

        self._connect_hooks:    list[DeviceHook] = []
        self._disconnect_hooks: list[DeviceHook] = []

    # ── Hook registration ─────────────────────────────────────────────────────

    def on_connect(self, hook: DeviceHook) -> None:
        """Register a coroutine to call when a device connects."""
        self._connect_hooks.append(hook)

    def on_disconnect(self, hook: DeviceHook) -> None:
        """Register a coroutine to call when a device disconnects."""
        self._disconnect_hooks.append(hook)

    # ── Mutations ─────────────────────────────────────────────────────────────

    async def register(self, record: DeviceRecord) -> None:
        async with self._lock:
            self._devices[record.device_id] = record
        log.info(
            "Device registered  id=%s  name=%s  platform=%s",
            record.device_id, record.device_name, record.platform,
        )
        await self._fire(self._connect_hooks, record)

    async def unregister(self, device_id: str) -> DeviceRecord | None:
        async with self._lock:
            record = self._devices.pop(device_id, None)
        if record:
            log.info(
                "Device unregistered  id=%s  name=%s",
                record.device_id, record.device_name,
            )
            await self._fire(self._disconnect_hooks, record)
        return record

    # ── Queries ───────────────────────────────────────────────────────────────

    def get(self, device_id: str) -> DeviceRecord | None:
        return self._devices.get(device_id)

    def all(self) -> list[DeviceRecord]:
        return list(self._devices.values())

    def alive(self) -> list[DeviceRecord]:
        """Return only devices that are within the heartbeat timeout window."""
        return [d for d in self._devices.values() if d.is_alive]

    @property
    def count(self) -> int:
        return len(self._devices)

    @property
    def alive_count(self) -> int:
        return len(self.alive())

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _fire(self, hooks: list[DeviceHook], record: DeviceRecord) -> None:
        for hook in hooks:
            try:
                await hook(record)
            except Exception as exc:
                log.warning("Device hook raised: %s", exc)
