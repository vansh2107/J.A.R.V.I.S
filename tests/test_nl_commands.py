"""Tests for natural-language command understanding:
  - utilities/nl_datetime.py          (date/time parsing)
  - cognition/command_intent.py       (AI-fallback rescue classifier)
  - integrations/google/commands.py   (NL Google actions)
Every Google API call is mocked: no live network, no real email sent.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

import config  # noqa: F401  (pin before cv2/pyscreeze can shadow it)
from utilities.nl_datetime import parse_duration, parse_when, strip_when, to_iso_local

NOW = datetime(2026, 12, 20, 18, 0)  # Sunday evening

# ── nl_datetime ───────────────────────────────────────────────────────────────


def test_tomorrow_at_3_means_3pm():
    assert parse_when("meeting tomorrow at 3", now=NOW) == datetime(2026, 12, 21, 15, 0)


def test_tomorrow_with_no_time_defaults_to_morning():
    assert parse_when("dentist tomorrow", now=NOW) == datetime(2026, 12, 21, 9, 0)


def test_weekday_resolves_to_next_occurrence():
    # Sunday + "monday" -> the next day
    assert parse_when("standup on monday at 10am", now=NOW) == datetime(2026, 12, 21, 10, 0)


def test_next_same_weekday_skips_a_week():
    assert parse_when("next sunday at 10", now=NOW) == datetime(2026, 12, 27, 10, 0)


def test_relative_offset():
    assert parse_when("remind me in 30 minutes", now=NOW) == datetime(2026, 12, 20, 18, 30)


def test_past_time_rolls_to_tomorrow():
    assert parse_when("at 9", now=NOW) == datetime(2026, 12, 21, 9, 0)


def test_tonight_at_8():
    assert parse_when("tonight at 8", now=NOW) == datetime(2026, 12, 20, 20, 0)


def test_pm_meridiem_and_colon_time():
    # 14:30 is already past the 18:00 "now", so it rolls to tomorrow.
    assert parse_when("call at 2:30 pm", now=NOW) == datetime(2026, 12, 21, 14, 30)
    # 09:15 is also past -> tomorrow morning.
    assert parse_when("call at 9:15 am", now=NOW) == datetime(2026, 12, 21, 9, 15)


def test_no_date_returns_none():
    assert parse_when("schedule a meeting", now=NOW) is None


def test_duration():
    assert parse_duration("meeting for 30 minutes") == timedelta(minutes=30)
    assert parse_duration("call for 2 hours") == timedelta(hours=2)
    assert parse_duration("no duration", default=timedelta(hours=1)) == timedelta(hours=1)


def test_strip_when_leaves_title():
    assert strip_when("meeting tomorrow at 3").strip() == "meeting"
    assert strip_when("dentist next friday 10am").strip() == "dentist"


def test_iso_local_has_offset():
    iso = to_iso_local(datetime(2026, 12, 21, 15, 0))
    assert iso.startswith("2026-12-21T15:00:00")
    assert iso != "2026-12-21T15:00:00"  # an offset was appended


# ── command_intent: AI-fallback rescue ───────────────────────────────────────


def test_rescue_read_emails():
    from cognition.command_intent import classify_command

    out = classify_command("read my emails")
    assert out and out["type"] == "command" and out["intent"] == "read_email"


def test_rescue_draft_mail():
    from cognition.command_intent import classify_command

    out = classify_command("draft an email to raj about the invoice")
    assert out and out["intent"] in ("draft_email", "read_email")


def test_rescue_open_app():
    from cognition.command_intent import classify_command

    out = classify_command("open spotify")
    assert out and out["intent"] == "open_app" and out["entities"]["app"] == "spotify"


def test_rescue_play():
    from cognition.command_intent import classify_command

    out = classify_command("play lofi beats")
    assert out and out["intent"] == "play_song" and out["entities"]["song"] == "lofi beats"


@pytest.mark.parametrize(
    "text",
    [
        "what is a black hole",
        "hi jarvis",
        "hello",
        "why is the sky blue",
        "explain recursion",
        "can you explain quantum computing",
        "thanks",
    ],
)
def test_chat_is_not_rescued(text):
    from cognition.command_intent import classify_command

    assert classify_command(text) is None


def test_actionable_detection():
    from cognition.command_intent import is_actionable

    assert is_actionable({"type": "command", "intent": "open_app"})
    assert is_actionable({"type": "query", "intent": "information_query"})
    assert not is_actionable({"type": "chat"})
    assert not is_actionable({"type": "fallback", "confidence": 0})
    assert not is_actionable(None)


# ── command_intent: general command families ─────────────────────────────────


@pytest.mark.parametrize(
    "text,intent",
    [
        ("pause the music", "media_control"),
        ("skip this song", "media_control"),
        ("resume", "media_control"),
        ("mute", "system_action"),
        ("lock my computer", "system_action"),
        ("volume up", "system_action"),
        ("shut down", "system_action"),
        ("take a screenshot", "screenshot"),
        ("translate good morning to hindi", "translate"),
        ("close chrome", "close_app"),
        ("switch to vs code", "focus_app"),
        ("hey jarvis, open spotify", "open_app"),
        ("can you play some jazz", "play_song"),
        ("search crex", "open_url"),
        ("search crex live", "open_url"),
        ("search youtube for python", "open_url"),
    ],
)
def test_rescue_general_families(text, intent):
    from cognition.command_intent import classify_command

    out = classify_command(text)
    assert out is not None, text
    assert out["intent"] == intent, (text, out)


def test_polite_prefix_is_stripped():
    from cognition.command_intent import normalize_request

    assert normalize_request("Hey Jarvis, could you please open chrome?") == "open chrome"


def test_search_crex_uses_known_website():
    from cognition.command_intent import classify_command

    out = classify_command("search crex")
    assert out["intent"] == "open_url"
    assert out["entities"]["url"] == "https://crex.live"


def test_search_crex_live_is_a_known_site():
    from cognition.command_intent import classify_command

    out = classify_command("search crex live")
    assert out["entities"]["url"] == "https://crex.live"


def test_open_website_crex_cleans_target_and_requests_browser():
    from cognition.command_parser import CommandParser

    parsed = CommandParser.parse_open("open website crex")
    assert parsed["app"] == "crex"
    assert parsed["force_browser"] is True
    assert parsed["skip_files"] is True
    assert parsed["want_app"] is False  # a web request, not an app request


def test_crex_is_a_canonical_web_app():
    from execution.system_actions import SystemActions

    assert SystemActions.WEB_APPS["crex"] == "https://crex.live"


def test_media_action_aliases():
    from cognition.command_intent import classify_command

    assert classify_command("skip")["entities"]["action"] == "next"
    assert classify_command("prev")["entities"]["action"] == "previous"


def test_system_verb_aliases():
    from cognition.command_intent import classify_command

    assert classify_command("mute")["entities"]["action"] == "mute"
    assert classify_command("increase volume")["entities"]["action"] == "volume_up"
    assert classify_command("lock the screen")["entities"]["action"] == "lock"


def test_set_volume_extracts_level():
    from cognition.command_intent import classify_command

    out = classify_command("set volume to 35")
    assert out["entities"] == {"action": "set_volume", "level": 35}


def test_natural_volume_phrasings_route_to_execution():
    """Regression: "decrease the volume" (with an article) fell through the
    anchored regex and was answered by the AI with steps instead of acting."""
    from cognition.command_intent import classify_command

    cases = {
        "decrease the volume": "volume_down",
        "lower the volume": "volume_down",
        "turn down the volume": "volume_down",
        "turn it down": "volume_down",
        "increase the volume": "volume_up",
        "turn up the volume": "volume_up",
        "turn it up": "volume_up",
    }
    for phrase, action in cases.items():
        out = classify_command(phrase)
        assert out is not None, f"{phrase!r} was not classified"
        assert out["entities"]["action"] == action, phrase


def test_bare_volume_level_sets_it():
    from cognition.command_intent import classify_command

    assert classify_command("volume 30")["entities"] == {"action": "set_volume", "level": 30}


def test_executable_gate():
    from cognition.command_intent import is_executable

    assert is_executable({"intent": "media_control"})
    assert is_executable({"intent": "open_app"})
    assert not is_executable({"intent": "vague_unknown"})
    assert not is_executable(None)


def test_every_classified_intent_is_executable():
    """The pre-AI parse skips the AI only for executable intents; a classifier
    branch missing from EXECUTABLE_INTENTS would silently fall back to the AI."""
    from cognition.command_intent import classify_command, is_executable

    samples = [
        "pause music",
        "play lofi",
        "mute",
        "decrease the volume",
        "volume 30",
        "take a screenshot",
        "translate hello to spanish",
        "read my email",
        "open brave",
        "search youtube for lofi",
        "close chrome",
        "switch to brave",
        "open 2nd tab",
        "minimize all windows",
        "type hello",
        "press enter",
        "scroll down",
        "find my file report.pdf",
    ]
    for cmd in samples:
        out = classify_command(cmd)
        assert out is not None, f"{cmd!r} no longer classified"
        assert is_executable(out), f"{cmd!r} -> {out['intent']} not executable"


def test_ai_router_only_runs_for_unparsed_commands():
    """Given commands are parsed before the AI, and the AI is skipped when the
    parse is executable. Guards the ordering in jarvis.py LAYER 2."""
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "jarvis.py").read_text(encoding="utf-8")
    layer2 = src.index("LAYER 2: AI ROUTING")
    pre_parse = src.index("_pre = classify_command(command)", layer2)
    ai_call = src.index("ai_data = IntentRouter.route(command, context=_ai_ctx)", layer2)
    assert pre_parse < ai_call, "classify_command must run before IntentRouter.route"


# ── Sandbox: audio verbs are dispatched, not silently dropped ───────────────


@pytest.mark.parametrize("verb", ["mute", "unmute", "volume_up", "volume_down"])
def test_sandbox_dispatches_audio_verbs(verb):
    from unittest.mock import MagicMock, patch

    from core.sandbox import SecureExecutionSandbox as Sandbox

    fake = MagicMock()
    fake.mute_volume.return_value = True
    fake.unmute_volume.return_value = True
    fake.increase_volume.return_value = (True, 50, "")
    fake.decrease_volume.return_value = (True, 40, "")
    # Privileged actions need an approval handler; the user's real one is
    # the interactive prompt, auto-approved in tests.
    Sandbox.set_approval_handler(lambda act, params: True)
    try:
        with patch("execution.system_actions.SystemActions", fake):
            assert Sandbox.execute_action("system_action", {"action": verb}) is True
    finally:
        Sandbox.set_approval_handler(None)


def test_sandbox_set_volume_clamps_level():
    from core.sandbox import SecureExecutionSandbox as Sandbox

    _intent, params = Sandbox.compile_intent(
        {"intent": "system_action", "entities": {"action": "set_volume", "level": "250"}}
    )
    assert params == {"action": "set_volume", "level": 100}


# ── Google NL command layer (all API calls mocked) ──────────────────────────


@pytest.fixture
def gsvc():
    svc = MagicMock()
    svc.list_unread.return_value = "2 unread"
    svc.list_unread_items.return_value = [
        {"id": "m1", "from": "Raj", "subject": "Invoice", "date": ""},
        {"id": "m2", "from": "Mom", "subject": "Dinner", "date": ""},
    ]
    svc.read_email.return_value = "From Raj — Invoice"
    svc.draft_email.return_value = (True, "Draft ready for raj@x.com — 'invoice'. Say 'send it' to send.")
    svc.send_email_now.return_value = (True, "Email sent to raj@x.com, Boss.")
    svc.add_event.return_value = "Added 'meeting' to your calendar, Boss."
    svc.add_task.return_value = "Added task 'call mom', Boss."
    svc.contacts_search_items.return_value = [
        {"name": "Raj Patel", "emails": ["raj@x.com"], "phones": []},
    ]
    return svc


@pytest.fixture
def glayer(gsvc):
    from integrations.google.commands import GoogleCommandLayer

    return GoogleCommandLayer(services=gsvc)


def test_read_my_emails_is_handled(glayer, gsvc):
    handled, msg = glayer.handle("read my emails")
    assert handled
    gsvc.list_unread.assert_called_once()


def test_draft_email_two_step(glayer, gsvc):
    handled, msg = glayer.handle("draft a mail to raj about the invoice saying please review it")
    assert handled
    gsvc.draft_email.assert_called_once()
    to, subject, body = gsvc.draft_email.call_args[0]
    assert to == "raj@x.com"  # resolved via contacts
    assert "invoice" in subject.lower()
    assert body == "please review it"
    # "send it" sends the pending draft
    handled2, msg2 = glayer.handle("send it")
    assert handled2
    gsvc.send_email_now.assert_called_once()


def test_cancel_pending_draft(glayer, gsvc):
    glayer.handle("draft a mail to raj about the invoice")
    handled, msg = glayer.handle("cancel")
    assert handled
    gsvc.send_email_now.assert_not_called()


def test_missing_recipient_asks(glayer, gsvc):
    handled, msg = glayer.handle("draft a mail about the invoice")
    assert handled and "to" in msg.lower()
    gsvc.draft_email.assert_not_called()
    # Answer the recipient question: it then asks for the body.
    handled2, msg2 = glayer.handle("raj")
    assert handled2 and "say" in msg2.lower()
    assert gsvc.draft_email.call_count == 0
    # Answer the body question: now the draft is created.
    handled3, _ = glayer.handle("please review the attached invoice")
    assert handled3
    gsvc.draft_email.assert_called_once()


def test_schedule_meeting_with_time(glayer, gsvc):
    handled, msg = glayer.handle("schedule a meeting tomorrow at 3")
    assert handled
    args = gsvc.add_event.call_args[0]
    assert args[0] == "meeting"
    assert "T15:00:00" in args[1]


def test_schedule_meeting_without_time_asks(glayer, gsvc):
    handled, msg = glayer.handle("schedule a meeting with raj")
    assert handled and "when" in msg.lower()
    gsvc.add_event.assert_not_called()


def test_add_task(glayer, gsvc):
    handled, msg = glayer.handle("add a task to call mom")
    assert handled
    gsvc.add_task.assert_called_once()


def test_plain_chat_not_handled(glayer):
    for text in ("what is a black hole", "hi", "how are you"):
        handled, _ = glayer.handle(text)
        assert not handled


def test_focus_app_compound_utterance_declined():
    """Regression: 'switch to brave and resume' was parsed as focus_app with
    app='brave and resume' instead of being split into two intents."""
    from cognition.command_intent import classify_command

    # Compound request must be declined so the planner can split it
    assert classify_command("switch to brave and resume") is None
    assert classify_command("focus on chrome and pause") is None
    assert classify_command("go to spotify, then resume") is None

    # Single focus_app still works
    out = classify_command("switch to brave")
    assert out is not None
    assert out["intent"] == "focus_app"
    assert out["entities"]["app"] == "brave"


def test_focus_app_compound_planner_split():
    """The execution planner must split 'switch to brave and resume' into
    focus_app + media_control steps."""
    from cognition.execution_planner import plan_multi_step

    plan = plan_multi_step("switch to brave and resume")
    assert plan is not None
    assert len(plan.steps) == 2
    assert plan.steps[0].intent == "focus_app"
    assert plan.steps[0].entities["app"] == "brave"
    assert plan.steps[1].intent == "media_control"
    assert plan.steps[1].entities["action"] == "resume"
