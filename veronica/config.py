"""
Configuration system for the VERONICA autonomous cognitive subsystem.
Integrates with env variables and provides defaults for personality, database, and intervals.
"""

from __future__ import annotations
import os
from pathlib import Path


class VeronicaConfig:
    """Configuration class for VERONICA."""

    # File Paths
    BASE_DIR = Path(__file__).resolve().parent.parent
    LOG_DIR = BASE_DIR / "logs"
    DEFAULT_SQLITE_PATH = LOG_DIR / "veronica.db"

    # Database Settings
    # Supports "sqlite:///path/to/db" or "postgresql://user:pass@host:port/dbname"
    DB_URL = os.getenv("VERONICA_DB_URL", f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}")

    # Adaptive Personality Settings (Hyperparameters)
    DEFAULT_WARMTH = float(os.getenv("VERONICA_DEFAULT_WARMTH", "0.6"))
    DEFAULT_PROFESSIONALISM = float(os.getenv("VERONICA_DEFAULT_PROFESSIONALISM", "0.7"))
    DEFAULT_HUMOR = float(os.getenv("VERONICA_DEFAULT_HUMOR", "0.4"))
    DEFAULT_PROACTIVITY = float(os.getenv("VERONICA_DEFAULT_PROACTIVITY", "0.5"))

    # Drift rate limits (how fast can personality values change per interaction)
    MAX_DRIFT_STEP = float(os.getenv("VERONICA_MAX_DRIFT_STEP", "0.15"))
    DECAY_RATE = float(os.getenv("VERONICA_DECAY_RATE", "0.02"))  # return to baseline

    # Cognitive Settings
    MIN_OBSERVATION_IMPORTANCE = float(os.getenv("VERONICA_MIN_OBSERVATION_IMPORTANCE", "0.2"))
    THOUGHT_INTERVAL_SEC = int(os.getenv("VERONICA_THOUGHT_INTERVAL", "15"))  # evaluate active state
    COGNITIVE_THOUGHT_INTERVAL_SEC = int(os.getenv("VERONICA_COGNITIVE_THOUGHT_INTERVAL", "60"))

    # Initiative & Proactivity settings
    INITIATIVE_EVAL_INTERVAL_SEC = int(os.getenv("VERONICA_INITIATIVE_INTERVAL", "30"))
    GLOBAL_INITIATIVE_COOLDOWN_SEC = int(os.getenv("VERONICA_INITIATIVE_COOLDOWN", "300"))
    INITIATIVE_THRESHOLD = float(os.getenv("VERONICA_INITIATIVE_THRESHOLD", "0.65"))

    # Memory Settings
    CONSOLIDATION_INTERVAL_SEC = int(os.getenv("VERONICA_CONSOLIDATION_INTERVAL", "120"))  # background worker tick
    OBSERVATION_RETENTION_COUNT = int(os.getenv("VERONICA_OBSERVATION_RETENTION_COUNT", "200"))

    # Debug Options
    DEBUG = os.getenv("VERONICA_DEBUG", "false").lower() == "true"
    SILENT_MODE = os.getenv("VERONICA_SILENT", "false").lower() == "true"

    @classmethod
    def setup_directories(cls) -> None:
        """Create necessary system folders if they do not exist."""
        cls.LOG_DIR.mkdir(parents=True, exist_ok=True)
        cls.DEFAULT_SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)


# Run directory setup automatically upon loading config
VeronicaConfig.setup_directories()
