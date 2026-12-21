"""
friday/config.py — Configuration for the FRIDAY subsystem.

Reads from the root .env file (same pattern as vision/config.py).
All FRIDAY-specific env vars are prefixed with FRIDAY_.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# ── .env resolution (repo root → FRIDAY/ → friday_core/ fallback) ───────────
_this_dir  = Path(__file__).resolve().parent   # FRIDAY/friday_core/
_root_dir  = _this_dir.parent.parent           # repository root

_root_env   = _root_dir / ".env"
_friday_env = _this_dir.parent / ".env"

if _root_env.exists():
    load_dotenv(_root_env)
elif _friday_env.exists():
    load_dotenv(_friday_env)
else:
    load_dotenv()


# ── Safe env parsing helpers ──────────────────────────────────────────────────

def _env_int(name: str, default: int) -> int:
    """Parse an int env var; raise a clear error instead of a raw ValueError."""
    raw = os.getenv(name, str(default))
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, str(default))
    try:
        return float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number, got {raw!r}") from None


_DEFAULT_TOKEN = "friday-secret"

# ── Config class ──────────────────────────────────────────────────────────────

class Config:
    # WebSocket server
    HOST: str  = os.getenv("FRIDAY_HOST", "0.0.0.0")
    PORT: int  = _env_int("FRIDAY_PORT", 8765)

    # Security
    SECRET_TOKEN: str = os.getenv("FRIDAY_SECRET_TOKEN", _DEFAULT_TOKEN)

    @classmethod
    def using_default_token(cls) -> bool:
        """True when the shipped insecure default token is still in use."""
        return cls.SECRET_TOKEN == _DEFAULT_TOKEN

    # Heartbeat
    HEARTBEAT_INTERVAL: float = _env_float("FRIDAY_HEARTBEAT_INTERVAL", 20.0)
    HEARTBEAT_TIMEOUT:  float = _env_float("FRIDAY_HEARTBEAT_TIMEOUT",  60.0)

    # Command timeouts
    COMMAND_TIMEOUT:    float = _env_float("FRIDAY_COMMAND_TIMEOUT",    15.0)
    CONNECT_TIMEOUT:    float = _env_float("FRIDAY_CONNECT_TIMEOUT",    10.0)

    # Reconnect behaviour (client-side hint sent in handshake)
    RECONNECT_DELAY:    float = _env_float("FRIDAY_RECONNECT_DELAY",    3.0)
    MAX_RECONNECT_TRIES: int  = _env_int("FRIDAY_MAX_RECONNECT_TRIES",  10)

    # If true, every STATUS/telemetry frame is printed to the JARVIS terminal (very noisy).
    TELEMETRY_BANNER: bool = os.getenv("FRIDAY_TELEMETRY_BANNER", "").lower() in ("1", "true", "yes")

    # Logging
    LOG_DIR: Path = _root_dir / "logs"

    @classmethod
    def validate(cls) -> bool:
        """Raise if required values are missing or obviously wrong."""
        if not cls.SECRET_TOKEN:
            raise ValueError("FRIDAY_SECRET_TOKEN must not be empty.")
        if cls.using_default_token():
            # Loud warning: the shipped default token is public knowledge.
            import logging
            logging.getLogger("friday.config").warning(
                "FRIDAY_SECRET_TOKEN is the insecure default ('friday-secret'). "
                "Set a strong random token in .env before exposing the server "
                "on any network beyond your own."
            )
        if not (1024 <= cls.PORT <= 65535):
            raise ValueError(f"FRIDAY_PORT={cls.PORT} is out of valid range.")
        return True

    @classmethod
    def as_dict(cls) -> dict:
        """Return a safe (no secrets) snapshot for logging."""
        return {
            "host":               cls.HOST,
            "port":               cls.PORT,
            "heartbeat_interval": cls.HEARTBEAT_INTERVAL,
            "heartbeat_timeout":  cls.HEARTBEAT_TIMEOUT,
            "command_timeout":    cls.COMMAND_TIMEOUT,
            "reconnect_delay":    cls.RECONNECT_DELAY,
        }
