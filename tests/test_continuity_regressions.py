"""Regression tests for the continuity and routing failures:

1. "how's the research going" was sent to live web search because the
   keyword "search" matched inside "research".
2. A missing live-data result ended the turn with "I couldn't find verified
   live data" even for questions that are not live-data queries at all
   ("which model should I use").
3. "good" / "nothing" after a check-in reset the conversation to a generic
   greeting instead of continuing the thread.
4. A question from a previous session survived a restart and could claim a
   later short reply, because its ttl was never persisted.
5. "close tab" / "close the tab in brave" were treated as app closes.
6. get_fast_response claimed any short sentence starting with a greeting.
"""

from __future__ import annotations

import time

import pytest

import config  # noqa: F401  (pins sys.modules['config'] before cv2 imports)

# ── 1. keyword matching is whole-word ─────────────────────────────────────────


def test_research_is_not_a_search_query():
    from integrations.search_api import SearchManager

    assert not SearchManager.is_search_query("how's the research going")
    # ...but the real keyword still matches.
    assert SearchManager.is_search_query("search for lofi beats")


# ── 2. no live data is a silent miss, not a spoken dead end ───────────────────


def test_answer_with_realtime_returns_empty_when_no_data(monkeypatch):
    from integrations.search_api import SearchManager

    monkeypatch.setattr(SearchManager, "search_google", staticmethod(lambda q, num_results=5: {}))
    monkeypatch.setattr(SearchManager, "fetch_news", staticmethod(lambda q, max_articles=5: None))
    assert SearchManager.answer_with_realtime("which model should I use") == ""


# ── 3. soft acknowledgements continue the thread ─────────────────────────────


@pytest.mark.parametrize("reply", ["good", "fine", "great", "nothing", "nothing much"])
def test_soft_ack_answers_pending_question(reply):
    from core.dialogue_continuity import DialogueContinuityEngine

    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.set_awaiting_input("How's the research going?")
    out = dc.take_awaiting_reply(reply)
    assert out is not None
    assert "assist you today" not in out.lower()
    # Consumed: the next bare reply has nothing pending.
    assert dc.take_awaiting_reply(reply) is None


def test_soft_ack_is_not_a_confirmation():
    from utilities.confirm_phrases import is_affirmative, is_soft_ack

    # "good" answers a question but must never execute a pending action.
    assert is_soft_ack("good")
    assert not is_affirmative("good")


# ── 4. stale persisted question is dropped on load ───────────────────────────


def test_persisted_question_expires_after_restart(tmp_path):
    from core.dialogue_continuity import DialogueContinuityEngine

    path = str(tmp_path / "continuity.json")
    dc = DialogueContinuityEngine(persistence_path=path)
    dc.set_awaiting_input("Everything running smoothly?", ttl=300.0)
    # Simulate a long-past session: age the question beyond its ttl.
    dc._awaiting_since -= 301.0
    dc._save_state()
    reloaded = DialogueContinuityEngine(persistence_path=path)
    assert reloaded.awaiting_input is None
    assert reloaded.take_awaiting_reply("yes") is None


def test_persisted_question_survives_within_ttl(tmp_path):
    from core.dialogue_continuity import DialogueContinuityEngine

    path = str(tmp_path / "continuity.json")
    dc = DialogueContinuityEngine(persistence_path=path)
    dc.set_awaiting_input("Everything running smoothly?", ttl=300.0)
    reloaded = DialogueContinuityEngine(persistence_path=path)
    assert reloaded.awaiting_input == "Everything running smoothly?"


# ── 5. tab commands are tab-level whatever browser is named ──────────────────


@pytest.mark.parametrize(
    "cmd,action",
    [
        ("close tab", "close"),
        ("close this tab", "close"),
        ("close the tab in brave", "close"),
        ("open new tab", "new"),
        ("next tab", "next"),
    ],
)
def test_tab_commands_never_become_app_closes(cmd, action):
    from cognition.command_intent import classify_command

    out = classify_command(cmd)
    assert out is not None
    assert out["intent"] == "browser_tab", (cmd, out)
    assert out["entities"]["action"] == action


def test_browser_app_close_still_works():
    from cognition.command_intent import classify_command

    out = classify_command("close brave browser")
    assert out and out["intent"] == "close_app"


# ── 6. fast response only for whole-utterance greetings ──────────────────────


def test_fast_response_rejects_greeting_prefixed_question():
    from interfaces.chat_manager import ChatManager

    assert ChatManager.get_fast_response("hey jarvis which model should i use") is None
    assert ChatManager.get_fast_response("hello there, what's the plan") is None


def test_fast_response_accepts_bare_greeting():
    from interfaces.chat_manager import ChatManager

    assert ChatManager.get_fast_response("hello") is not None
    assert ChatManager.get_fast_response("hey jarvis") is not None


# ── 7. "which model should I use" is answered, not searched ─────────────────


def test_model_question_answered_locally():
    from unittest.mock import patch

    import jarvis

    eng = jarvis.JarvisEngine.__new__(jarvis.JarvisEngine)
    eng._record_turn = lambda *a, **k: None
    said = []
    with patch.object(jarvis, "jarvis_say", lambda t, c="", **k: said.append(t)):
        assert eng._handle_model_question("which model should i use")
    assert said and "model" in said[0].lower() or "running on" in said[0].lower()


def test_general_model_question_is_left_to_the_ai():
    import jarvis

    eng = jarvis.JarvisEngine.__new__(jarvis.JarvisEngine)
    # A general recommendation question is not about this setup.
    assert not eng._handle_model_question("which model is best for coding")
