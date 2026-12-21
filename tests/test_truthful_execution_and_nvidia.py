"""Regression tests for the execution-truthfulness and NVIDIA-400 fixes.

Issue 2 — JARVIS announced "Opening sources for you" while execute_automation
had silent no-op exits (empty query_text, empty platform list, unverified
browser launch) and open_url never reported failure. Now:
  - execute_automation returns {opened, failed, skipped_reason}
  - open_url returns True only when a launch was actually dispatched
  - jarvis.py announces sources only after a verified open

Issue 4 — NVIDIA gateway returns HTTP 400 "DEGRADED function cannot be
invoked" when a request lands on a degraded replica (transient, payload fine)
vs a genuine request/schema 400. Only the degraded variant may fail over; a
deterministic 400 must NOT fail over, retry, or cooldown — and 401/403 are
credential problems, distinct from 429/5xx load problems.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

import config  # noqa: F401  (pin before cv2/pyscreeze can shadow it)
from execution.query_automation import QueryAutomation

# ── execute_automation truthful results ──────────────────────────────────────


def _ai_data(
    intent_type="real_time", query_text="who won the ipl final", open_platforms=True, category="news"
):
    return {
        "type": "query",
        "intent": "information_query",
        "intent_type": intent_type,
        "open_platforms": open_platforms,
        "confidence": 95,
        "entities": {"query_text": query_text, "query_category": category},
    }


def test_execute_automation_reports_verified_opens():
    data = _ai_data()
    with (
        patch.object(
            QueryAutomation,
            "PLATFORMS",
            {
                "google_search_sports": "https://www.google.com/search?q={}&sports=1",
                "crex": "https://crex.live",
            },
        ),
        patch("execution.system_actions.SystemActions.open_url", return_value=True) as open_url,
        patch("jarvis.shared_hud", MagicMock()),
        patch("jarvis.resolve_browser", return_value="chrome"),
        patch("jarvis._encode_query", side_effect=lambda s: s),
        patch("jarvis.jarvis_say"),
        patch("execution.query_automation.JarvisLogger") as logger,
    ):
        result = QueryAutomation.execute_automation(data)
    assert result["opened"], "verified launches must be reported"
    assert result["failed"] == []
    assert result["skipped_reason"] is None
    assert open_url.call_count == len(result["opened"])
    logged = logger.log_action.call_args[0][0]
    assert logged["success"] is True
    assert logged["platforms_opened"] == result["opened"]


def test_execute_automation_reports_failed_launches():
    data = _ai_data()
    with (
        patch.object(QueryAutomation, "PLATFORMS", {"google_news": "https://news.google.com/search?q={}"}),
        patch("execution.system_actions.SystemActions.open_url", return_value=False),
        patch("jarvis.shared_hud", MagicMock()),
        patch("jarvis.resolve_browser", return_value="chrome"),
        patch("jarvis._encode_query", side_effect=lambda s: s),
        patch("execution.query_automation.JarvisLogger") as logger,
    ):
        result = QueryAutomation.execute_automation(data)
    assert result["opened"] == []
    assert result["failed"], "a failed launch must not be counted as opened"
    logged = logger.log_action.call_args[0][0]
    assert logged["success"] is False


def test_execute_automation_empty_query_text_is_not_silent():
    data = _ai_data()
    data["entities"]["query_text"] = ""
    with (
        patch("execution.system_actions.SystemActions.open_url") as open_url,
        patch("jarvis.shared_hud", MagicMock()),
    ):
        result = QueryAutomation.execute_automation(data)
    assert result == {"opened": [], "failed": [], "skipped_reason": "no query text"}
    open_url.assert_not_called()


def test_execute_automation_empty_platform_list_reports_skip():
    # factual/default maps to an empty platform list: the caller must learn
    # nothing was opened instead of the turn ending in silence.
    data = _ai_data(intent_type="factual", category="general", query_text="what is the capital of france")
    with (
        patch("execution.system_actions.SystemActions.open_url") as open_url,
        patch("jarvis.shared_hud", MagicMock()),
    ):
        result = QueryAutomation.execute_automation(data)
    assert result["opened"] == []
    assert result["skipped_reason"] is not None
    open_url.assert_not_called()


# ── open_url returns verified dispatch results ───────────────────────────────


def test_open_url_returns_false_when_browser_launch_fails():
    from execution.system_actions import SystemActions

    with (
        patch("execution.system_actions.SystemActions._find_local_path", return_value=None),
        patch("execution.system_actions.webbrowser.open", return_value=False),
    ):
        ok = SystemActions.open_url("https://example.com", browser_name="chrome")
    assert ok is False


def test_open_url_returns_true_on_successful_launch():
    import subprocess

    from execution.system_actions import SystemActions

    proc = MagicMock()
    proc.wait.return_value = None  # TimeoutExpired-free path: still running
    proc.wait.side_effect = subprocess.TimeoutExpired(cmd="x", timeout=0.4)
    with (
        patch(
            "execution.system_actions.SystemActions._find_local_path", return_value=r"C:\Browser\browser.exe"
        ),
        patch("execution.system_actions.subprocess.Popen", return_value=proc),
        patch("core.sandbox.SecureExecutionSandbox.is_safe_path", return_value=True),
    ):
        ok = SystemActions.open_url("https://example.com", browser_name="chrome")
    assert ok is True


# ── NVIDIA 400 classification ────────────────────────────────────────────────


def _providers():
    return [("nvidia", "key-n", "http://n", "m"), ("groq", "key-g", "http://g", "m")]


def test_400_request_problem_does_not_failover_or_retry():
    """A deterministic 400 (bad schema/params) must not be treated as an
    outage: no failover to groq, no retry of the same malformed request."""
    from core import ai_providers, http_service

    bad = MagicMock(
        status_code=400, text='{"error":{"message":"invalid parameters: temperature out of range"}}'
    )
    providers = _providers()
    with (
        patch.object(ai_providers, "available_providers", return_value=providers),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ai_providers, "_mark_cooldown") as cooldown,
    ):
        http.post.return_value = bad
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])

    assert result is None
    assert http.post.call_count == 1, "a malformed request must not be re-sent"
    cooldown.assert_not_called()


def test_400_degraded_still_fails_over():
    """The transient NVIDIA-gateway DEGRADED 400 IS an outage: fail over."""
    from core import ai_providers, http_service

    bad = MagicMock(
        status_code=400, text='{"detail":"Function id \'948f\': DEGRADED function cannot be invoked"}'
    )
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    with (
        patch.object(ai_providers, "available_providers", return_value=_providers()),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ai_providers, "_mark_cooldown") as cooldown,
    ):
        http.post.side_effect = [bad, good]
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])
    assert result == {"choices": [{"message": {"content": "ok"}}]}
    cooldown.assert_called_once_with("nvidia")


def test_400_unavailable_variant_fails_over():
    from core import ai_providers, http_service

    bad = MagicMock(
        status_code=400, text='{"detail":"Model nemotron-3 is currently unavailable, please try again later"}'
    )
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    with (
        patch.object(ai_providers, "available_providers", return_value=_providers()),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ai_providers, "_mark_cooldown") as cooldown,
    ):
        http.post.side_effect = [bad, good]
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])
    assert result is not None
    cooldown.assert_called_once_with("nvidia")


def test_401_auth_failure_tries_next_provider_without_cooldown():
    from core import ai_providers, http_service

    bad = MagicMock(status_code=401, text='{"error":"invalid api key"}')
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    with (
        patch.object(ai_providers, "available_providers", return_value=_providers()),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ai_providers, "_mark_cooldown") as cooldown,
    ):
        http.post.side_effect = [bad, good]
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])
    assert result is not None
    cooldown.assert_not_called()  # credential problem, not load: no cooldown


def test_429_still_fails_over_with_cooldown():
    from core import ai_providers, http_service

    bad = MagicMock(status_code=429, text='{"error":"rate limited"}')
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    with (
        patch.object(ai_providers, "available_providers", return_value=_providers()),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ai_providers, "_mark_cooldown") as cooldown,
    ):
        http.post.side_effect = [bad, good]
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])
    assert result is not None
    cooldown.assert_called_once_with("nvidia")


def test_500_still_fails_over_with_cooldown():
    from core import ai_providers, http_service

    bad = MagicMock(status_code=503, text='{"error":"overloaded"}')
    good = MagicMock(status_code=200)
    good.json.return_value = {
        "choices": [{"message": [{"content": "ok"}] if False else {"message": {"content": "ok"}}}]
    }
    with (
        patch.object(ai_providers, "available_providers", return_value=_providers()),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ai_providers, "_mark_cooldown") as cooldown,
    ):
        http.post.side_effect = [bad, good]
        result = ai_providers.chat_completion([{"role": "user", "content": "hi"}])
    assert result is not None
    cooldown.assert_called_once_with("nvidia")
