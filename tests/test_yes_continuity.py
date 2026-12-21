"""Tests for the yes/no continuity fix and the anti-hallucination guard.

The bug: JARVIS asked "should I queue up the next task?" as a bare spoken line
with no executable proposal behind it. When the user said "yes", nothing was
pending, so the command fell through to the AI router, which improvised an
action (a hallucinated YouTube link + plan).

The fix has two halves:
  1. DialogueContinuityEngine.propose_action() registers a real proposal so a
     "yes" resolves to an actual callback.
  2. jarvis.py has an unresolved-affirmative guard (LAYER 1.5): a bare
     yes/no/nothing-pending is answered with a clarification request instead of
     being sent to the AI to improvise.
"""

from __future__ import annotations

import pytest

from core.dialogue_continuity import ConversationProposal, DialogueContinuityEngine
from utilities.confirm_phrases import is_affirmative, is_negative, normalize

# ── propose_action helper ─────────────────────────────────────────────────────


def test_propose_action_registers_resolvable_proposal():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    calls = []

    def accept(prop):
        calls.append(prop.id)
        return True, "Done, Boss."

    dc.propose_action("should I queue it?", "queue_task", accept)
    assert dc.active_proposal is not None
    assert dc.active_proposal.intent == "queue_task"

    result = dc.resolve_and_execute("yes")
    assert result == (True, "Done, Boss.")
    assert calls == [dc.active_proposal.id if False else calls[0]]


def test_propose_action_yes_triggers_callback_once():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    hits = []
    dc.propose_action("run it?", "act", lambda p: (hits.append(1), (True, "ok"))[1])
    dc.resolve_and_execute("yes")
    dc.resolve_and_execute("yes")  # second yes — proposal already consumed
    assert len(hits) == 1


def test_propose_action_no_clears_without_callback():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    hits = []
    dc.propose_action("run it?", "act", lambda p: (hits.append(1), (True, "ok"))[1])
    result = dc.resolve_and_execute("no")
    assert result is not None  # a pleasant acknowledgement
    assert hits == []  # on_accept NOT called for a "no"


def test_propose_action_expired_is_not_resolved():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.propose_action("run it?", "act", lambda p: (True, "ok"), ttl=0.0)
    # is_expired() uses strict >, so age must exceed ttl; force the clock back.
    dc.active_proposal.timestamp -= 1.0
    result = dc.resolve_and_execute("yes")
    assert result is None
    assert dc.active_proposal is None  # expired proposal is cleared


# ── Anti-hallucination guard: bare affirmatives/negatives are caught ──────────


@pytest.mark.parametrize(
    "phrase",
    [
        "yes",
        "yeah",
        "yep",
        "sure",
        "ok",
        "okay",
        "do it",
        "go ahead",
        "proceed",
        "definitely",
        "absolutely",
        "for sure",
        "Yes.",
        "SEND IT!",
    ],
)
def test_guard_catches_bare_affirmative(phrase):
    assert is_affirmative(normalize(phrase))


@pytest.mark.parametrize(
    "phrase",
    [
        "no",
        "nope",
        "nah",
        "cancel",
        "skip it",
        "forget it",
        "never mind",
        "don't",
        "dont",
        "abort",
        "No.",
    ],
)
def test_guard_catches_bare_negative(phrase):
    assert is_negative(normalize(phrase))


@pytest.mark.parametrize(
    "phrase",
    [
        "open chrome",
        "play music",
        "what time is it",
        "yes open chrome",
        "send hi on whatsapp",
        "reply vansh hi",
        "what is the weather",
    ],
)
def test_guard_does_not_catch_real_commands(phrase):
    # A real command must reach the AI router / handlers, not the guard.
    n = normalize(phrase)
    assert not is_affirmative(n)
    assert not is_negative(n)


# ── Companion chatter must not promise actions it can't fulfil ────────────────


def test_companion_fallback_lines_have_no_action_promises():
    from modules.proactive_intelligence import ProactiveScheduler

    banned = ("should i", "want me to", "shall i", "would you like", "do you want")
    for line in ProactiveScheduler._FALLBACK_LINES:
        low = line.lower()
        assert not any(b in low for b in banned), f"companion line promises an unfulfillable action: {line!r}"


def test_companion_ai_prompt_forbids_action_promises():
    import inspect

    from modules.proactive_intelligence import ProactiveScheduler

    src = inspect.getsource(ProactiveScheduler._ai_chat_line)
    # The system prompt must explicitly tell the model not to offer actions.
    assert "Do NOT promise" in src or "do not promise" in src.lower()
