"""Tests for the browser launch URL validator.

This validator is the last line of defence before a URL reaches a shell, so
it has to reject shell metacharacters, blocked protocols, and encoded
payloads — and it has to keep accepting the ordinary URLs the assistant is
meant to open. A validator that is too strict is a bug too, so both
directions are tested.
"""

from __future__ import annotations

import pytest

from core.sandbox import BrowserLaunchValidator

SAFE_URLS = [
    "https://example.com",
    "http://example.com",
    "https://example.com/path?query=1&other=2",
    "https://sub.domain.example.co.uk/a/b/c",
    "https://example.com:8443/secure",
    "mailto:someone@example.com",
    "https://example.com/path#fragment",
    # Ordinary real-world URLs with several query parameters. `&` is the
    # query separator, not a shell metacharacter, and blocking it made
    # every multi-parameter link unopenable.
    "https://www.google.com/search?q=python&num=10",
    "https://youtube.com/watch?v=abc&list=xyz",
    "https://news.ycombinator.com/item?id=1&p=2",
]

UNSAFE_URLS = [
    ("https://example.com; rm -rf /", "shell metacharacters"),
    ("https://example.com | more", "shell metacharacters"),
    ("https://example.com`whoami`", "shell metacharacters"),
    ("https://example.com$(id)", "shell metacharacters"),
    ("https://example.com\nrm -rf /", "hostname"),
    ("https://example.com & calc.exe", "hostname"),
    ("file:///etc/passwd", "blocked protocol"),
    ("javascript:alert(1)", "blocked protocol"),
    ("ftp://example.com/file", "blocked protocol"),
    ("data:text/html,<script>alert(1)</script>", "blocked protocol"),
]


@pytest.mark.parametrize("url", SAFE_URLS)
def test_ordinary_urls_are_accepted(url: str) -> None:
    """The URLs the assistant is meant to open must pass validation."""
    is_safe, reason = BrowserLaunchValidator.validate_url(url)
    assert is_safe is True
    assert reason is None


@pytest.mark.parametrize(("url", "expected_reason"), UNSAFE_URLS)
def test_unsafe_urls_are_rejected(url: str, expected_reason: str) -> None:
    """Dangerous URLs must be refused with a reason the caller can log."""
    is_safe, reason = BrowserLaunchValidator.validate_url(url)
    assert is_safe is False
    assert reason is not None
    assert expected_reason.lower() in reason.lower()


def test_missing_scheme_is_rejected() -> None:
    """A bare hostname is not a launchable URL."""
    is_safe, reason = BrowserLaunchValidator.validate_url("example.com")
    assert is_safe is False
    assert "scheme" in reason.lower()


def test_url_without_hostname_is_rejected() -> None:
    """An http URL with no host cannot be launched."""
    is_safe, reason = BrowserLaunchValidator.validate_url("http://")
    assert is_safe is False
    assert reason is not None


def test_encoded_shell_metacharacters_are_rejected() -> None:
    """Percent-encoded metacharacters must not slip past the first check."""
    is_safe, reason = BrowserLaunchValidator.validate_url("https://example.com/%60whoami%60")
    assert is_safe is False
    assert reason is not None


def test_invalid_hostname_characters_are_rejected() -> None:
    """A hostname with illegal characters must not be accepted."""
    is_safe, reason = BrowserLaunchValidator.validate_url("https://exa mple.com")
    assert is_safe is False
    assert "hostname" in reason.lower()


def test_validation_never_raises() -> None:
    """The validator must always return a verdict, never throw."""
    for candidate in ["", "://", "https://", "%%%", "http://[", "\x00"]:
        is_safe, reason = BrowserLaunchValidator.validate_url(candidate)
        assert isinstance(is_safe, bool)
        assert is_safe is False or reason is None
