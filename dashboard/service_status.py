"""Live service status for the web dashboard.

The dashboard opens before the rest of the boot finishes, so it must answer
"is the system online, and which services are actually up?" honestly at any
moment. This module derives that answer from the real state of each
subsystem, never from the mere existence of an object:

  * INITIALIZING         not started yet (still booting)
  * ONLINE               running and healthy
  * OFFLINE              not running
  * DEGRADED             running but reporting errors
  * AUTHENTICATION_REQUIRED  Google consent expired/revoked
  * ERROR                failed with a reason
  * SHUTTING_DOWN        application is stopping

Google token state is checked locally (token file expiry) and, when the
access token is expired, one refresh attempt is made in the background at
most once per _GOOGLE_RECHECK_SECONDS. A refresh is read-only: it never
touches mail or calendar records.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

log = logging.getLogger("DashboardServiceStatus")

INITIALIZING = "INITIALIZING"
ONLINE = "ONLINE"
OFFLINE = "OFFLINE"
DEGRADED = "DEGRADED"
AUTH_REQUIRED = "AUTHENTICATION_REQUIRED"
ERROR = "ERROR"
SHUTTING_DOWN = "SHUTTING_DOWN"

_GOOGLE_RECHECK_SECONDS = 600.0
_google_cache: Dict[str, Dict[str, Any]] = {}
_google_lock = threading.Lock()
_google_checked_at: Dict[str, float] = {}
PROCESS_START = time.time()


def _entry(state: str, detail: str = "", **extra: Any) -> Dict[str, Any]:
    return {"state": state, "detail": detail, **extra}


# ── Google (Gmail / Calendar) ────────────────────────────────────────────────

def _google_status(scope_key: str) -> Dict[str, Any]:
    """Token-file based status, with at most one background refresh attempt."""
    try:
        from integrations.google.auth import TOKENS_DIR
    except Exception as exc:  # pragma: no cover - import guard
        return _entry(ERROR, f"Google integration unavailable: {exc}")

    token_path = Path(TOKENS_DIR) / f"{scope_key}.json"
    if not token_path.exists():
        return _entry(AUTH_REQUIRED, "no saved Google token; sign-in needed")

    try:
        data = json.loads(token_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _entry(ERROR, f"token file unreadable: {exc}")

    expiry_raw = data.get("expiry") or ""
    has_refresh = bool(data.get("refresh_token"))
    try:
        expiry = datetime.fromisoformat(expiry_raw.replace("Z", "+00:00"))
        expired = expiry.timestamp() <= time.time() + 60
    except (ValueError, TypeError):
        expired = True  # unknown expiry: treat as needing a refresh check

    if not expired:
        return _entry(ONLINE, "authorized")

    if not has_refresh:
        return _entry(AUTH_REQUIRED, "token expired and no refresh token; sign-in needed")

    # Expired but refreshable: check the cached result of the last attempt.
    with _google_lock:
        cached = _google_cache.get(scope_key)
        checked = _google_checked_at.get(scope_key, 0.0)
    if cached is not None and time.time() - checked < _GOOGLE_RECHECK_SECONDS:
        return cached

    # First check in this window: answer from the cache-or-pending state and
    # let a worker refresh without blocking the dashboard request.
    pending = _entry(INITIALIZING, "refreshing Google token...")
    with _google_lock:
        if scope_key not in _google_checked_at:
            _google_checked_at[scope_key] = time.time()

            def _refresh() -> None:
                try:
                    from integrations.google.auth import get_credentials
                    get_credentials(scope_key)
                    result = _entry(ONLINE, "authorized")
                except Exception as exc:
                    result = _entry(AUTH_REQUIRED, str(exc))
                with _google_lock:
                    _google_cache[scope_key] = result
                    _google_checked_at[scope_key] = time.time()

            threading.Thread(target=_refresh, daemon=True,
                             name=f"GoogleStatus-{scope_key}").start()
    return cached or pending


# ── Local services ──────────────────────────────────────────────────────────

def _bus_status() -> Dict[str, Any]:
    try:
        from event_bus import bus
    except Exception as exc:
        return _entry(ERROR, f"event bus unavailable: {exc}")
    if getattr(bus, "is_shut_down", False):
        return _entry(SHUTTING_DOWN, "event bus shut down")
    return _entry(ONLINE, "dispatching")


def _browser_status() -> Dict[str, Any]:
    try:
        from execution.system_actions import SystemActions
        exe = SystemActions._find_local_path(SystemActions.BROWSERS["brave"])
    except Exception as exc:
        return _entry(ERROR, f"browser detection failed: {exc}")
    if exe:
        return _entry(ONLINE, "Brave found", executable=exe)
    return _entry(OFFLINE, "Brave not found on this machine")


def _env_status(engine: Any) -> Dict[str, Any]:
    env = getattr(engine, "environment_awareness", None) if engine else None
    if env is None:
        return _entry(INITIALIZING, "starts after boot")
    collectors = getattr(env, "collectors", {}) or {}
    active = [name for name, c in collectors.items()
              if getattr(getattr(c, "health", None), "is_running", False)]
    errored = [name for name, c in collectors.items()
               if getattr(getattr(c, "health", None), "error_count", 0)]
    if not collectors:
        return _entry(OFFLINE, "no collectors registered")
    if errored:
        return _entry(DEGRADED, f"collectors erroring: {', '.join(errored)}",
                      active_collectors=active)
    return _entry(ONLINE, f"{len(active)} collector(s) running", active_collectors=active)


def _veronica_status(engine: Any) -> Dict[str, Any]:
    loop = getattr(engine, "_veronica_loop", None) if engine else None
    if loop is None:
        return _entry(INITIALIZING, "starts after boot")
    if loop.is_running():
        return _entry(ONLINE, "cognitive loop running")
    return _entry(OFFLINE, "cognitive loop not running")


def get_service_status(engine: Any = None) -> Dict[str, Any]:
    """Return the full status snapshot the dashboard renders."""
    dashboard = getattr(engine, "dashboard_manager", None) if engine else None
    running = bool(getattr(engine, "running", False)) if engine else False

    services = {
        "dashboard": _entry(ONLINE, "web server running") if dashboard else _entry(OFFLINE, "not started"),
        "event_bus": _bus_status(),
        "gmail": _google_status("gmail"),
        "calendar": _google_status("calendar"),
        "tasks": _google_status("tasks"),
        "browser": _browser_status(),
        "environment": _env_status(engine),
        "veronica": _veronica_status(engine),
    }

    return {
        "time": datetime.now().isoformat(timespec="seconds"),
        "clock": datetime.now().strftime("%H:%M:%S"),
        "date": datetime.now().strftime("%A, %d %B %Y"),
        "uptime": int(time.time() - PROCESS_START),
        "state": ONLINE if running else INITIALIZING,
        "services": services,
    }
