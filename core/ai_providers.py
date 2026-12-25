"""
core/ai_providers.py — Multi-provider AI routing with automatic failover.
─────────────────────────────────────────────────────────────────────────────
All outbound LLM traffic (intent routing, chat, search synthesis, WhatsApp
drafts, vision) goes through this module so that a rate limit, quota error,
or outage on one provider transparently falls over to the next.

Provider priority (default order):
    1. NVIDIA NIM   (default provider — nvapi- keys)
    2. Groq         (gsk_ keys)
    3. xAI          (any other XAI_API_KEY value)
    4. FreeAI.com   (fai_ keys — free tier)
Vision calls try configured vision-preferred providers first (FreeAI.com,
verified multimodal via auto/reasoning:free), then the text order.

Env configuration (all optional; unset providers are skipped):
    NVIDIA_API_KEY            — NVIDIA NIM key (nvapi-...)
    NVIDIA_MODEL              — text model override
    NVIDIA_VISION_MODEL       — vision model override
    GROQ_API_KEY / GROQ_API_KEY_1..9 — Groq keys (first usable one wins)
    GROQ_MODEL                — text model override
    GROQ_VISION_MODEL         — vision model override
    FREAI_API_KEY             — FreeAI.com key (fai_...)
    FREAI_MODEL               — text model override (default auto/reasoning:free)
    FREAI_VISION_MODEL        — vision model override (default auto/reasoning:free)
    AI_PROVIDER_ORDER         — comma-separated subset/order, e.g. "groq,nvidia"
    AI_VISION_PROVIDER_ORDER  — comma-separated order for vision calls only
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("jarvis.ai_providers")

def _groq_keys() -> List[str]:
    keys = [os.getenv(f"GROQ_API_KEY_{i}") for i in range(1, 10) if os.getenv(f"GROQ_API_KEY_{i}")]
    if not keys and os.getenv("GROQ_API_KEY"):
        keys = [os.getenv("GROQ_API_KEY")]
    return [k for k in keys if k]


def _provider_specs() -> Dict[str, Dict[str, Any]]:
    """Build provider specs lazily so .env loaded after import is respected."""
    nvidia_key = os.getenv("NVIDIA_API_KEY")
    xai_key = os.getenv("XAI_API_KEY")
    fai_key = os.getenv("FREAI_API_KEY")
    return {
        "nvidia": {
            "endpoint": "https://integrate.api.nvidia.com/v1/chat/completions",
            # Verified working 2026-12: nemotron-3.5-lightning-30b-a3b (HTTP 200).
            # nemotron-3-ultra-550b-a55b was returning HTTP 400 DEGRADED.
            "text_model": os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
            "vision_model": os.getenv("NVIDIA_VISION_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            "keys": [nvidia_key] if nvidia_key else [],
        },
        "groq": {
            "endpoint": "https://api.groq.com/openai/v1/chat/completions",
            # Verified working 2026-12: gpt-oss-120b (text). llama-3.3-70b and
            # llama-4-scout are no longer served on this key.
            "text_model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            "vision_model": os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"),
            "keys": _groq_keys(),
        },
        "xai": {
            "endpoint": "https://api.x.ai/v1/chat/completions",
            "text_model": "grok-beta",
            "vision_model": None,  # xAI text-only fallback; never selected for vision
            "vision_capable": False,
            "keys": [xai_key] if xai_key and not xai_key.startswith("gsk_") else [],
        },
        "freeai": {
            "endpoint": "https://www.freeai.com/api/v1/chat/completions",
            # Verified working 2026-12: deepseek-v4.1-flash-1214 via auto/reasoning:free
            # and auto/coding:free routes; supports image input via base64 data URLs.
            "text_model": os.getenv("FREAI_MODEL", "auto/reasoning:free"),
            "vision_model": os.getenv("FREAI_VISION_MODEL", "auto/reasoning:free"),
            "keys": [fai_key] if fai_key else [],
            "vision_capable": True,
        },
    }


def PROVIDERS() -> Dict[str, Dict[str, Any]]:
    return _provider_specs()

# HTTP statuses that mean "this provider is out of quota / too busy right now".
# Fail over instead of surfacing the error to the user.
_FAILOVER_STATUSES = {402, 408, 429, 500, 502, 503, 504}

_lock = threading.Lock()
# Per-provider cooldown after a failover-worthy error: (provider -> unix ts until)
_cooldowns: Dict[str, float] = {}
_COOLDOWN_SECONDS = 60.0


_DEFAULT_PROVIDER_ORDER = ["nvidia", "groq", "xai", "freeai"]
# Providers attempted first for vision calls when their key is configured.
_VISION_PREFERRED_ORDER = ["freeai"]


def _parse_order(env_name: str) -> List[str]:
    raw = os.getenv(env_name, "").strip()
    if not raw:
        return []
    return [p.strip().lower() for p in raw.split(",") if p.strip()]


def _provider_order(vision: bool = False) -> List[str]:
    """Resolve the enabled provider order from env + available keys.

    Vision calls use ``AI_VISION_PROVIDER_ORDER`` when set. Otherwise
    configured vision-preferred providers (FreeAI.com) are tried first,
    followed by the text provider order.
    """
    specs = PROVIDERS()
    if vision:
        explicit = _parse_order("AI_VISION_PROVIDER_ORDER")
        if explicit:
            order = explicit
        else:
            base = _parse_order("AI_PROVIDER_ORDER") or list(_DEFAULT_PROVIDER_ORDER)
            preferred = [
                p
                for p in _VISION_PREFERRED_ORDER
                if p in specs and specs[p]["keys"] and specs[p].get("vision_capable", True)
            ]
            order = preferred + [p for p in base if p not in preferred]
    else:
        order = _parse_order("AI_PROVIDER_ORDER") or list(_DEFAULT_PROVIDER_ORDER)
    return [p for p in order if p in specs and specs[p]["keys"]]


def get_provider_config(provider: str, vision: bool = False) -> Optional[Tuple[str, str, str]]:
    """Return (api_key, endpoint, model) for a provider, or None if unusable."""
    cfg = PROVIDERS().get(provider)
    if not cfg or not cfg["keys"]:
        return None
    with _cooldowns_lock():
        until = _cooldowns.get(provider, 0.0)
    import time as _time
    if _time.time() < until:
        return None
    if vision and not cfg.get("vision_capable", True):
        return None
    model = cfg["vision_model"] if vision else cfg["text_model"]
    if not model:
        return None
    return cfg["keys"][0], cfg["endpoint"], model


def _cooldowns_lock() -> threading.Lock:
    return _lock


def _mark_cooldown(provider: str) -> None:
    import time as _time
    with _lock:
        _cooldowns[provider] = _time.time() + _COOLDOWN_SECONDS


def available_providers(vision: bool = False) -> List[Tuple[str, str, str]]:
    """All usable (provider, api_key, endpoint, model-resolved) configs in priority order.

    Returns list of (provider_id, api_key, endpoint, model).
    """
    out = []
    for pid in _provider_order(vision=vision):
        resolved = get_provider_config(pid, vision=vision)
        if resolved:
            api_key, endpoint, model = resolved
            out.append((pid, api_key, endpoint, model))
    return out


def chat_completion(
    messages: List[Dict[str, Any]],
    *,
    temperature: float = 0.7,
    max_tokens: Optional[int] = None,
    timeout: float = 15.0,
    vision: bool = False,
) -> Optional[Dict[str, Any]]:
    """Send a chat completion through the provider rotation.

    Tries each enabled provider in priority order. On rate-limit / quota /
    server error, marks that provider on cooldown and moves to the next.

    Returns the parsed JSON response body on success, or None when every
    provider failed (caller should use its own fallback, e.g. Ollama).
    """
    from core.http_service import CentralHTTPService

    candidates = available_providers(vision=vision)
    if not candidates:
        log.error("AI chat requested but no provider keys are configured")
        return None

    last_error: Optional[str] = None
    for provider, api_key, endpoint, model in candidates:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        try:
            response = CentralHTTPService.post(
                endpoint, headers=headers, json=payload, timeout=timeout
            )
        except Exception as exc:  # connection error, timeout — try next provider
            log.warning("AI provider %s unreachable: %s — failing over", provider, exc)
            _mark_cooldown(provider)
            last_error = f"{provider}: {exc}"
            continue

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                last_error = f"{provider}: invalid JSON response"
                _mark_cooldown(provider)
                continue

        if response.status_code in _FAILOVER_STATUSES:
            log.warning(
                "AI provider %s returned %s — failing over to next provider",
                provider, response.status_code,
            )
            _mark_cooldown(provider)
            last_error = f"{provider}: HTTP {response.status_code}"
            continue

        # Error taxonomy for non-200 responses. The full body is always logged
        # (the terminal-truncated 200-char preview hid the actual message); the
        # classification decides whether failing over is even meaningful.
        _body_full = (response.text or "")
        _body = _body_full.lower()
        status = response.status_code

        if status == 400:
            # A 400 whose body says the function/model is DEGRADED or
            # unavailable is a provider-side outage masquerading as a request
            # error (the NVIDIA NIM gateway rejects requests that land on a
            # degraded replica during rolling deploys — the payload is fine and
            # an identical retry is re-routed and succeeds). Fail over.
            if any(
                marker in _body
                for marker in ("degraded", "unavailable", "overloaded",
                               "cannot be invoked", "try again later")
            ):
                log.warning(
                    "AI provider %s returned 400 (transient provider-side): %s — "
                    "failing over", provider, _body_full,
                )
                _mark_cooldown(provider)
                last_error = f"{provider}: HTTP 400 degraded"
                continue
            # Otherwise it is a deterministic request/schema problem: the exact
            # same malformed request would be rejected by every provider, so
            # failing over just multiplies the error and hides the real cause.
            # Do NOT fail over, do NOT retry, do NOT cooldown — surface it.
            log.error(
                "AI provider %s returned HTTP 400 — request/schema problem "
                "(not an outage; not failing over). Full body: %s",
                provider, _body_full,
            )
            last_error = f"{provider}: HTTP 400 bad request: {_body_full[:500]}"
            break

        if status in (401, 403):
            # Authentication/permission problem: this key will never work. No
            # point retrying this provider (no cooldown — it is config, not
            # load); other providers may still hold valid keys.
            log.error(
                "AI provider %s rejected credentials (HTTP %s): %s",
                provider, status, _body_full,
            )
            last_error = f"{provider}: HTTP {status} auth"
            continue

        if status == 404:
            # Missing endpoint or retired model (e.g. a provider sunsetting a
            # model). Deterministic provider-side config problem: do not
            # re-send it on every request — cool down so the rotation skips
            # this provider while the others serve traffic.
            log.error(
                "AI provider %s returned HTTP 404 (model/endpoint missing): %s "
                "— cooling down", provider, _body_full,
            )
            _mark_cooldown(provider)
            last_error = f"{provider}: HTTP 404 model/endpoint missing"
            continue

        # Everything else non-200 and non-failover: log the full body and keep
        # trying other providers without a cooldown.
        log.error("AI provider %s error %s: %s", provider, status, _body_full)
        last_error = f"{provider}: HTTP {status}"

    log.error("All AI providers failed. Last error: %s", last_error)
    return None


# ── Vision health probe ───────────────────────────────────────────────────
# A tiny 1x1 image used to check whether ANY configured provider can actually
# serve a vision request. Cached for _VISION_PROBE_TTL seconds so we don't
# ping the endpoint on every single vision command.
_VISION_PROBE_IMAGE = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
    "2mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
_VISION_PROBE_TTL = 120.0  # seconds
_vision_probe_result: Optional[bool] = None
_vision_probe_ts: float = 0.0
_vision_probe_lock = threading.Lock()


def vision_available(probe: bool = True) -> bool:
    """
    Return True if at least one configured provider can serve a vision request.

    With probe=True (default) this makes one tiny real vision call (cached for
    _VISION_PROBE_TTL seconds) so a provider-side outage is detected honestly.
    With probe=False it only checks that keys are configured (no network call).

    Callers that cannot tolerate a false "available" (the vision agent) should
    use probe=True; the result is cached so the cost is paid at most once per
    two minutes.
    """
    global _vision_probe_result, _vision_probe_ts

    if not probe:
        return bool(available_providers(vision=True))

    now = __import__("time").time()
    with _vision_probe_lock:
        if (
            _vision_probe_result is not None
            and (now - _vision_probe_ts) < _VISION_PROBE_TTL
        ):
            return _vision_probe_result

        candidates = available_providers(vision=True)
        if not candidates:
            _vision_probe_result = False
            _vision_probe_ts = now
            return False

        ok = False
        try:
            resp = chat_completion(
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{_VISION_PROBE_IMAGE}"},
                            },
                            {"type": "text", "text": "Reply with the single word: ok"},
                        ],
                    }
                ],
                max_tokens=10,
                timeout=15.0,
                vision=True,
            )
            ok = resp is not None
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("vision probe errored: %s", exc)
            ok = False

        _vision_probe_result = ok
        _vision_probe_ts = now
        if not ok:
            log.warning("No vision-capable provider responded to the health probe")
        return ok
