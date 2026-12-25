"""
Configuration loader for VISION system.
Reads all settings from .env file.

When integrated into JARVIS (run from project root), loads the root .env.
When run standalone from VISION/ folder, loads VISION/.env as fallback.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Try root .env first (JARVIS integration), then VISION/.env (standalone)
_this_dir = Path(__file__).resolve().parent          # VISION/
_root_dir = _this_dir.parent                         # project root

_root_env = _root_dir / ".env"
_vision_env = _this_dir / ".env"

if _root_env.exists():
    load_dotenv(_root_env)
elif _vision_env.exists():
    load_dotenv(_vision_env)
else:
    load_dotenv()  # fallback: search upward


class Config:
    # Groq
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_VISION_MODEL: str = os.getenv(
        "GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"
    )
    GROQ_BRAIN_MODEL: str = os.getenv(
        "GROQ_BRAIN_MODEL", "llama-3.3-70b-versatile"
    )

    # NVIDIA (default vision provider via the shared router)
    NVIDIA_API_KEY: str = os.getenv("NVIDIA_API_KEY", "")
    NVIDIA_VISION_MODEL: str = os.getenv(
        "NVIDIA_VISION_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"
    )

    # FreeAI.com (default vision provider via deepseek-v4.1-flash-1214)
    FREAI_API_KEY: str = os.getenv("FREAI_API_KEY", "")
    FREAI_VISION_MODEL: str = os.getenv(
        "FREAI_VISION_MODEL", "auto/reasoning:free"
    )

    # TTS
    TTS_ENGINE: str = os.getenv("TTS_ENGINE", "pyttsx3")
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "")
    ELEVENLABS_VOICE_ID: str = os.getenv("ELEVENLABS_VOICE_ID", "")

    # STT
    WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "base")

    # Voice (both input and output are optional)
    VOICE_ENABLED: bool = os.getenv("VOICE_ENABLED", "true").lower() == "true"

    # Behavior
    SCREEN_CAPTURE_INTERVAL: float = float(
        os.getenv("SCREEN_CAPTURE_INTERVAL", "0.8")
    )
    MONITOR_INTERVAL: float = float(
        os.getenv("MONITOR_INTERVAL", "1.0")
    )
    MAX_TASK_STEPS: int = int(os.getenv("MAX_TASK_STEPS", "20"))
    WAKE_WORD: str = os.getenv("WAKE_WORD", "vision")

    @classmethod
    def validate(cls):
        """Validate required config values are present.

        Vision uses the shared provider router, so any one of FREAI_API_KEY,
        NVIDIA_API_KEY or GROQ_API_KEY is sufficient.
        """
        if not cls.vision_available():
            raise ValueError(
                "No vision provider key is configured. Set FREAI_API_KEY, "
                "NVIDIA_API_KEY or GROQ_API_KEY in your .env file."
            )
        if cls.TTS_ENGINE == "elevenlabs" and not cls.ELEVENLABS_API_KEY:
            raise ValueError(
                "TTS_ENGINE is set to elevenlabs but ELEVENLABS_API_KEY is missing."
            )
        return True

    @classmethod
    def vision_available(cls) -> bool:
        """
        Return True if at least one vision-capable provider is configured.
        Cheap static check (keys present) — does NOT probe the live endpoint,
        so it cannot detect a provider-side outage. Use it to decide whether
        to even attempt a vision call.
        """
        return bool(cls.NVIDIA_API_KEY) or bool(cls.GROQ_API_KEY) or bool(cls.FREAI_API_KEY)

