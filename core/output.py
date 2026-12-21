"""Minimal OutputSink protocol and safe default implementations.

Breaks circular back-imports into ``jarvis.py`` by giving lower-level modules
an explicit, dependency-free contract for emitting user-facing text/speech
without importing the main application module.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import List, Protocol, runtime_checkable


@runtime_checkable
class OutputSink(Protocol):
    """Contract for user-facing text and speech output."""

    def say(self, text: str, color: str = "", *, voice: str = "male") -> None:
        """Emit a response asynchronously (display/dashboard + optional TTS)."""
        ...

    def say_sync(self, text: str, color: str = "", *, voice: str = "male") -> None:
        """Emit a response and block until spoken output finishes."""
        ...


class NullOutputSink:
    """No-op OutputSink for silent/headless operation and unit tests."""

    def say(self, text: str, color: str = "", *, voice: str = "male") -> None:
        return None

    def say_sync(self, text: str, color: str = "", *, voice: str = "male") -> None:
        return None


@dataclass(frozen=True)
class OutputRecord:
    """Single captured output call from ``BufferingOutputSink``."""

    text: str
    color: str = ""
    voice: str = "male"
    sync: bool = False


class BufferingOutputSink:
    """Thread-safe OutputSink that records output for replay or test assertions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: List[OutputRecord] = []

    def say(self, text: str, color: str = "", *, voice: str = "male") -> None:
        with self._lock:
            self._records.append(OutputRecord(text=str(text), color=color, voice=voice, sync=False))

    def say_sync(self, text: str, color: str = "", *, voice: str = "male") -> None:
        with self._lock:
            self._records.append(OutputRecord(text=str(text), color=color, voice=voice, sync=True))

    def records(self) -> List[OutputRecord]:
        with self._lock:
            return list(self._records)

    def clear(self) -> None:
        with self._lock:
            self._records.clear()

    def flush_to(self, sink: OutputSink) -> int:
        """Replay all buffered records to ``sink`` in FIFO order and clear them."""
        with self._lock:
            pending = self._records
            self._records = []
        for rec in pending:
            if rec.sync:
                sink.say_sync(rec.text, rec.color, voice=rec.voice)
            else:
                sink.say(rec.text, rec.color, voice=rec.voice)
        return len(pending)
