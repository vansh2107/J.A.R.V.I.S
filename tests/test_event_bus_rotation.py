"""Regression tests for Task 0.4: cross-restart EventBus log rotation & .gitignore."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from event_bus import Event, EventBus

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_event_log_line_count_persists_across_instances(tmp_path: Path) -> None:
    log_file = tmp_path / "event_history.jsonl"
    lines = [json.dumps({"i": i}) + "\n" for i in range(12)]
    log_file.write_text("".join(lines), encoding="utf-8")

    b1 = EventBus(log_file=str(log_file))
    b2 = EventBus(log_file=str(tmp_path / "other.jsonl"))
    try:
        assert b1._event_log_lines == 12
        assert b2._event_log_lines == 0
    finally:
        b1.shutdown()
        b2.shutdown()


def test_event_log_rotates_when_existing_file_exceeds_cap(tmp_path: Path) -> None:
    log_file = tmp_path / "event_history.jsonl"
    # Pre-populate above a small test cap to simulate a restart with a big log.
    lines = [json.dumps({"event_type": "test", "i": i}) + "\n" for i in range(25)]
    log_file.write_text("".join(lines), encoding="utf-8")

    b = EventBus(log_file=str(log_file))
    b._EVENT_LOG_MAX_LINES = 20
    try:
        b._log_event(Event(event_type="trigger_rotation", payload={"i": 25}))
        remaining = log_file.read_text(encoding="utf-8").splitlines()
        assert len(remaining) == 10
        assert b._event_log_lines == 10
        assert json.loads(remaining[-1])["event_type"] == "trigger_rotation"
    finally:
        b.shutdown()


def test_gitignore_covers_lowercase_logs_runtime_files() -> None:
    targets = [
        "logs/proactive_learning.json",
        "logs/veronica.db-shm",
        "logs/veronica.db-wal",
        "logs/event_history.jsonl",
        "logs/snapshots.json",
    ]
    for target in targets:
        res = subprocess.run(
            ["git", "check-ignore", "-q", target],
            cwd=str(REPO_ROOT),
            check=False,
        )
        assert res.returncode == 0, f"{target} is not ignored by .gitignore"
