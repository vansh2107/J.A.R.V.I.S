"""
friday/config.py — Configuration for the FRIDAY subsystem.

Reads from the root .env file (same pattern as vision/config.py).
All FRIDAY-specific env vars are prefixed with FRIDAY_.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# ── .env resolution (root → friday/ fallback) ────────────────────────────────
_this_dir  = Path(__file__).resolve().parent   # friday/
_root_dir  = _this_dir.parent                  # project root

_root_env   = _root_dir  / ".env"
_friday_env = _this_dir  / ".env"

if _root_env.exists():
    load_dotenv(_root_env)
elif _friday_env.exists():
    load_dotenv(_friday_env)
else:
    load_dotenv()


# ── Config class ──────────────────────────────────────────────────────────────

class Config:
    # WebSocket server
    HOST: str  = os.getenv("FRIDAY_HOST", "0.0.0.0")
    PORT: int  = int(os.getenv("FRIDAY_PORT", "8765"))

    # Security
    SECRET_TOKEN: str = os.getenv("FRIDAY_SECRET_TOKEN", "friday-secret")

    # Heartbeat
    HEARTBEAT_INTERVAL: float = float(os.getenv("FRIDAY_HEARTBEAT_INTERVAL", "20.0"))
    HEARTBEAT_TIMEOUT:  float = float(os.getenv("FRIDAY_HEARTBEAT_TIMEOUT",  "60.0"))

    # Command timeouts
    COMMAND_TIMEOUT:    float = float(os.getenv("FRIDAY_COMMAND_TIMEOUT",    "15.0"))
    CONNECT_TIMEOUT:    float = float(os.getenv("FRIDAY_CONNECT_TIMEOUT",    "10.0"))

    # Reconnect behaviour (client-side hint sent in handshake)
    RECONNECT_DELAY:    float = float(os.getenv("FRIDAY_RECONNECT_DELAY",    "3.0"))
    MAX_RECONNECT_TRIES: int  = int(os.getenv("FRIDAY_MAX_RECONNECT_TRIES",  "10"))

    # If true, every STATUS/telemetry frame is printed to the JARVIS terminal (very noisy).
    TELEMETRY_BANNER: bool = os.getenv("FRIDAY_TELEMETRY_BANNER", "").lower() in ("1", "true", "yes")

    # Logging
    LOG_DIR: Path = _root_dir / "logs"

    @classmethod
    def validate(cls) -> bool:
        """Raise if required values are missing or obviously wrong."""
        if not cls.SECRET_TOKEN:
            raise ValueError("FRIDAY_SECRET_TOKEN must not be empty.")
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
