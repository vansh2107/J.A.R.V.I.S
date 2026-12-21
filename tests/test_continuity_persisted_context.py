"""Regression tests for Part A: persisted conversational continuity."""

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


def test_build_ai_context_recovers_persisted_comparison_after_restart(tmp_path):
    """Test A: even when in-memory dialogue_state is empty (restart), the
    comparison turn persisted in continuity_engine is sent to the LLM."""
    state_file = str(tmp_path / "continuity.json")
    dc = DialogueContinuityEngine(persistence_path=state_file)
    dc.record_turn("user", "What is the difference between Claude Max Effort and Ultracode?")
    dc.record_turn(
        "jarvis",
        "## Bottom Line\n- **Claude Max Effort** spends more compute.\n- **UltraCode** focuses on code.",
    )

    reloaded = DialogueContinuityEngine(persistence_path=state_file)
    empty_dialogue_state = DialogueStateManager()

    eng = _make_engine()
    with (
        patch("core.dialogue_continuity.continuity_engine", reloaded),
        patch("core.dialogue_state.dialogue_state", empty_dialogue_state),
        patch("modules.persistent_memory.get_memory_summary", return_value=""),
        patch("awareness.reminders.TaskReminder.get_pending_tasks", return_value=[]),
    ):
        ctx = eng._build_ai_context()

    assert len(ctx["history"]) == 1
    assert "Claude Max Effort" in ctx["history"][0]["user"]
    assert "UltraCode" in ctx["history"][0]["jarvis"]


def test_outgoing_llm_payload_contains_prior_comparison():
    """Verify ChatManager sends Test A's prior user/assistant turns to the provider."""
    from interfaces.chat_manager import ChatManager

    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_turn("user", "What is the difference between Claude Max Effort and Ultracode?")
    dc.record_turn(
        "jarvis",
        "Claude Max Effort is a high-compute reasoning mode; UltraCode is a code-focused model.",
    )
    empty_dialogue_state = DialogueStateManager()
    eng = _make_engine()

    captured = {}

    def fake_completion(messages, **_kwargs):
        captured["messages"] = messages
        return {"choices": [{"message": {"content": "I would choose UltraCode for pure coding."}}]}

    with (
        patch("core.dialogue_continuity.continuity_engine", dc),
        patch("core.dialogue_state.dialogue_state", empty_dialogue_state),
        patch("modules.persistent_memory.get_memory_summary", return_value=""),
        patch("awareness.reminders.TaskReminder.get_pending_tasks", return_value=[]),
        patch("core.ai_providers.chat_completion", side_effect=fake_completion),
        patch("trust.rate_limiter.get_rate_limiter", return_value=None),
    ):
        ctx = eng._build_ai_context()
        reply = ChatManager.generate_ai_response("Which one would you choose?", ctx)

    assert "UltraCode" in reply
    msgs = captured["messages"]
    assert msgs[0]["role"] == "system"
    assert msgs[1]["role"] == "user" and "Claude Max Effort" in msgs[1]["content"]
    assert msgs[2]["role"] == "assistant" and "UltraCode" in msgs[2]["content"]
    assert msgs[3] == {"role": "user", "content": "Which one would you choose?"}


def test_proactive_assistant_only_turn_is_preserved_in_context():
    """Test E: proactive assistant-only turns survive alongside paired turns."""
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_assistant_turn("Still here, Boss. What are we tackling next?")
    empty_dialogue_state = DialogueStateManager()
    eng = _make_engine()

    with (
        patch("core.dialogue_continuity.continuity_engine", dc),
        patch("core.dialogue_state.dialogue_state", empty_dialogue_state),
        patch("modules.persistent_memory.get_memory_summary", return_value=""),
        patch("awareness.reminders.TaskReminder.get_pending_tasks", return_value=[]),
    ):
        ctx = eng._build_ai_context()

    assert ctx["assistant_only"] == ["Still here, Boss. What are we tackling next?"]
