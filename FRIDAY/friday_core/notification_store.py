"""
FRIDAY/friday_core/notification_store.py
──────────────────────────────────────────
Thread-safe in-memory store for notifications received from the phone.

The Flutter app sends NOTIFICATION messages whenever a new notification
arrives on the device. This store caches the last N notifications per
device so JARVIS can query them without a round-trip.

Mirrors the TelemetryStore pattern exactly.

Usage
─────
    store = NotificationStore()
    store.add("device-id", payload_dict)       # called by websocket_server
    recent = store.recent("device-id", n=10)   # called by agent / JARVIS
    all_   = store.all_recent(n=20)            # across all devices

Notification payload schema (sent by Flutter)
──────────────────────────────────────────────
    {
        "package_name":     str,
        "app_name":         str,
        "title":            str,
        "content":          str,
        "timestamp_ms":     int,    # Unix epoch milliseconds
        "notification_id":  int,
        "is_ongoing":       bool,
        "is_group_summary": bool,
    }
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any


# ── Notification record ───────────────────────────────────────────────────────

@dataclass
class NotificationRecord:
    device_id:       str
    package_name:    str
    app_name:        str
    title:           str
    content:         str
    timestamp_ms:    int          # from phone (epoch ms)
    notification_id: int
    is_ongoing:      bool  = False
    is_group_summary: bool = False
    received_at:     float = field(default_factory=time.time)

    @property
    def timestamp_iso(self) -> str:
        import datetime
        dt = datetime.datetime.fromtimestamp(self.timestamp_ms / 1000)
        return dt.strftime("%Y-%m-%d %H:%M:%S")

    @property
    def age_seconds(self) -> float:
        return time.time() - self.received_at

    def to_dict(self) -> dict:
        return {
            "device_id":       self.device_id,
            "package_name":    self.package_name,
            "app_name":        self.app_name,
            "title":           self.title,
            "content":         self.content,
            "timestamp_ms":    self.timestamp_ms,
            "timestamp_iso":   self.timestamp_iso,
            "notification_id": self.notification_id,
            "is_ongoing":      self.is_ongoing,
            "is_group_summary": self.is_group_summary,
            "received_at":     self.received_at,
            "age_seconds":     round(self.age_seconds, 1),
        }

    def summary(self) -> str:
        """One-line summary for JARVIS TTS."""
        content_preview = (
            self.content[:80] + "…"
            if len(self.content) > 80
            else self.content
        )
        if content_preview:
            return f"{self.app_name}: {self.title} — {content_preview}"
        return f"{self.app_name}: {self.title}"


# ── Store ─────────────────────────────────────────────────────────────────────

class NotificationStore:
    """
    Thread-safe ring-buffer store of recent notifications per device.

    max_per_device: maximum notifications kept per device (oldest dropped).
    """

    def __init__(self, max_per_device: int = 100) -> None:
        self._max    = max_per_device
        self._data:  dict[str, deque[NotificationRecord]] = {}
        self._lock   = threading.Lock()
        self._total  = 0

    def add(self, device_id: str, payload: dict[str, Any]) -> NotificationRecord:
        """
        Store a new notification from a device.
        Called by FridayServer._on_notification() on every NOTIFICATION message.
        """
        record = NotificationRecord(
            device_id       = device_id,
            package_name    = str(payload.get("package_name",    "")),
            app_name        = str(payload.get("app_name",        "")),
            title           = str(payload.get("title",           "")),
            content         = str(payload.get("content",         "")),
            timestamp_ms    = int(payload.get("timestamp_ms",    0)),
            notification_id = int(payload.get("notification_id", 0)),
            is_ongoing      = bool(payload.get("is_ongoing",     False)),
            is_group_summary = bool(payload.get("is_group_summary", False)),
        )
        with self._lock:
            if device_id not in self._data:
                self._data[device_id] = deque(maxlen=self._max)
            self._data[device_id].append(record)
            self._total += 1
        return record

    def recent(self, device_id: str, n: int = 10) -> list[NotificationRecord]:
        """Return the n most recent notifications for a device."""
        with self._lock:
            buf = self._data.get(device_id)
            if not buf:
                return []
            items = list(buf)
        return items[-n:]

    def all_recent(self, n: int = 20) -> list[NotificationRecord]:
        """Return the n most recent notifications across all devices, newest first."""
        with self._lock:
            all_items: list[NotificationRecord] = []
            for buf in self._data.values():
                all_items.extend(buf)
        all_items.sort(key=lambda r: r.received_at, reverse=True)
        return all_items[:n]

    def clear(self, device_id: str) -> None:
        with self._lock:
            self._data.pop(device_id, None)

    @property
    def total_received(self) -> int:
        return self._total

    @property
    def device_count(self) -> int:
        with self._lock:
            return len(self._data)


# ── Module-level singleton ────────────────────────────────────────────────────

notification_store = NotificationStore()
