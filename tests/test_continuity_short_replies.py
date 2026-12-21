"""Regression tests for conversational continuity of short messages.

The bug: JARVIS says "Still here, Boss. What are we tackling next?"; the user
replies "you" or "fix yourself" and gets a generic reset, because
  1. proactive lines were never recorded as conversation turns,
  2. the continuity history was lost on every restart,
  3. short dangling replies went to a history-less intent router,
  4. companion chatter fired into an active conversation.

The fix: proactive lines are recorded (record_assistant_turn), history
persists, jarvis._build_ai_context carries assistant-only turns, and
short replies resolve against the live thread via the AI layer.
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

import config  # noqa: F401
from core.dialogue_continuity import DialogueContinuityEngine

# ── Assistant turns and history persistence ─────────────────────────────────


def test_assistant_turn_is_recorded_without_user_turn():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_assistant_turn("Still here, Boss. What are we tackling next?")
    hist = dc.recent_history()
    assert hist == [("jarvis", "Still here, Boss. What are we tackling next?")]


def test_history_persists_across_restart(tmp_path):
    path = str(tmp_path / "continuity.json")
    dc = DialogueContinuityEngine(persistence_path=path)
    dc.record_turn("user", "what do you think")
    dc.record_turn("jarvis", "I think max effort suits you.")
    reloaded = DialogueContinuityEngine(persistence_path=path)
    hist = reloaded.recent_history()
    assert ("user", "what do you think") in hist
    assert ("jarvis", "I think max effort suits you.") in hist


def test_recorded_proactive_question_blocks_companion_chat():
    """A pending awaiting_input must stop the buddy from firing another
    check-in on top of the open question."""
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.set_awaiting_input("Everything running smoothly?")
    # The companion gate checks awaiting_input/active_proposal/recency.
    assert dc.awaiting_input is not None
    dc.clear_awaiting_input()
    assert dc.awaiting_input is None


def test_recent_handled_turn_suppresses_companion_chat():
    from modules.proactive_intelligence import ProactiveScheduler

    sched = ProactiveScheduler.__new__(ProactiveScheduler)
    sched._attention = MagicMock()
    sched._attention.get_state.return_value = "working"
    sched._can_fire = lambda key: True
    fired = []
    sched._fire = lambda *a, **k: fired.append(a)
    sched._compose_chat_line = lambda snap: "Still here, Boss. What are we tackling next?"

    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_turn("user", "hello")  # recent turn -> conversation is live
    with patch("modules.proactive_intelligence.continuity_engine", dc, create=True):
        import sys

        fake_mod = MagicMock()
        fake_mod.continuity_engine = dc
        with patch.dict(sys.modules, {"core.dialogue_continuity": fake_mod}):
            sched._maybe_companion_chat(MagicMock())
    assert fired == [], "companion chat must not fire into a live conversation"


# ── jarvis-side wiring ───────────────────────────────────────────────────────


class _FakeEngine:
    def __init__(self, engine):
        self._engine = engine

    def __getattr__(self, name):
        return getattr(self._engine, name)


def _make_engine():
    import jarvis

    engine = jarvis.JarvisEngine.__new__(jarvis.JarvisEngine)
    engine.memory = MagicMock()
    for attr in (
        "_pending_task_delete",
        "_pending_automation",
        "_last_action_context",
        "_vision_agent",
        "_friday_agent",
    ):
        try:
            getattr(engine, attr)
        except AttributeError:
            setattr(engine, attr, None)
    return engine


def test_build_ai_context_includes_assistant_only_tail():
    import jarvis

    engine = _make_engine()
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_assistant_turn("Still here, Boss. What are we tackling next?")
    fake = MagicMock()
    fake.continuity_engine = dc
    import sys

    with (
        patch.dict(sys.modules, {"core.dialogue_continuity": fake}),
        patch("jarvis.persistent_memory") as pm,
        patch("jarvis.TaskReminder") as tr,
    ):
        pm.get_memory_summary.return_value = ""
        tr.get_pending_tasks.return_value = []
        from core.dialogue_state import dialogue_state

        with patch("core.dialogue_state.dialogue_state", MagicMock(history=[])):
            ctx = engine._build_ai_context()
    assert ctx.get("assistant_only") == ["Still here, Boss. What are we tackling next?"]


def test_contextual_reply_answers_you_against_proactive_line():
    import jarvis

    engine = _make_engine()
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_assistant_turn("Still here, Boss. What are we tackling next?")
    fake = MagicMock()
    fake.continuity_engine = dc

    spoken = []
    obs = {"chat": []}

    def fake_chat(cmd, ctx=None):
        obs["chat"].append((cmd, ctx))
        # The context must carry the assistant line for "you" to resolve.
        return "Me, Boss — you asked what's next, and I'm ready when you are."

    import sys

    with (
        patch.dict(sys.modules, {"core.dialogue_continuity": fake}),
        patch.object(jarvis, "jarvis_say", lambda t, *a, **k: spoken.append(t)),
        patch.object(jarvis.ChatManager, "generate_ai_response", staticmethod(fake_chat)),
    ):
        handled = engine._handle_contextual_reply("you", "you")

    assert handled is True
    assert obs["chat"], "the AI layer must answer with history"
    ctx = obs["chat"][0][1]
    assert any("Still here, Boss" in line for line in (ctx.get("assistant_only") or []))
    assert any("ready" in s.lower() or "me" in s.lower() for s in spoken)


def test_contextual_reply_skips_generic_reset():
    import jarvis

    engine = _make_engine()
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_assistant_turn("What are we tackling next?")
    fake = MagicMock()
    fake.continuity_engine = dc

    spoken = []
    import sys

    with (
        patch.dict(sys.modules, {"core.dialogue_continuity": fake}),
        patch.object(jarvis, "jarvis_say", lambda t, *a, **k: spoken.append(t)),
        patch.object(
            jarvis.ChatManager,
            "generate_ai_response",
            staticmethod(
                lambda cmd, ctx=None: "I'm here and ready to help. What can I assist you with today?"
            ),
        ),
    ):
        handled = engine._handle_contextual_reply("you", "you")

    assert handled is False, "a generic reset must not replace the pipeline"
    assert spoken == []


def test_contextual_reply_ignores_real_commands():
    import jarvis

    engine = _make_engine()
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_assistant_turn("What are we tackling next?")
    fake = MagicMock()
    fake.continuity_engine = dc
    import sys

    with (
        patch.dict(sys.modules, {"core.dialogue_continuity": fake}),
        patch.object(jarvis, "jarvis_say"),
        patch.object(jarvis.ChatManager, "generate_ai_response") as chat,
    ):
        handled = engine._handle_contextual_reply("open chrome", "open chrome")
    assert handled is False
    chat.assert_not_called()


def test_contextual_reply_declines_when_history_empty():
    import jarvis

    engine = _make_engine()
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    fake = MagicMock()
    fake.continuity_engine = dc
    import sys

    with (
        patch.dict(sys.modules, {"core.dialogue_continuity": fake}),
        patch.object(jarvis.ChatManager, "generate_ai_response") as chat,
    ):
        handled = engine._handle_contextual_reply("why", "why")
    assert handled is False
    chat.assert_not_called()


# ── "fix yourself" runs real diagnostics ─────────────────────────────────────


def test_fix_yourself_runs_real_diagnostics_and_reports():
    import jarvis

    engine = _make_engine()
    spoken = []
    healthy = {
        "safe_mode": False,
        "running": True,
        "services": {"speech": {"status": "healthy", "consecutive_failures": 0, "error_log": []}},
        "resources": {"cpu": 12, "ram": 40, "safe": True, "degraded": False},
    }
    with (
        patch.object(jarvis, "jarvis_say", lambda t, *a, **k: spoken.append(t)),
        patch("core.self_healing.get_status", return_value=healthy),
    ):
        handled = engine._handle_fix_yourself("fix yourself")
    assert handled is True
    assert any("diagnostic" in s.lower() for s in spoken)
    assert any("clean" in s.lower() for s in spoken)


def test_fix_yourself_reports_real_problems():
    import jarvis

    engine = _make_engine()
    spoken = []
    sick = {
        "safe_mode": False,
        "running": True,
        "services": {
            "speech": {"status": "degraded", "consecutive_failures": 3, "error_log": ["TTS timeout"]}
        },
        "resources": {"cpu": 12, "ram": 40, "safe": True, "degraded": False},
    }
    with (
        patch.object(jarvis, "jarvis_say", lambda t, *a, **k: spoken.append(t)),
        patch("core.self_healing.get_status", return_value=sick),
    ):
        handled = engine._handle_fix_yourself("fix yourself")
    assert handled is True
    joined = " ".join(spoken).lower()
    assert "speech" in joined and "degraded" in joined
    # Must not claim a fix happened.
    assert "fixed" not in joined.replace("i've", "")


def test_fix_yourself_ignores_unrelated_commands():
    import jarvis

    engine = _make_engine()
    assert engine._handle_fix_yourself("open chrome") is False
    assert engine._handle_fix_yourself("fix the file") is False
