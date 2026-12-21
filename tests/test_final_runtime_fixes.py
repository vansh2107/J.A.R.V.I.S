"""Regression tests for Final Runtime Fixes: multi-turn continuity & Google Tasks routing."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import config  # noqa: F401
from core.dialogue_continuity import DialogueContinuityEngine
from core.dialogue_state import DialogueStateManager


def _make_engine():
    import jarvis

    eng = jarvis.JarvisEngine.__new__(jarvis.JarvisEngine)
    eng.memory = MagicMock()
    return eng


def test_continuity_retains_api_examples_across_intervening_commands() -> None:
    """Bug 1: short intervening commands must not evict earlier examples."""
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_turn("user", "What is an API?")
    dc.record_turn("jarvis", "An API lets two software applications communicate.")
    dc.record_turn("user", "Give me some examples.")
    dc.record_turn("jarvis", "Examples: REST API, GraphQL API, and Google Maps API.")
    for cmd, reply in [
        ("mute", "Voice output muted, Boss."),
        ("unmute", "Voice output restored, Boss."),
        ("lock my pc", "Confirm lock, Boss?"),
        ("no", "Cancelled."),
        ("calendar today", "No events."),
    ]:
        dc.record_turn("user", cmd)
        dc.record_turn("jarvis", reply)

    eng = _make_engine()
    with (
        patch("core.dialogue_continuity.continuity_engine", dc),
        patch("core.dialogue_state.dialogue_state", DialogueStateManager()),
        patch("modules.persistent_memory.get_memory_summary", return_value=""),
        patch("awareness.reminders.TaskReminder.get_pending_tasks", return_value=[]),
    ):
        ctx = eng._build_ai_context()

    joined = " ".join(t["jarvis"] for t in ctx["history"])
    assert "GraphQL API" in joined
    assert "Google Maps API" in joined


def test_google_tasks_phrases_route_to_tasks_service() -> None:
    """Bug 2: 'google tasks' / 'show my google tasks' must hit _gservices, not fall to LLM."""
    import jarvis

    eng = _make_engine()
    fake_gsvc = MagicMock()
    fake_gsvc.list_tasks.return_value = "t1  [needsAction]    Buy milk"
    fake_gsvc.tasks_summary.return_value = "You have 1 open task(s): Buy milk"
    spoken = []

    with (
        patch.object(jarvis, "_gservices", fake_gsvc),
        patch.object(jarvis, "jarvis_say", lambda msg, *_a, **_k: spoken.append(msg)),
        patch.object(eng, "_record_turn"),
    ):
        for phrase in ("google tasks", "my google tasks", "show my google tasks", "get my tasks"):
            assert eng._handle_google_command(phrase, phrase) is True

    assert fake_gsvc.list_tasks.call_count >= 2
    assert any("Buy milk" in s for s in spoken)
