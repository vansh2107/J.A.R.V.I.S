"""Tests for WhatsApp send/reply command routing.

Covers the fix for "send hi on whatsapp" / "reply vansh hi" being misrouted
to system_action (and rejected by the sandbox with a security warning). The
deterministic intercept in jarvis.py relies on CommandParser.parse_whatsapp;
these tests lock in the parser's accepted/rejected phrases and the targetless
recipient-resolution rule.
"""

from __future__ import annotations

import pytest

# Import our config module FIRST so sys.modules['config'] is locked to the
# repo's config.py before cognition.command_parser pulls in pyautogui →
# pyscreeze → cv2. In this environment cv2 is broken under numpy 2.x and, when
# imported in isolation, its directory can shadow the repo's config.py on
# sys.path — the same ordering jarvis.py relies on in production (it imports
# config early). Pre-importing here makes the test deterministic.
import config  # noqa: F401  (side effect: pins sys.modules['config'])
from cognition.command_parser import CommandParser

# ── Phrasings that MUST parse as WhatsApp sends ───────────────────────────────


@pytest.mark.parametrize(
    "cmd,target,message",
    [
        # User's exact failing phrasings:
        ("send hi on whatsapp", "", "hi"),
        ("reply vansh hi", "vansh", "hi"),
        # Targetless variants:
        ("send hello on whatsapp", "", "hello"),
        ("send good night on whatsapp", "", "good night"),
        # Named-contact variants (no "that"):
        ("whatsapp vansh hello there", "vansh", "hello there"),
        ("reply mom call me", "mom", "call me"),
        # Legacy "that" forms must keep working:
        ("reply to vansh on whatsapp that hi", "vansh", "hi"),
        ("send message to mom on whatsapp that reached home", "mom", "reached home"),
        ("whatsapp hdk that hello", "hdk", "hello"),
        ("reply to hdk on whatsapp that hi i am doing good", "hdk", "hi i am doing good"),
    ],
)
def test_parse_whatsapp_accepts(cmd, target, message):
    p = CommandParser.parse_whatsapp(cmd)
    assert p["valid"], f"{cmd!r} should parse as a WhatsApp send"
    assert p["target"] == target
    assert p["message"] == message


# ── Phrasings that must NOT be treated as WhatsApp sends ──────────────────────


@pytest.mark.parametrize(
    "cmd",
    [
        "open whatsapp",  # open command, not a send
        "open whatsapp on chrome",
        "launch whatsapp",
        "send email to boss",  # email, not whatsapp
        "send a file",
        "send money to john",
        "send notification",
        "send it",  # confirmation phrase, not a send
        "do it",
        "send hi",  # no whatsapp mention
        "message me later",
        "whatsapp",  # bare keyword
        "reply",  # bare keyword
        "reply all",
        "what time is it",
        "play lofi music",
    ],
)
def test_parse_whatsapp_rejects(cmd):
    p = CommandParser.parse_whatsapp(cmd)
    assert not p["valid"], f"{cmd!r} must NOT be treated as a WhatsApp send"


# ── Targetless recipient resolution rule (mirrors jarvis.py intercept) ────────


def test_targetless_send_resolves_last_sender():
    from modules.action_context import action_ctx

    action_ctx.update_ctx(last_sender="vansh", active_chat="vansh")
    try:
        p = CommandParser.parse_whatsapp("send hi on whatsapp")
        assert p["valid"] and p["target"] == "" and p["message"] == "hi"
        ctx = action_ctx.get_ctx()
        resolved = ctx.last_sender or ctx.active_chat
        assert resolved == "vansh"
    finally:
        action_ctx.update_ctx(last_sender="", active_chat="")


def test_targetless_send_without_history_asks_user():
    from modules.action_context import action_ctx

    action_ctx.update_ctx(last_sender="", active_chat="")
    p = CommandParser.parse_whatsapp("send hi on whatsapp")
    ctx = action_ctx.get_ctx()
    resolved = ctx.last_sender or ctx.active_chat
    # No recipient known -> the intercept asks the user instead of guessing.
    assert p["valid"] and not resolved


# ── App management vs messaging ──────────────────────────────────────────────
# "close whatsapp" / "open whatsapp" mention the app but are not sends; the
# messaging pattern used to claim them and the user was asked who to send to.


@pytest.mark.parametrize(
    "cmd,intent,app",
    [
        ("close whatsapp", "close_app", "whatsapp"),
        ("open whatsapp", "open_app", "whatsapp"),
        ("close whatsapp web", "close_app", "whatsapp web"),
    ],
)
def test_whatsapp_app_commands_are_not_sends(cmd, intent, app):
    from cognition.command_intent import classify_command

    out = classify_command(cmd)
    assert out is not None, f"{cmd!r} should classify as a command"
    assert out["intent"] == intent
    assert out["entities"].get("app") == app


def test_send_to_whatsapp_still_classifies_as_send():
    from cognition.command_intent import classify_command

    out = classify_command("send hi on whatsapp")
    assert out is not None and out["intent"] == "send_message"


# ── AI-router prompt must offer send_message, not force system_action ─────────


def test_intent_prompt_has_send_message_intent():
    import json
    from pathlib import Path

    prompts = json.loads(
        (Path(__file__).resolve().parent.parent / "config" / "prompts" / "prompts.json").read_text(
            encoding="utf-8"
        )
    )
    template = prompts["intent_router_prompt"]["user_template"]
    assert '"send_message"' in template
    assert "NEVER" in template and "system_action" in template
    assert "contact" in template and "message" in template
