"""Conversation bus — a tiny, focused pub/sub for the JARVIS <-> user dialogue.

The system already has a general-purpose ``event_bus`` carrying hundreds of
internal events (env.*, automation.*, veronica.*). The web dashboard must show
ONLY the conversation — the user's inputs and JARVIS's spoken replies — and
never that noise. This module is a dedicated, minimal channel for exactly that:

  * ``publish_user(text)``   — the main loop calls this for each typed command.
  * ``publish_jarvis(text)`` — ``jarvis_say`` calls this for each spoken reply.
  * ``subscribe(cb)``        — the dashboard bridge registers a callback.
  * ``recent(n)``            — replay the last n turns to a newly-connected client.

Each turn is a dict: ``{"role": "user"|"jarvis", "text": str, "ts": float}``.

Thread-safe (the main loop and the TTS worker are different threads), and
deliberately dependency-free so it can be imported from anywhere without
pulling in the GUI stack.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable, Deque, Dict, List

Lock = threading.Lock


class ConversationBus:
    """In-process pub/sub for conversation turns, with a bounded replay buffer."""

    # An identical user turn published twice within this many seconds is a
    # double echo (the call site AND handle_command both mirroring input),
    # not the user saying the same thing twice.
    _DEDUPE_WINDOW = 2.0

    def __init__(self, max_history: int = 200):
        self._lock = Lock()
        self._subscribers: List[Callable[[Dict], None]] = []
        self._history: Deque[Dict] = deque(maxlen=max_history)
        self._last_user: Dict = {}

    # ── Publishing ──────────────────────────────────────────────────────────

    def publish_user(self, text: str) -> None:
        now = time.time()
        if (self._last_user.get("text") == str(text)
                and now - self._last_user.get("ts", 0.0) < self._DEDUPE_WINDOW):
            return
        self._last_user = {"text": str(text), "ts": now}
        self._publish({"role": "user", "text": str(text), "ts": now})

    def publish_jarvis(self, text: str) -> None:
        self._publish({"role": "jarvis", "text": str(text), "ts": time.time()})

    def publish_typing(self, on: bool) -> None:
        """Signal that JARVIS is (or has finished) composing a reply.

        Rendered by the dashboard as a 'JARVIS is typing…' indicator. Not
        stored in the replay history (it is transient state, not a turn)."""
        turn = {"role": "typing", "on": bool(on), "ts": time.time()}
        with self._lock:
            subscribers = list(self._subscribers)
        for cb in subscribers:
            try:
                cb(turn)
            except Exception:
                pass

    def publish_status(self, text: str) -> None:
        """Broadcast a system status line ('online', 'offline'), not stored as
        a conversation turn."""
        turn = {"role": "status", "text": str(text), "ts": time.time()}
        with self._lock:
            subscribers = list(self._subscribers)
        for cb in subscribers:
            try:
                cb(turn)
            except Exception:
                pass

    def _publish(self, turn: Dict) -> None:
        with self._lock:
            self._history.append(turn)
            subscribers = list(self._subscribers)
        # Notify outside the lock so a slow subscriber can't block the producer.
        for cb in subscribers:
            try:
                cb(turn)
            except Exception:
                # A broken dashboard subscriber must never break the CLI.
                pass

    # ── Subscription ────────────────────────────────────────────────────────

    def subscribe(self, cb: Callable[[Dict], None]) -> None:
        with self._lock:
            self._subscribers.append(cb)

    def unsubscribe(self, cb: Callable[[Dict], None]) -> None:
        with self._lock:
            if cb in self._subscribers:
                self._subscribers.remove(cb)

    # ── Replay ──────────────────────────────────────────────────────────────

    def recent(self, n: int = 50) -> List[Dict]:
        """Return up to the last ``n`` turns, oldest first."""
        with self._lock:
            items = list(self._history)
        return items[-n:] if n else items


# Module-level singleton — jarvis.py and the dashboard both import this.
conversation_bus = ConversationBus()