"""
core/briefing_engine.py — Decomposed Daily Briefing Engine
─────────────────────────────────────────────────────────────────────────────
Extracts weather APIs, habit trackers, RSS parsing, and SAPI timing out of
the monolithic jarvis.py coordinating class.
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any, Callable

from utilities.colors import Colors
from awareness.behavior_tracker import BehaviorTracker
from awareness.reminders import TaskReminder
from integrations.search_api import SearchManager
from execution.system_actions import SystemActions

log = logging.getLogger("jarvis.briefing_engine")


def daily_briefing(memory: Any, say_sync_fn: Callable[[str, str], None]) -> None:
    """Deliver the structured daily briefing in strict sequential order.

    Called during the boot stage by StartupOrchestrator.
    """
    say_sync_fn("Here's your daily briefing.", Colors.CYAN)
    print()

    # ── 1. Personal stats (start time analysis + daily insight) ──────────────
    try:
        today = BehaviorTracker.get_today_date()
        if getattr(memory, "last_active_date", "") != today:
            # Capture last logout before resetting
            last_logout_time = memory.day_end_time

            memory.day_start_time = BehaviorTracker.format_time_now()
            memory.last_active_date = today
            memory.day_end_time = ""
            memory.save_memory()

            # Start time analysis (early/late/on-time)
            base = BehaviorTracker.time_to_minutes(memory.base_start_time)
            now_mins = BehaviorTracker.current_time_in_minutes()
            diff = now_mins - base
            lower_bound = base - 60
            upper_bound = base + 60

            if now_mins < lower_bound:
                say_sync_fn("Boss, you're too early. The system wasn't expecting you yet.", Colors.YELLOW)
            elif now_mins > upper_bound:
                say_sync_fn("Boss, you're too late. Quite a delayed entrance.", Colors.YELLOW)
            elif diff < 0:
                say_sync_fn(f"You are {abs(diff)} minutes early today, Boss. Punctual, almost.", Colors.CYAN)
            elif diff > 0:
                say_sync_fn(f"You are {diff} minutes late today, Boss. Noted.", Colors.CYAN)
            else:
                say_sync_fn("Right on time, Boss. That's new.", Colors.GREEN)

            # Daily insight (browser, songs, sleep)
            favourite_song = BehaviorTracker.get_favourite_song(memory)
            preferred_browser = BehaviorTracker.get_preferred_browser(memory)
            song_count = sum(memory.music_preferences.values())

            insights = []
            if preferred_browser:
                insights.append(f"you primarily use {preferred_browser.capitalize()}")
            if song_count > 0:
                insights.append(f"you've played {song_count} songs in total")
            if favourite_song:
                insights.append(f"'{favourite_song}' is your most played track")

            # Sleep duration
            try:
                if last_logout_time and memory.day_start_time:
                    from datetime import datetime as _dt, timedelta as _td
                    fmt = "%H:%M"
                    logout_t = _dt.strptime(last_logout_time, fmt)
                    login_t  = _dt.strptime(memory.day_start_time, fmt)
                    if login_t <= logout_t:
                        login_t += _td(days=1)
                    delta = login_t - logout_t
                    total_mins = int(delta.total_seconds() // 60)
                    slept_hrs  = total_mins // 60
                    slept_mins = total_mins % 60
                    if slept_hrs > 0 and slept_mins > 0:
                        insights.insert(0, f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''} and {slept_mins} min{'s' if slept_mins != 1 else ''}")
                    elif slept_hrs > 0:
                        insights.insert(0, f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''}")
                    elif slept_mins > 0:
                        insights.insert(0, f"you slept {slept_mins} min{'s' if slept_mins != 1 else ''}")
            except Exception:
                pass

            if insights:
                say_sync_fn(f"For context, Sir — {', '.join(insights)}.", Colors.CYAN)

    except Exception as e:
        log.debug(f"daily_briefing stats error: {e}")

    # ── 2. Pending tasks ──────────────────────────────────────────────────────
    try:
        pending = TaskReminder.get_pending_tasks(memory)
        if pending:
            count = len(pending)
            label = "task" if count == 1 else "tasks"
            say_sync_fn(f"Boss, you have {count} pending {label} today:", Colors.CYAN)
            for i, task in enumerate(pending, start=1):
                today = BehaviorTracker.get_today_date()
                overdue = task.get("date", today) < today
                marker = f"{Colors.ORANGE}[overdue]{Colors.END} " if overdue else ""
                print(f"  {Colors.YELLOW}{i}.{Colors.END} {marker}{task['text']}")
            print()
    except Exception as e:
        log.debug(f"daily_briefing tasks error: {e}")

    # ── 3. Weather ────────────────────────────────────────────────────────────
    try:
        say_sync_fn("Checking today's weather...", Colors.YELLOW)
        city = os.getenv("DEFAULT_CITY", "")
        weather = SystemActions.get_weather_info(city)
        if weather and "couldn't fetch" not in weather and "Please specify" not in weather:
            say_sync_fn(weather, Colors.GREEN)
        else:
            # Fallback to search-based weather if direct fetch fails
            query = f"weather today {city} in Celsius" if city else "weather today in Celsius"
            weather_search = SearchManager.answer_with_realtime(query)
            if weather_search and "INSUFFICIENT_DATA" not in weather_search:
                import re as _re
                def _f_to_c(m):
                    try:
                        f = float(m.group(1))
                        c = round((f - 32) * 5 / 9, 1)
                        return f"{c}°C"
                    except Exception:
                        return m.group(0)
                weather_c = _re.sub(r'(\d+(?:\.\d+)?)\s*°?\s*F\b', _f_to_c, weather_search)
                say_sync_fn(weather_c[:400], Colors.GREEN)
            else:
                say_sync_fn("Weather data unavailable right now, Sir.", Colors.YELLOW)
    except Exception as e:
        log.debug(f"daily_briefing weather error: {e}")
        say_sync_fn("Could not fetch weather, Sir.", Colors.YELLOW)

    print()

    # ── 4. Latest news ────────────────────────────────────────────────────────
    try:
        say_sync_fn("Fetching latest headlines...", Colors.YELLOW)
        news = SearchManager.answer_with_realtime("latest news India today")
        if news and "INSUFFICIENT_DATA" not in news:
            say_sync_fn(news[:500], Colors.GREEN)
        else:
            say_sync_fn("No news data available right now, Sir.", Colors.YELLOW)
    except Exception as e:
        log.debug(f"daily_briefing news error: {e}")
        say_sync_fn("Could not fetch news, Sir.", Colors.YELLOW)

    print()

    # ── 5. Trending topics ────────────────────────────────────────────────────
    try:
        say_sync_fn("Looking up what's trending...", Colors.YELLOW)
        trends = SearchManager.answer_with_realtime("trending topics India today")
        if trends and "INSUFFICIENT_DATA" not in trends:
            say_sync_fn(trends[:300], Colors.GREEN)
        else:
            say_sync_fn("Trending data unavailable right now, Sir.", Colors.YELLOW)
    except Exception as e:
        log.debug(f"daily_briefing trends error: {e}")
        say_sync_fn("Could not fetch trending topics, Sir.", Colors.YELLOW)

    print()

    # ── 6. Calendar (Google) — today's events ─────────────────────────────────
    # The facade never raises on auth/network failure; it returns a speakable
    # line either way, so this is safe to run unconditionally.
    try:
        from integrations.google.service import google_services as _gs
        say_sync_fn("Checking your calendar...", Colors.YELLOW)
        say_sync_fn(_gs.calendar_summary(days=1), Colors.GREEN)
    except Exception as e:
        log.debug(f"daily_briefing calendar error: {e}")
        say_sync_fn("Couldn't check your calendar, Sir.", Colors.YELLOW)

    print()

    # ── 7. Unread email count (Google Gmail) ──────────────────────────────────
    try:
        from integrations.google.service import google_services as _gs
        say_sync_fn("Checking your inbox...", Colors.YELLOW)
        count = _gs.unread_email_count()
        if count is None:
            say_sync_fn("Couldn't reach Gmail right now, Sir.", Colors.YELLOW)
        elif count == 0:
            say_sync_fn("Your inbox is clear, Sir.", Colors.GREEN)
        else:
            say_sync_fn(f"You have {count} unread email(s), Sir.", Colors.CYAN)
    except Exception as e:
        log.debug(f"daily_briefing email error: {e}")
        say_sync_fn("Couldn't check your inbox, Sir.", Colors.YELLOW)

    print()
