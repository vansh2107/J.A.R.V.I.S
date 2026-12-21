"""Tests for the canonical confirmation-phrase vocabulary and its wiring.

Every JARVIS confirmation channel (action-context, dialogue continuity,
WhatsApp, automation, task deletion) must agree on what counts as "yes" /
"no" / "send", including punctuation and spacing variants. These tests lock in
the shared normalizer and prove each channel recognises the same phrases.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from utilities.confirm_phrases import is_affirmative, is_negative, is_send, normalize

# ── Normalizer ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Yes.", "yes"),
        ("YES!", "yes"),
        ("  yeah  ", "yeah"),
        ("Yes, please", "yes please"),
        ("Send it!", "send it"),
        ("yes ,  send", "yes send"),
        ("Do it.", "do it"),
        ("", ""),
        ("Nope.", "nope"),
    ],
)
def test_normalize(raw, expected):
    assert normalize(raw) == expected


# ── Affirmative / negative / send classification ──────────────────────────────

AFFIRM = [
    "yes",
    "Yes.",
    "YES!",
    "yeah",
    "yep",
    "yup",
    "yea",
    "sure",
    "ok",
    "okay",
    "alright",
    "all right",
    "do it",
    "Do it.",
    "send it",
    "Send it!",
    "go ahead",
    "proceed",
    "definitely",
    "absolutely",
    "for sure",
    "yes please",
    "yes, please",
    "ok do it",
    "run it",
    "execute",
    "of course",
    "why not",
    "go for it",
    "sounds good",
    "confirm",
]

NEGATE = [
    "no",
    "No.",
    "nope",
    "nah",
    "cancel",
    "Cancel!",
    "skip it",
    "forget it",
    "never mind",
    "nevermind",
    "dont",
    "don't",
    "abort",
    "discard",
    "negative",
    "leave it",
    "no thanks",
]

SEND = ["send it", "send reply", "Send it!", "yes send", "send now", "send this", "go ahead and send"]


@pytest.mark.parametrize("p", AFFIRM)
def test_affirmative_recognised(p):
    assert is_affirmative(p)


@pytest.mark.parametrize("p", NEGATE)
def test_negative_recognised(p):
    assert is_negative(p)


@pytest.mark.parametrize("p", SEND)
def test_send_recognised(p):
    assert is_send(p)


def test_yes_is_not_negative_and_vice_versa():
    assert not is_affirmative("no")
    assert not is_negative("yes")


def test_freeform_commands_are_not_confirmations():
    # A real command must not be mistaken for a confirmation.
    assert not is_affirmative("open chrome")
    assert not is_negative("play music")
    assert not is_affirmative("what time is it")


# ── Channel wiring: every channel agrees ──────────────────────────────────────


def test_reference_resolver_confirms_affirmatives_when_pending():
    from modules.action_context import ActionType, PendingAction, ReferenceResolver, SessionContext

    pending = PendingAction(type=ActionType.WHATSAPP_REPLY, target="Alice", payload={})
    ctx = SessionContext()
    for p in AFFIRM:
        cat, _ = ReferenceResolver.classify(p, pending, ctx)
        assert cat == "confirm", f"resolver missed affirmative {p!r}"


def test_reference_resolver_cancels_negatives_when_pending():
    from modules.action_context import ActionType, PendingAction, ReferenceResolver, SessionContext

    pending = PendingAction(type=ActionType.WHATSAPP_REPLY, target="Alice", payload={})
    ctx = SessionContext()
    for p in NEGATE:
        cat, _ = ReferenceResolver.classify(p, pending, ctx)
        assert cat == "cancel", f"resolver missed negative {p!r}"


def test_dialogue_continuity_reads_affirmatives_and_negatives():
    from core.dialogue_continuity import DialogueContinuityEngine

    dc = DialogueContinuityEngine()
    for p in AFFIRM:
        cls, _ = dc.interpret_reply(p)
        assert cls == "yes", f"continuity missed affirmative {p!r}"
    for p in NEGATE:
        cls, _ = dc.interpret_reply(p)
        assert cls == "no", f"continuity missed negative {p!r}"


def test_whatsapp_consumes_send_and_cancel_variants():
    # NOTE: handle_confirmation does `import jarvis` on the success paths to
    # speak feedback. Importing jarvis pulls the heavy GUI/pyautogui/cv2 stack,
    # which is unavailable in the test environment, so stub the jarvis module
    # with a no-op jarvis_say before exercising the channel.
    import sys
    import time
    import types

    from awareness.whatsapp_intelligence import WhatsAppIntelligence

    fake_jarvis = types.ModuleType("jarvis")
    fake_jarvis.jarvis_say = lambda *a, **k: None
    prev = sys.modules.get("jarvis")
    sys.modules["jarvis"] = fake_jarvis
    orig_reply, orig_ts = WhatsAppIntelligence._pending_reply, WhatsAppIntelligence._pending_timestamp
    try:
        with patch("awareness.whatsapp_intelligence.WhatsAppMessenger.send", return_value=(True, "ok")):
            for p in SEND:
                WhatsAppIntelligence._pending_reply = {"name": "Alice", "message": "hi"}
                WhatsAppIntelligence._pending_timestamp = time.time()
                assert WhatsAppIntelligence.handle_confirmation(p) is True, f"whatsapp missed send {p!r}"
            for p in NEGATE:
                WhatsAppIntelligence._pending_reply = {"name": "Alice", "message": "hi"}
                WhatsAppIntelligence._pending_timestamp = time.time()
                assert WhatsAppIntelligence.handle_confirmation(p) is True, f"whatsapp missed cancel {p!r}"
    finally:
        WhatsAppIntelligence._pending_reply = orig_reply
        WhatsAppIntelligence._pending_timestamp = orig_ts
        if prev is not None:
            sys.modules["jarvis"] = prev
        else:
            sys.modules.pop("jarvis", None)
