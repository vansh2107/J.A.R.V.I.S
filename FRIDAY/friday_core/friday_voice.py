"""
FRIDAY/friday_core/friday_voice.py
──────────────────────────────────
Single entry for FRIDAY → JARVIS voice + terminal line.

Uses jarvis.jarvis_say() so FRIDAY feedback matches the rest of JARVIS (print + TTS).
Calls from the asyncio server thread are dispatched on a short-lived daemon thread
so we never block the WebSocket loop.
"""

from __future__ import annotations

import logging
import threading

log = logging.getLogger("friday.voice")


def friday_jarvis_say(text: str, *, blocking: bool = False) -> None:
    """
    Speak [text] through JARVIS (jarvis_say = coloured line + TTS queue).

    Args:
        text: Plain language for the user (no ANSI).
        blocking: If True, run on caller thread (use sparingly from main thread only).
    """
    if not (text and str(text).strip()):
        return

    def _run() -> None:
        try:
            import jarvis as _j

            col = getattr(getattr(_j, "Colors", None), "CYAN", "") or ""
            _j.jarvis_say(str(text).strip(), col, voice="female")
        except Exception as exc:
            log.warning("FRIDAY jarvis_say failed: %s  text=%r", exc, text[:200])

    if blocking:
        _run()
    else:
        threading.Thread(target=_run, daemon=True, name="friday-jarvis-say").start()
