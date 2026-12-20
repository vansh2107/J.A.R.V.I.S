"""Tests for the three fixes:

1. Companion check-in continuity: a proactive question registers an
   "awaiting input" state so a short "yes" is answered conversationally
   instead of producing "I'm not sure what to do right now".
2. Site-search navigation: "search youtube" opens YouTube instead of being
   routed to the live-data path that answers "Couldn't verify live data".
3. Dashboard speech default: browser TTS is opt-in (checked by default is the
   bug that produces two voices) — asserted on the static HTML source.
"""

from __future__ import annotations

import os

from core.dialogue_continuity import DialogueContinuityEngine


# ── 1. awaiting-input continuity ─────────────────────────────────────────────

def test_awaiting_input_answers_yes_conversationally():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.set_awaiting_input("You've been on claude for a bit — everything running smoothly?")
    reply = dc.take_awaiting_reply("yes")
    assert reply is not None
    assert "not sure what to do" not in reply.lower()
    # Consumed: a second bare yes has nothing pending again.
    assert dc.take_awaiting_reply("yes") is None


def test_awaiting_input_answers_no_conversationally():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.set_awaiting_input("Everything running smoothly?")
    reply = dc.take_awaiting_reply("no")
    assert reply is not None and "what would you like" in reply.lower()


def test_awaiting_input_ignores_new_commands():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.set_awaiting_input("Everything running smoothly?")
    assert dc.take_awaiting_reply("open brave") is None
    # The pending question survives an unrelated command.
    assert dc.awaiting_input is not None


def test_awaiting_input_expires():
    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.set_awaiting_input("Everything running smoothly?", ttl=0.0)
    assert dc.take_awaiting_reply("yes") is None


def test_awaiting_input_roundtrips_persistence(tmp_path):
    path = str(tmp_path / "continuity.json")
    dc = DialogueContinuityEngine(persistence_path=path)
    dc.set_awaiting_input("All good, Boss?")
    reloaded = DialogueContinuityEngine(persistence_path=path)
    assert reloaded.awaiting_input == "All good, Boss?"
    assert reloaded.take_awaiting_reply("yes") is not None


# ── 2. site search navigates instead of asking for live data ─────────────────

def test_search_youtube_navigates():
    from cognition.command_intent import classify_command
    out = classify_command("search youtube")
    assert out is not None
    assert out["intent"] == "open_url"
    assert out["entities"]["url"] == "https://www.youtube.com"


def test_search_youtube_for_query_builds_search_url():
    from cognition.command_intent import classify_command
    out = classify_command("search youtube for lofi beats")
    assert out is not None and out["intent"] == "open_url"
    assert out["entities"]["url"].startswith("https://www.youtube.com/results?search_query=")
    assert "lofi+beats" in out["entities"]["url"]


def test_search_spotify_for_query():
    from cognition.command_intent import classify_command
    out = classify_command("search spotify for daft punk")
    assert out and out["intent"] == "open_url"
    assert "open.spotify.com" in out["entities"]["url"]


def test_search_youtube_url_is_sandbox_safe():
    """The generated URL must pass the same validator the sandbox applies."""
    from cognition.command_intent import classify_command
    from core.sandbox import BrowserLaunchValidator
    for text in ("search youtube", "search youtube for pdf & docs",
                 "search google for weather tomorrow"):
        url = classify_command(text)["entities"]["url"]
        ok, reason = BrowserLaunchValidator.validate_url(url)
        assert ok, (text, url, reason)


# ── 3. dashboard browser speech is opt-in ────────────────────────────────────

def test_dashboard_browser_speech_unchecked_by_default():
    path = os.path.join(os.path.dirname(__file__), "..", "dashboard", "static", "chat.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    # The checkbox must not be pre-checked (that is the duplicate-voice bug).
    assert 'id="speakJarvis" checked' not in html
    assert 'id="speakJarvis"' in html
