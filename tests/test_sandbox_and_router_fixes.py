"""Tests for the sandbox-refusal, AI-400-degraded, play-intercept and
terminal/dashboard split fixes.

Motivated by a live log where "play peaceful songs" failed:
  - NVIDIA returned 400 "DEGRADED function cannot be invoked", which was
    treated as a config error (no cooldown → retried every command).
  - The AI guessed system_action and the sandbox still executed it with
    action='none' after rejecting the verb.
  - "play X" had no deterministic path, so it depended on the (degraded) AI.
  - The terminal showed conversation the user wanted on the dashboard.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

# Pin our config before importing anything that pulls pyautogui → pyscreeze →
# cv2: in this environment cv2 is broken under numpy 2.x and can shadow the
# repo's config.py on sys.path (same workaround as test_whatsapp_routing.py).
import config  # noqa: F401

from core.sandbox import SecureExecutionSandbox as Sandbox


# ── Sandbox: a rejected verb never executes ──────────────────────────────────

@pytest.mark.parametrize("verb", ["none", "", "format_disk", "rm -rf", "powershell"])
def test_compile_intent_refuses_invalid_system_verb(verb):
    intent, params = Sandbox.compile_intent(
        {"intent": "system_action", "entities": {"action": verb}}
    )
    assert intent == "none"
    assert params == {}


@pytest.mark.parametrize("verb", ["mute", "unmute", "volume_up", "volume_down", "lock", "shutdown", "sleep"])
def test_compile_intent_keeps_valid_system_verb(verb):
    intent, params = Sandbox.compile_intent(
        {"intent": "system_action", "entities": {"action": verb}}
    )
    assert intent == "system_action"
    assert params == {"action": verb}


def test_validate_action_rejects_none_verb():
    # Defense in depth: even a hand-crafted poisoned payload is refused.
    assert Sandbox.validate_action("system_action", {"action": "none"}) is False
    assert Sandbox.validate_action("system_action", {"action": "mute"}) is True


# ── AI router: 400 DEGRADED is treated as an outage, not a config error ──────

def test_400_degraded_marks_cooldown_and_fails_over():
    from core import ai_providers
    from core import http_service

    bad = MagicMock(status_code=400,
                    text='{"detail":"Function id \'x\': DEGRADED function cannot be invoked"}')
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}

    providers = [("nvidia", "key-n", "http://n", "m"), ("groq", "key-g", "http://g", "m")]
    with patch.object(ai_providers, "available_providers", return_value=providers), \
         patch.object(http_service, "CentralHTTPService") as http, \
         patch.object(ai_providers, "_mark_cooldown") as cooldown:
        http.post.side_effect = [bad, good]
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])

    assert result == {"choices": [{"message": {"content": "ok"}}]}
    cooldown.assert_called_once_with("nvidia")


def test_plain_400_does_not_mark_cooldown():
    from core import ai_providers
    from core import http_service

    bad = MagicMock(status_code=400, text='{"error":"invalid api key"}')
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}

    providers = [("nvidia", "key-n", "http://n", "m"), ("groq", "key-g", "http://g", "m")]
    with patch.object(ai_providers, "available_providers", return_value=providers), \
         patch.object(http_service, "CentralHTTPService") as http, \
         patch.object(ai_providers, "_mark_cooldown") as cooldown:
        http.post.side_effect = [bad, good]
        ai_providers.chat_completion([{"role": "user", "content": "hi"}])

    cooldown.assert_not_called()


# ── Play intercept: "play X" resolves deterministically ─────────────────────

@pytest.mark.parametrize("cmd,expected", [
    ("play peaceful songs", "peaceful songs"),
    ("play music", "music"),
    ("play faded", "faded"),
    ("play lofi beats on spotify", "lofi beats"),
])
def test_parse_play_extracts_query(cmd, expected):
    from cognition.command_parser import CommandParser
    p = CommandParser.parse_play(cmd)
    assert p["query"] == expected


def test_parse_play_platform_and_browser():
    from cognition.command_parser import CommandParser
    p = CommandParser.parse_play("play lofi on spotify in brave")
    assert p["platform"] == "spotify"
    assert p["browser"] == "brave"


# ── Terminal / dashboard split ──────────────────────────────────────────────

def test_jarvis_say_suppresses_terminal_by_default(capsys):
    import jarvis
    with patch.object(jarvis, "speak", lambda *a, **k: None), \
         patch.object(jarvis, "_TERMINAL_ECHO", False):
        jarvis.jarvis_say("Hello Boss.")
    out = capsys.readouterr().out
    assert "Hello Boss." not in out  # conversation stays off the terminal


def test_jarvis_say_echoes_when_enabled(capsys):
    import jarvis
    with patch.object(jarvis, "speak", lambda *a, **k: None), \
         patch.object(jarvis, "_TERMINAL_ECHO", True):
        jarvis.jarvis_say("Hello Boss.")
    out = capsys.readouterr().out
    assert "Hello Boss." in out


def test_jarvis_say_always_reaches_conversation_bus():
    import jarvis
    from core.conversation_bus import ConversationBus
    seen = []
    bus = jarvis.__dict__  # not used; ensure import works
    from core import conversation_bus as cb
    with patch.object(cb, "conversation_bus", ConversationBus()) as fake_bus, \
         patch.object(jarvis, "speak", lambda *a, **k: None), \
         patch.object(jarvis, "_TERMINAL_ECHO", False):
        # jarvis._print_conversation imports the singleton at call time.
        jarvis.jarvis_say("Dashboard line.")
        turns = fake_bus.recent(0)
    assert any(t.get("text") == "Dashboard line." for t in turns)