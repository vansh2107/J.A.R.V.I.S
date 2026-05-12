"""
FRIDAY/friday_core/telemetry_store.py
──────────────────────────────────────
Thread-safe in-memory store for device telemetry.

The Flutter app sends periodic STATUS messages containing battery,
Wi-Fi, and device info. This store caches the latest snapshot per
device so JARVIS can query it instantly without a round-trip.

Usage
─────
    store = TelemetryStore()                    # or use the singleton
    store.update("device-id", payload_dict)     # called by websocket_server
    snap  = store.get("device-id")              # called by agent / JARVIS
    snap  = store.get_any()                     # first available device

Telemetry payload schema (sent by Flutter)
──────────────────────────────────────────
    {
        "battery_pct":   int,       # 0-100
        "is_charging":   bool,
        "wifi_ssid":     str,       # "" if disconnected
        "wifi_connected": bool,
        "device_name":   str,
        "platform":      str,       # "android"
        "app_version":   str,
    }
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


# ── Telemetry snapshot ────────────────────────────────────────────────────────

@dataclass
class TelemetrySnapshot:
    device_id:     str
    device_name:   str   = "Unknown"
    battery_pct:   int   = -1          # -1 = not yet received
    is_charging:   bool  = False
    wifi_ssid:     str   = ""
    wifi_connected: bool = False
    platform:      str   = "android"
    app_version:   str   = "0.0.0"
    received_at:   float = field(default_factory=time.time)
    raw:           dict[str, Any] = field(default_factory=dict)

    @property
    def age_seconds(self) -> float:
        return time.time() - self.received_at

    @property
    def is_stale(self) -> bool:
        """True if no telemetry received in the last 2 minutes."""
        return self.age_seconds > 120

    @property
    def battery_known(self) -> bool:
        return self.battery_pct >= 0

    def battery_summary(self) -> str:
        """Human-readable battery string for JARVIS TTS."""
        if not self.battery_known:
            return "Battery level unknown."
        charge_str = "charging" if self.is_charging else "not charging"
        return (
            f"Battery is at {self.battery_pct} percent, {charge_str}, Boss."
        )

    def full_summary(self) -> str:
        """Full telemetry summary for JARVIS TTS."""
        parts = [self.battery_summary()]
        if self.wifi_connected and self.wifi_ssid:
            parts.append(f"Connected to Wi-Fi: {self.wifi_ssid}.")
        elif not self.wifi_connected:
            parts.append("Wi-Fi is off.")
        return " ".join(parts)

    def to_dict(self) -> dict:
        return {
            "device_id":     self.device_id,
            "device_name":   self.device_name,
            "battery_pct":   self.battery_pct,
            "is_charging":   self.is_charging,
            "wifi_ssid":     self.wifi_ssid,
            "wifi_connected": self.wifi_connected,
            "platform":      self.platform,
            "app_version":   self.app_version,
            "received_at":   self.received_at,
            "age_seconds":   round(self.age_seconds, 1),
            "is_stale":      self.is_stale,
        }


# ── Store ─────────────────────────────────────────────────────────────────────

class TelemetryStore:
    """
    Thread-safe in-memory cache of the latest telemetry per device.

    Designed to be called from both the asyncio server thread
    (update) and the JARVIS main thread (get).
    """

    def __init__(self) -> None:
        self._data: dict[str, TelemetrySnapshot] = {}
        self._lock = threading.Lock()

    def update(self, device_id: str, payload: dict[str, Any]) -> TelemetrySnapshot:
        """
        Store the latest telemetry for a device.
        Called by FridayServer._on_status() on every STATUS message.
        """
        snap = TelemetrySnapshot(
            device_id     = device_id,
            device_name   = payload.get("device_name",   "Unknown"),
            battery_pct   = int(payload.get("battery_pct",   -1)),
            is_charging   = bool(payload.get("is_charging",  False)),
            wifi_ssid     = str(payload.get("wifi_ssid",     "")),
            wifi_connected = bool(payload.get("wifi_connected", False)),
            platform      = str(payload.get("platform",     "android")),
            app_version   = str(payload.get("app_version",  "0.0.0")),
            received_at   = time.time(),
            raw           = payload,
        )
        with self._lock:
            self._data[device_id] = snap
        return snap

    def get(self, device_id: str) -> TelemetrySnapshot | None:
        """Return the latest snapshot for a specific device, or None."""
        with self._lock:
            return self._data.get(device_id)

    def get_any(self) -> TelemetrySnapshot | None:
        """Return the most recently updated snapshot across all devices."""
        with self._lock:
            if not self._data:
                return None
            return max(self._data.values(), key=lambda s: s.received_at)

    def all(self) -> list[TelemetrySnapshot]:
        with self._lock:
            return list(self._data.values())

    def clear(self, device_id: str) -> None:
        with self._lock:
            self._data.pop(device_id, None)

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._data)


# ── Module-level singleton ────────────────────────────────────────────────────
# Shared between websocket_server.py and agent.py without circular imports.

telemetry_store = TelemetryStore()
