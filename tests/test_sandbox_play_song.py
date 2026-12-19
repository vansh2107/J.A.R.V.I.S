"""Tests for the sandbox ``play_song`` action's platform handling.

The ``play_song`` handler used to ignore its ``platform`` parameter and resolve
every request against YouTube. These tests lock in the fix: the platform (and
song / browser) must survive ``compile_intent`` sanitisation and reach the
media layer unchanged, for both Spotify and YouTube, and an empty song must be
refused rather than played.

The media layer (``MediaSearcher.play_song``) is mocked so no real browser or
audio is touched — we are testing the sandbox's routing decision, not playback.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from core.sandbox import SecureExecutionSandbox


def _compile(entities: dict):
    """Compile a play_song intent and return (action_name, params)."""
    return SecureExecutionSandbox.compile_intent(
        {"intent": "play_song", "entities": entities}
    )


def test_compile_intent_keeps_spotify_platform() -> None:
    """A Spotify request must carry platform=spotify through compilation."""
    name, params = _compile(
        {"song": "lofi beats", "platform": "spotify", "browser": "brave"}
    )
    assert name == "play_song"
    assert params.get("platform") == "spotify"
    assert params.get("song") == "lofi beats"
    assert params.get("browser") == "brave"


def test_compile_intent_defaults_platform_to_empty() -> None:
    """With no platform given, compilation leaves it empty (handler defaults)."""
    name, params = _compile({"song": "faded"})
    assert name == "play_song"
    assert params.get("platform", "") == ""


def test_execute_action_delegates_spotify_with_platform() -> None:
    """execute_action must forward platform=spotify to the media layer."""
    captured: dict = {}

    def fake_play(song, platform="youtube", browser_exec=None):
        captured.update(song=song, platform=platform, browser=browser_exec)

    name, params = _compile(
        {"song": "lofi beats", "platform": "spotify", "browser": "brave"}
    )
    with patch(
        "execution.media_search.MediaSearcher.play_song", side_effect=fake_play
    ):
        ok = SecureExecutionSandbox.execute_action(name, params)

    assert ok is True
    assert captured["platform"] == "spotify"
    assert captured["song"] == "lofi beats"
    assert captured["browser"] == "brave"


def test_execute_action_delegates_youtube_by_default() -> None:
    """A YouTube (or unspecified) request resolves against YouTube."""
    captured: dict = {}

    def fake_play(song, platform="youtube", browser_exec=None):
        captured.update(song=song, platform=platform, browser=browser_exec)

    name, params = _compile({"song": "faded", "platform": "youtube"})
    with patch(
        "execution.media_search.MediaSearcher.play_song", side_effect=fake_play
    ):
        ok = SecureExecutionSandbox.execute_action(name, params)

    assert ok is True
    assert captured["platform"] == "youtube"


def test_execute_action_refuses_empty_song() -> None:
    """An empty song query must be refused, never played."""
    called = {"n": 0}

    def fake_play(song, platform="youtube", browser_exec=None):
        called["n"] += 1

    name, params = _compile({"song": "", "platform": "spotify"})
    with patch(
        "execution.media_search.MediaSearcher.play_song", side_effect=fake_play
    ):
        ok = SecureExecutionSandbox.execute_action(name, params)

    assert ok is False
    assert called["n"] == 0


def test_execute_action_returns_false_when_media_layer_raises() -> None:
    """A failure in the media layer is reported, not swallowed as success."""
    def boom(song, platform="youtube", browser_exec=None):
        raise RuntimeError("no browser available")

    name, params = _compile({"song": "faded", "platform": "youtube"})
    with patch(
        "execution.media_search.MediaSearcher.play_song", side_effect=boom
    ):
        ok = SecureExecutionSandbox.execute_action(name, params)

    assert ok is False