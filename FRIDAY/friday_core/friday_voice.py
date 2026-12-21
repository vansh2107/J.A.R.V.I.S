"""
FRIDAY/friday_core/friday_voice.py
──────────────────────────────────
Single entry for FRIDAY → JARVIS voice + terminal line.

Uses an injected OutputSink so FRIDAY feedback matches the rest of JARVIS
without importing ``jarvis.py``. Calls from the asyncio server thread are
dispatched on a short-lived daemon thread so we never block the WebSocket loop.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

log = logging.getLogger("friday.voice")

_output_sink: Any = None


def set_output_sink(sink: Any) -> None:
    """Register the OutputSink injected by the composition root."""
    global _output_sink
    _output_sink = sink


def friday_jarvis_say(
    text: str,
    *,
    blocking: bool = False,
    output: Any = None,
) -> None:
    """
    Speak [text] through the injected OutputSink (female voice, cyan line).

    Args:
        text: Plain language for the user (no ANSI).
        blocking: If True, run on caller thread (use sparingly from main thread only).
        output: Optional per-call OutputSink overriding the configured sink.
    """
    if not (text and str(text).strip()):
        return

    clean_text = str(text).strip()

    def _run() -> None:
        sink = output if output is not None else _output_sink
        if sink is None:
            log.warning("FRIDAY output sink not configured; message not spoken: %r", clean_text[:200])
            return
        try:
            from utilities.colors import Colors

            col = getattr(Colors, "CYAN", "") or ""
        except Exception:
            col = ""
        try:
            sink.say(clean_text, col, voice="female")
        except Exception as exc:
            log.warning("FRIDAY OutputSink.say failed: %s  text=%r", exc, clean_text[:200])

    if blocking:
        _run()
    else:
        threading.Thread(target=_run, daemon=True, name="friday-jarvis-say").start()
