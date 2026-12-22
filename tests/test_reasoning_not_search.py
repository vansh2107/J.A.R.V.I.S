"""Regression tests: conceptual/reasoning questions are answered by the AI
layer, never routed to live web search.

Motivating repro: "If I have unlimited Claude tokens, should I use Max effort
or UltraCode?" was classified by the AI router as
{type: query, intent_type: explanation, open_platforms: false, confidence: 100}
— and QueryAutomation.should_automate ignored intent_type/open_platforms, so
the turn went to SearchManager.answer_with_realtime (which can never verify a
hypothetical), spoke "Couldn't verify live data...", and even opened Stack
Overflow + YouTube tabs ('code' matches inside 'UltraCode').

Separation under test:
  - reasoning / comparison / opinion / concept questions -> AI chat answer
  - genuine current-information requests ("what's the news today") -> live search
  - direct execution (deterministic classify_command) -> unchanged
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

import config  # noqa: F401  (pin before cv2/pyscreeze can shadow it)
from execution.query_automation import QueryAutomation

REPRO = "If I have unlimited Claude tokens, should I use Max effort or UltraCode?"


def _query(intent_type=None, open_platforms=None, confidence=100, text="q"):
    """Build a router-shaped ai_data dict, mirroring intent_router_prompt output."""
    data = {
        "type": "query",
        "intent": "information_query",
        "confidence": confidence,
        "entities": {"query_text": text, "query_category": "general"},
    }
    if intent_type is not None:
        data["intent_type"] = intent_type
    if open_platforms is not None:
        data["open_platforms"] = open_platforms
    return data


# ── The exact live router output for the repro sentence ─────────────────────


def test_repro_sentence_does_not_automate():
    """The router's own answer (observed live) must gate the live path off."""
    router_output = {
        "type": "query",
        "intent": "information_query",
        "intent_type": "explanation",
        "open_platforms": False,
        "entities": {"query_text": REPRO, "query_category": "general"},
        "confidence": 100,
    }
    assert QueryAutomation.should_automate(router_output) is False


@pytest.mark.parametrize(
    "text",
    [
        REPRO,
        "which is better for reasoning, ultracode or max effort",
        "should i use max effort or ultracode",
        "is opus better than sonnet for coding",
    ],
)
def test_model_comparison_questions_do_not_automate(text):
    assert QueryAutomation.should_automate(_query("explanation", False, text=text)) is False


@pytest.mark.parametrize(
    "text",
    [
        "how does a transformer neural network work",
        "explain quantum computing",
        "what is a black hole",
        "why is the sky blue",
    ],
)
def test_technical_concept_explanations_do_not_automate(text):
    assert QueryAutomation.should_automate(_query("explanation", False, text=text)) is False


@pytest.mark.parametrize(
    "text",
    [
        "do you think remote work is better than office work",
        "is it worth learning rust in 2026",
        "what do you think about pair programming",
    ],
)
def test_opinion_questions_do_not_automate(text):
    assert QueryAutomation.should_automate(_query("explanation", False, text=text)) is False


@pytest.mark.parametrize(
    "text",
    [
        "and which of those is cheaper",
        "why is that",
        "can you elaborate on the second option",
    ],
)
def test_followup_questions_do_not_automate(text):
    # Follow-ups carry no recency keywords; they are conversational context.
    assert QueryAutomation.should_automate(_query("explanation", False, text=text)) is False


# ── Genuine current-information requests still take the live path ───────────


@pytest.mark.parametrize(
    "text",
    [
        "what's the news today",
        "who won the ipl final",
        "bitcoin price right now",
        "weather in mumbai today",
    ],
)
def test_realtime_queries_still_automate(text):
    assert QueryAutomation.should_automate(_query("real_time", True, text=text)) is True


def test_missing_intent_type_with_recency_keywords_still_automates():
    """Sloppy router output (no intent_type) must not downgrade a live query."""
    assert QueryAutomation.should_automate(_query(None, None, text="what's the news today")) is True


def test_missing_intent_type_for_reasoning_does_not_automate():
    assert QueryAutomation.should_automate(_query(None, None, text="which is better for reasoning")) is False


def test_stable_factual_inline_still_automates_without_open_platforms_flag():
    # No open_platforms signal: keep the platform path (existing behaviour).
    assert (
        QueryAutomation.should_automate(_query("factual", None, text="what is the capital of france")) is True
    )


def test_confidence_threshold_still_applies():
    assert (
        QueryAutomation.should_automate(_query("real_time", True, confidence=50, text="latest news")) is False
    )


def test_non_query_types_never_automate():
    assert QueryAutomation.should_automate({"type": "chat", "confidence": 100}) is False
    assert QueryAutomation.should_automate({"type": "command", "intent": "open_app"}) is False
    assert QueryAutomation.should_automate(None) is False


# ── End-to-end: the repro sentence is answered by the AI, not by search ──────


class _FakeJarvisEngine:
    """Minimal stand-in exposing only what handle_command touches on self."""

    def __init__(self, engine):
        self._engine = engine

    def __getattr__(self, name):
        return getattr(self._engine, name)


def _run_handle_command(command, router_output, chat_answer="AI reasoning answer"):
    """Drive jarvis.JarvisEngine.handle_command with the router output fixed
    and every user-visible / network boundary mocked. Returns observations."""
    import jarvis

    obs = {"spoken": [], "chat": [], "search": [], "automation": []}

    engine = jarvis.JarvisEngine.__new__(jarvis.JarvisEngine)
    engine.memory = MagicMock()
    for attr in ("_pending_task_delete", "_pending_automation", "_last_action_context"):
        try:
            getattr(engine, attr)
        except AttributeError:
            setattr(engine, attr, None)

    routine = MagicMock()
    routine.handle_cli_command.return_value = False
    engine.routine_engine = routine

    def fake_say(text, *a, **k):
        obs["spoken"].append(text)

    def fake_chat(cmd, ctx=None):
        obs["chat"].append(cmd)
        return chat_answer

    def fake_realtime(q):
        obs["search"].append(q)
        return ""

    def fake_exec(ai_data, memory=None):
        obs["automation"].append(ai_data)

    with (
        patch.object(jarvis, "jarvis_say", fake_say),
        patch.object(jarvis, "speak", lambda *a, **k: None),
        patch.object(jarvis.ChatManager, "generate_ai_response", staticmethod(fake_chat)),
        patch.object(jarvis.SearchManager, "answer_with_realtime", staticmethod(fake_realtime)),
        patch.object(QueryAutomation, "execute_automation", staticmethod(fake_exec)),
        patch.object(jarvis.IntentRouter, "route", staticmethod(lambda t, context=None: router_output)),
    ):
        engine.handle_command(command)
    return obs


def test_e2e_repro_sentence_answered_by_ai_not_search():
    router_output = {
        "type": "query",
        "intent": "information_query",
        "intent_type": "explanation",
        "open_platforms": False,
        "entities": {"query_text": REPRO, "query_category": "general"},
        "confidence": 100,
    }
    obs = _run_handle_command(REPRO, router_output)
    assert obs["search"] == [], "live search must not run for a reasoning question"
    assert obs["automation"] == [], "platform opening must not run"
    assert obs["chat"] == [REPRO], "the AI layer must answer"
    assert all("verify live data" not in s for s in obs["spoken"])
    assert all("Let me get that for you" not in s for s in obs["spoken"])


def test_e2e_realtime_query_still_goes_through_search_path():
    router_output = {
        "type": "query",
        "intent": "information_query",
        "intent_type": "real_time",
        "open_platforms": True,
        "entities": {"query_text": "what's the news today", "query_category": "news"},
        "confidence": 95,
    }
    obs = _run_handle_command("what's the news today", router_output)
    assert obs["search"] == ["what's the news today"]
    assert obs["chat"] == [], "a live-data query must not be answered by plain chat"


# ── Prompt registry: the router is told reasoning questions are chat ─────────


def test_intent_prompt_separates_reasoning_from_live_queries():
    import json
    from pathlib import Path

    prompts = json.loads(
        (Path(__file__).resolve().parent.parent / "config" / "prompts" / "prompts.json").read_text(
            encoding="utf-8"
        )
    )
    template = prompts["intent_router_prompt"]["user_template"]
    # open_platforms is gated to real_time only.
    assert 'open_platforms MUST be false unless intent_type is "real_time"' in template
    # Reasoning/comparison questions are explicitly chat, not queries.
    assert "REASONING RULE" in template
    assert '"type": "chat"' in template
    # The black-hole example must no longer demand browser platforms.
    assert '"intent_type": "explanation", "open_platforms": false' in template
    # Existing assertions (test_whatsapp_routing) must keep passing.
    assert '"send_message"' in template
    assert "NEVER" in template and "system_action" in template
    assert "contact" in template and "message" in template
