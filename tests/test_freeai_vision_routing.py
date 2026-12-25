"""Regression tests for FreeAI.com vision routing and provider failover.

Motivated by a live VISION log where vision calls kept hitting NVIDIA (503)
and Groq (404 model retired) before reaching FreeAI, and where FreeAI's
reasoning route returned empty content for `find_element` at 256 tokens.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

import config  # noqa: F401  (pin before cv2/pyscreeze can shadow it)

_ENV_KEYS = (
    "NVIDIA_API_KEY",
    "GROQ_API_KEY",
    "GROQ_API_KEY_1",
    "XAI_API_KEY",
    "FREAI_API_KEY",
    "AI_PROVIDER_ORDER",
    "AI_VISION_PROVIDER_ORDER",
)


@pytest.fixture
def clean_provider_env(monkeypatch, tmp_path):
    """Isolate provider env vars and cooldown state for router tests."""
    from core import ai_providers

    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    with patch.dict(ai_providers._cooldowns, {}, clear=True):
        yield ai_providers


def test_vision_order_prefers_freeai_when_configured(clean_provider_env, monkeypatch):
    ap = clean_provider_env
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    monkeypatch.setenv("FREAI_API_KEY", "fai-test")

    vision_order = [p for p, *_ in ap.available_providers(vision=True)]
    assert vision_order[0] == "freeai"
    assert vision_order == ["freeai", "nvidia", "groq"]

    # Text order is unchanged: NVIDIA stays the default text provider.
    text_order = [p for p, *_ in ap.available_providers(vision=False)]
    assert text_order == ["nvidia", "groq", "freeai"]


def test_vision_order_env_override(clean_provider_env, monkeypatch):
    ap = clean_provider_env
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("FREAI_API_KEY", "fai-test")
    monkeypatch.setenv("AI_VISION_PROVIDER_ORDER", "nvidia,freeai")

    vision_order = [p for p, *_ in ap.available_providers(vision=True)]
    assert vision_order == ["nvidia", "freeai"]


def test_vision_order_falls_back_without_freeai_key(clean_provider_env, monkeypatch):
    ap = clean_provider_env
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")

    vision_order = [p for p, *_ in ap.available_providers(vision=True)]
    assert vision_order == ["nvidia", "groq"]


def test_404_retired_model_marks_cooldown_and_fails_over(clean_provider_env):
    from core import http_service

    ap = clean_provider_env
    missing = MagicMock(
        status_code=404,
        text='{"error":{"message":"The model `meta-llama/llama-4-scout-17b-16e-instruct` '
        'does not exist or you do not have access to it."}}',
    )
    good = MagicMock(status_code=200)
    good.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
    providers = [("groq", "key-g", "http://g", "m"), ("freeai", "key-f", "http://f", "m")]
    with (
        patch.object(ap, "available_providers", return_value=providers),
        patch.object(http_service, "CentralHTTPService") as http,
        patch.object(ap, "_mark_cooldown") as cooldown,
    ):
        http.post.side_effect = [missing, good]
        result = ap.chat_completion([{"role": "user", "content": "hi"}], vision=True)

    assert result == {"choices": [{"message": {"content": "ok"}}]}
    cooldown.assert_called_once_with("groq")


def test_find_element_requests_enough_tokens_for_reasoning_route(clean_provider_env):
    from vision.ai_brain import AIBrain

    brain = AIBrain()
    captured = {}

    def fake_chat(**kwargs):
        captured.update(kwargs)
        return '{"found": true, "x": 10, "y": 20, "description": "ok"}'

    with patch.object(brain, "_chat", side_effect=fake_chat):
        result = brain.find_element("ZmFrZQ==", "Send button")

    assert result["found"] is True
    assert captured["vision"] is True
    assert captured["max_tokens"] >= 1024


# ── vision.config: FreeAI key is a first-class vision provider ───────────────


def test_config_validate_accepts_freeai_only_key(monkeypatch):
    from vision.config import Config

    monkeypatch.setattr(Config, "NVIDIA_API_KEY", "")
    monkeypatch.setattr(Config, "GROQ_API_KEY", "")
    monkeypatch.setattr(Config, "FREAI_API_KEY", "fai-test")
    monkeypatch.setattr(Config, "TTS_ENGINE", "pyttsx3")
    assert Config.validate() is True
