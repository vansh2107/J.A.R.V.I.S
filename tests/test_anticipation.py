"""Tests for proactive anticipation, focus batching, and learning persistence.

Covers modules/anticipation.py (calendar/mail/tasks/disk/weather data helpers,
all of which must degrade silently) and the ProactiveScheduler additions:
deduped announcements, deep-focus batching with post-focus flush, and the
IgnoreTracker learning loop that survives restarts.

Everything is mocked or pointed at a temp path: no live Google API, no real
network, no real disk-space condition.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from modules import anticipation
from modules import proactive_intelligence as pi

# ── anticipation.next_event_soon ─────────────────────────────────────────────


def _iso_in(minutes: int) -> str:
    return (datetime.now().astimezone() + timedelta(minutes=minutes)).isoformat()


def test_next_event_soon_returns_nearest_within_window():
    events = [
        {"id": "e1", "summary": "Later", "start": _iso_in(40)},
        {"id": "e2", "summary": "Soon", "start": _iso_in(8)},
        {"id": "e3", "summary": "Sooner", "start": _iso_in(3)},
    ]
    with (
        patch.object(anticipation, "_calendar_events_for_test", create=True),
        patch("integrations.google.calendar_api.list_events", return_value=events),
    ):
        ev_id, summary, mins = anticipation.next_event_soon(within_minutes=15)
    assert ev_id == "e3"
    assert summary == "Sooner"
    assert mins == 3


def test_next_event_soon_none_when_nothing_in_window():
    events = [{"id": "e1", "summary": "Far", "start": _iso_in(90)}]
    with patch("integrations.google.calendar_api.list_events", return_value=events):
        assert anticipation.next_event_soon(within_minutes=15) is None


def test_next_event_soon_degrades_on_api_error():
    with patch("integrations.google.calendar_api.list_events", side_effect=RuntimeError("down")):
        assert anticipation.next_event_soon() is None


def test_next_event_soon_ignores_past_events():
    events = [{"id": "e1", "summary": "Already started", "start": _iso_in(-5)}]
    with patch("integrations.google.calendar_api.list_events", return_value=events):
        assert anticipation.next_event_soon(within_minutes=15) is None


# ── anticipation.tasks_due_today ─────────────────────────────────────────────


def test_tasks_due_today_filters_completed_and_future():
    today = datetime.now().date()
    yesterday = (today - timedelta(days=1)).isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    items = [
        {"id": "t1", "title": "overdue", "status": "needsAction", "due": f"{yesterday}T00:00:00.000Z"},
        {"id": "t2", "title": "today", "status": "needsAction", "due": f"{today.isoformat()}T00:00:00.000Z"},
        {"id": "t3", "title": "future", "status": "needsAction", "due": f"{tomorrow}T00:00:00.000Z"},
        {"id": "t4", "title": "done", "status": "completed", "due": f"{today.isoformat()}T00:00:00.000Z"},
        {"id": "t5", "title": "no due", "status": "needsAction"},
    ]
    with patch("integrations.google.tasks.list_tasks", return_value=items):
        due = anticipation.tasks_due_today()
    assert {t["id"] for t in due} == {"t1", "t2"}


def test_tasks_due_today_degrades_on_error():
    with patch("integrations.google.tasks.list_tasks", side_effect=RuntimeError("down")):
        assert anticipation.tasks_due_today() == []


# ── anticipation.low_disk_space ──────────────────────────────────────────────


def test_low_disk_space_flags_low_and_caches():
    anticipation._DISK_CACHE.update({"ts": 0.0, "value": None})
    fake = MagicMock(free=2 * 1024**3)  # 2 GB free
    with patch("shutil.disk_usage", return_value=fake) as du:
        first = anticipation.low_disk_space(threshold_gb=5.0)
        second = anticipation.low_disk_space(threshold_gb=5.0)  # cached
    assert first is not None and first[0] == 2.0
    assert second == first
    assert du.call_count == 1  # second call served from cache
    anticipation._DISK_CACHE.update({"ts": 0.0, "value": None})


def test_low_disk_space_none_when_plenty():
    anticipation._DISK_CACHE.update({"ts": 0.0, "value": None})
    fake = MagicMock(free=500 * 1024**3)
    with patch("shutil.disk_usage", return_value=fake):
        assert anticipation.low_disk_space(threshold_gb=5.0) is None
    anticipation._DISK_CACHE.update({"ts": 0.0, "value": None})


# ── anticipation.rain_expected ──────────────────────────────────────────────


def test_rain_expected_warns_on_rain():
    with (
        patch.dict(os.environ, {"DEFAULT_CITY": "Ahmedabad"}),
        patch(
            "execution.system_actions.SystemActions.get_weather_info",
            return_value="Ahmedabad: light rain, 24C",
        ),
    ):
        msg = anticipation.rain_expected()
    assert msg and "umbrella" in msg.lower()


def test_rain_expected_none_when_clear():
    with (
        patch.dict(os.environ, {"DEFAULT_CITY": "Ahmedabad"}),
        patch(
            "execution.system_actions.SystemActions.get_weather_info",
            return_value="Ahmedabad: clear sky, 30C",
        ),
    ):
        assert anticipation.rain_expected() is None


def test_rain_expected_none_without_city():
    with patch.dict(os.environ, {"DEFAULT_CITY": ""}):
        assert anticipation.rain_expected() is None


# ── Scheduler: deduped announcements ────────────────────────────────────────


def _fresh_scheduler():
    spoken = []
    sched = pi.ProactiveScheduler(lambda msg, col="": spoken.append(msg), memory=None)
    return sched, spoken


def _run_anticipation(sched, *, event=None, mail=None, tasks=None, disk=None, rain=None):
    """Run one anticipation tick with all sources mocked, forcing pulls due."""
    for k in ("calendar", "mail", "tasks", "disk", "weather"):
        sched._last_fired.pop(f"pull_{k}", None)
    snap = MagicMock(workflow="idle", idle=True, cpu=10, ram=20, media_playing=False)
    with (
        patch("modules.anticipation.next_event_soon", return_value=event),
        patch("modules.anticipation.new_important_mail", return_value=mail or []),
        patch("modules.anticipation.tasks_due_today", return_value=tasks or []),
        patch("modules.anticipation.low_disk_space", return_value=disk),
        patch("modules.anticipation.rain_expected", return_value=rain),
    ):
        sched._tick_anticipation(snap)


def test_calendar_announced_once_then_deduped():
    sched, spoken = _fresh_scheduler()
    _run_anticipation(sched, event=("ev1", "Standup", 10))
    _run_anticipation(sched, event=("ev1", "Standup", 10))
    assert sum("Standup" in s for s in spoken) == 1


def test_mail_announces_newest_and_dedupes():
    sched, spoken = _fresh_scheduler()
    mail = [{"id": "m1", "from": "Alice <a@x.com>", "subject": "Hello"}]
    _run_anticipation(sched, mail=mail)
    _run_anticipation(sched, mail=mail)  # same message, deduped
    assert sum("Alice" in s for s in spoken) == 1


def test_mail_only_announces_fresh_ids():
    sched, spoken = _fresh_scheduler()
    _run_anticipation(sched, mail=[{"id": "m1", "from": "A", "subject": "one"}])
    _run_anticipation(
        sched,
        mail=[
            {"id": "m1", "from": "A", "subject": "one"},
            {"id": "m2", "from": "B", "subject": "two"},
        ],
    )
    # second call should mention B but not repeat A
    assert any("B" in s for s in spoken)
    assert sum("one" in s for s in spoken) == 1


def test_tasks_announced_once():
    sched, spoken = _fresh_scheduler()
    tasks = [{"id": "t1", "title": "Pay bill", "due": "2026-12-19"}]
    _run_anticipation(sched, tasks=tasks)
    _run_anticipation(sched, tasks=tasks)
    assert sum("Pay bill" in s for s in spoken) == 1


def test_disk_and_rain_fire():
    sched, spoken = _fresh_scheduler()
    _run_anticipation(sched, disk=(2.0, "C:"), rain="Rain likely, Boss.")
    assert any("Disk space" in s for s in spoken)
    assert any("Rain likely" in s for s in spoken)


def test_pull_throttle_prevents_repeated_api_calls():
    sched, _ = _fresh_scheduler()
    snap = MagicMock()
    # Mock EVERY source: an unmocked pull would hit the live Google API.
    with (
        patch("modules.anticipation.next_event_soon", return_value=None) as m,
        patch("modules.anticipation.new_important_mail", return_value=[]),
        patch("modules.anticipation.tasks_due_today", return_value=[]),
        patch("modules.anticipation.low_disk_space", return_value=None),
        patch("modules.anticipation.rain_expected", return_value=None),
    ):
        sched._tick_anticipation(snap)
        sched._tick_anticipation(snap)  # within 60s -> no second pull
    assert m.call_count == 1


# ── Scheduler: focus batching + flush ───────────────────────────────────────


def test_medium_deferred_in_focus_then_flushed():
    sched, spoken = _fresh_scheduler()
    sched._attention._state = pi.AttentionState.FOCUSED
    sched._fire("task_due", "A task alert.", pi.Priority.MEDIUM)
    assert spoken == []
    assert len(sched._deferred) == 1

    sched._attention._state = pi.AttentionState.WORKING
    sched._flush_deferred()
    assert spoken == ["A task alert."]
    assert len(sched._deferred) == 0


def test_multiple_deferred_summarized():
    sched, spoken = _fresh_scheduler()
    sched._attention._state = pi.AttentionState.FOCUSED
    sched._fire("task_due", "Task one.", pi.Priority.MEDIUM)
    sched._fire("email_alert", "Mail two.", pi.Priority.MEDIUM)
    sched._attention._state = pi.AttentionState.WORKING
    sched._flush_deferred()
    assert len(spoken) == 1
    assert "1 more" in spoken[0]


def test_high_priority_not_deferred():
    sched, spoken = _fresh_scheduler()
    sched._attention._state = pi.AttentionState.FOCUSED
    # HIGH is blocked by focus threshold anyway; ensure nothing is stashed.
    sched._fire("system_cpu", "CPU!", pi.Priority.HIGH)
    assert len(sched._deferred) == 0


def test_no_flush_while_still_focused():
    sched, spoken = _fresh_scheduler()
    sched._attention._state = pi.AttentionState.FOCUSED
    sched._fire("task_due", "Task.", pi.Priority.MEDIUM)
    sched._flush_deferred()  # still focused -> no flush
    assert spoken == []
    assert len(sched._deferred) == 1


# ── IgnoreTracker: learning persists across instances ──────────────────────


def test_ignore_learning_persists(tmp_path, monkeypatch):
    store = tmp_path / "learning.json"
    monkeypatch.setattr(pi.IgnoreTracker, "_STORE_PATH", str(store))

    t = pi.IgnoreTracker()
    for _ in range(6):
        t.record_suggestion("companion_chat")
        t._last_suggestion_time -= 200
        t.record_command("unrelated")
    mult = t.get_cooldown_multiplier("companion_chat")
    assert mult > 1.0

    # A fresh instance (simulating restart) must recover the same learning.
    t2 = pi.IgnoreTracker()
    assert t2.get_cooldown_multiplier("companion_chat") == mult


def test_accepts_reduce_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(pi.IgnoreTracker, "_STORE_PATH", str(tmp_path / "l.json"))
    t = pi.IgnoreTracker()
    # 6 accepts, no ignores -> multiplier stays 1.0
    for _ in range(6):
        t.record_suggestion("companion_chat")
        t.record_command("play music")
    assert t.get_cooldown_multiplier("companion_chat") == 1.0


# ── Status surface ─────────────────────────────────────────────────────────


def test_status_includes_mode_and_attention():
    sched, _ = _fresh_scheduler()
    st = sched.get_status()
    assert "mode" in st and "attention_state" in st
