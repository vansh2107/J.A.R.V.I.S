"""
Observability and logging subsystem for VERONICA.
Implements colorful, structured logging with level filtering and asynchronous-friendly file loggers.
"""

from __future__ import annotations
import json
import logging
import os
import sys
import time
from typing import Any, Dict, Optional


class VeronicaLogger:
    """Production-grade logger for VERONICA subsystem."""

    _logger: Optional[logging.Logger] = None
    _file_handler: Optional[logging.FileHandler] = None
    _jsonl_handler: Optional[Any] = None

    # ANSI Color Escapes for Console Output
    COLOR_CYAN = "\033[96m"
    COLOR_MAGENTA = "\033[95m"
    COLOR_YELLOW = "\033[93m"
    COLOR_RED = "\033[91m"
    COLOR_GREEN = "\033[92m"
    COLOR_RESET = "\033[0m"

    @classmethod
    def get_logger(cls) -> logging.Logger:
        """Retrieve or initialize the VERONICA logger singleton."""
        if cls._logger is not None:
            return cls._logger

        # Setup standard logger
        cls._logger = logging.getLogger("VERONICA")
        cls._logger.setLevel(logging.INFO)
        cls._logger.propagate = False

        # Formatter
        class VeronicaConsoleFormatter(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                # Add timestamp and customize coloring based on log level
                level = record.levelname
                msg = record.getMessage()
                ts = time.strftime("%H:%M:%S", time.localtime(record.created))

                if record.levelno >= logging.ERROR:
                    color = cls.COLOR_RED
                elif record.levelno >= logging.WARNING:
                    color = cls.COLOR_YELLOW
                elif record.levelno == logging.INFO:
                    # Specific tag colors
                    if "[COGNITION]" in msg:
                        color = cls.COLOR_CYAN
                    elif "[BEHAVIOR]" in msg:
                        color = cls.COLOR_MAGENTA
                    elif "[MEMORY]" in msg:
                        color = cls.COLOR_GREEN
                    else:
                        color = cls.COLOR_CYAN
                else:
                    color = cls.COLOR_RESET

                return f"{ts} | {color}VERONICA: {msg}{cls.COLOR_RESET}"

        # Console Handler — capped at INFO so per-event chatter (which is logged
        # at DEBUG) never floods the terminal. Fine-grained detail still goes to
        # the file handler below, which runs at DEBUG.
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(VeronicaConsoleFormatter())
        console.setLevel(logging.INFO)
        cls._logger.addHandler(console)

        # File Handler (Production Debugging)
        try:
            log_dir = os.path.join("logs")
            os.makedirs(log_dir, exist_ok=True)
            log_file = os.path.join(log_dir, "veronica.log")

            cls._file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_formatter = logging.Formatter(
                "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
            )
            cls._file_handler.setFormatter(file_formatter)
            cls._file_handler.setLevel(logging.DEBUG)
            cls._logger.addHandler(cls._file_handler)
            cls._logger.setLevel(logging.DEBUG)  # Capture debug info to file
        except Exception as e:
            # Fallback if logs directory is not writable
            sys.stderr.write(f"VERONICA Logger warning: could not write file logs: {e}\n")

        return cls._logger

    @classmethod
    def set_debug(cls, enabled: bool) -> None:
        """Dynamically enable or disable verbose debugging output."""
        logger = cls.get_logger()
        if enabled:
            logger.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.INFO)

    @classmethod
    def info(cls, msg: str, *args: Any) -> None:
        """Log general informational message."""
        cls.get_logger().info(msg, *args)

    @classmethod
    def debug(cls, msg: str, *args: Any) -> None:
        """Log fine-grained debugging details."""
        cls.get_logger().debug(msg, *args)

    @classmethod
    def warning(cls, msg: str, *args: Any) -> None:
        """Log subsystem warnings."""
        cls.get_logger().warning(msg, *args)

    @classmethod
    def error(cls, msg: str, *args: Any, exc_info: bool = True) -> None:
        """Log failures and exceptions."""
        cls.get_logger().error(msg, *args, exc_info=exc_info)

    @classmethod
    def log_thought(cls, thought: str) -> None:
        """Format and log internal thought processes."""
        cls.info(f"[COGNITION] Thought: {thought}")

    @classmethod
    def log_behavior(cls, behavior: str) -> None:
        """Format and log personality adjustments."""
        cls.info(f"[BEHAVIOR] Shift: {behavior}")

    @classmethod
    def log_memory(cls, memory: str) -> None:
        """Format and log memory consolidations."""
        cls.info(f"[MEMORY] Consolidate: {memory}")

    @classmethod
    def log_initiative(cls, initiative: str) -> None:
        """Format and log proactive initiatives."""
        cls.info(f"{cls.COLOR_YELLOW}[INITIATIVE] Triggered: {initiative}{cls.COLOR_RESET}")

    @classmethod
    def log_structured(cls, event_type: str, data: Dict[str, Any]) -> None:
        """Write observation data directly to an observability JSONL file."""
        try:
            log_dir = os.path.join("logs")
            os.makedirs(log_dir, exist_ok=True)
            jsonl_file = os.path.join(log_dir, "veronica_observability.jsonl")
            record = {
                "timestamp": time.time(),
                "event_type": event_type,
                "data": data,
            }
            with open(jsonl_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception as e:
            cls.debug(f"Failed to log structured event: {e}")
