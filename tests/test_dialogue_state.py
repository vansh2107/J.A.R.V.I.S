"""Tests for the dialogue state manager.

The manager carries conversation state across turns: which entities were
mentioned, what the last response was, and the stack of suspended tasks.
Those are exactly the things that break quietly, so the history bound, the
entity carry-forward, and the task stack are each pinned down here.
"""

from __future__ import annotations

import threading

import pytest

from core.dialogue_state import DialogueStateManager


@pytest.fixture()
def manager() -> DialogueStateManager:
    """A fresh manager for each test, with no shared global state."""
    return DialogueStateManager(max_history=3)


def test_add_turn_records_the_turn(manager: DialogueStateManager) -> None:
    """A recorded turn keeps the input, intent, and entities."""
    manager.add_turn("open spotify", intent="media_open", entities={"app": "spotify"})
    assert len(manager.history) == 1
    turn = manager.history[0]
    assert turn.user_input == "open spotify"
    assert turn.intent == "media_open"
    assert turn.entities == {"app": "spotify"}


def test_history_is_bounded(manager: DialogueStateManager) -> None:
    """History never grows past the configured maximum."""
    for index in range(10):
        manager.add_turn(f"turn {index}")
    assert len(manager.history) == manager.max_history


def test_oldest_turn_is_dropped_first(manager: DialogueStateManager) -> None:
    """When history overflows, the oldest turn is the one that goes."""
    for index in range(5):
        manager.add_turn(f"turn {index}")
    assert manager.history[0].user_input == "turn 2"
    assert manager.history[-1].user_input == "turn 4"


def test_update_last_response_targets_the_newest_turn(manager: DialogueStateManager) -> None:
    """A response must attach to the most recent turn."""
    manager.add_turn("first")
    manager.add_turn("second")
    manager.update_last_response("reply to second")
    assert manager.history[0].system_response is None
    assert manager.history[1].system_response == "reply to second"


def test_update_last_response_with_no_history_is_harmless(
    manager: DialogueStateManager,
) -> None:
    """Responding before any turn must not raise."""
    manager.update_last_response("premature")
    assert manager.history == []


@pytest.mark.parametrize(
    ("entity_key", "slot"),
    [
        ("app", "last_app"),
        ("file", "last_file"),
        ("contact", "last_contact"),
        ("workflow", "last_workflow"),
        ("media", "last_media"),
    ],
)
def test_entities_are_remembered_per_slot(manager: DialogueStateManager, entity_key: str, slot: str) -> None:
    """Each entity kind updates its own remembered slot."""
    manager.add_turn("something", entities={entity_key: "value"})
    assert manager.resolved_entities[slot] == "value"


def test_remembered_entity_survives_a_later_empty_turn(
    manager: DialogueStateManager,
) -> None:
    """A turn with no entities must not wipe what came before."""
    manager.add_turn("open spotify", entities={"app": "spotify"})
    manager.add_turn("yes")
    assert manager.resolved_entities["last_app"] == "spotify"


def test_push_task_marks_the_previous_one_paused(
    manager: DialogueStateManager,
) -> None:
    """Starting a new task suspends the one it interrupts."""
    manager.push_task("first", {})
    manager.push_task("second", {})
    assert manager.active_tasks[0].status == "paused"
    assert manager.active_tasks[1].status == "active"


def test_pop_task_resumes_the_previous_one(manager: DialogueStateManager) -> None:
    """Finishing a task reactivates the one beneath it."""
    manager.push_task("first", {})
    manager.push_task("second", {})
    manager.pop_task()
    assert len(manager.active_tasks) == 1
    assert manager.active_tasks[0].status == "active"


def test_pop_task_with_no_tasks_is_harmless(manager: DialogueStateManager) -> None:
    """Popping an empty stack must not raise."""
    manager.pop_task()
    assert manager.active_tasks == []


def test_get_active_task_returns_none_when_empty(
    manager: DialogueStateManager,
) -> None:
    """With no tasks there is no active task."""
    assert manager.get_active_task() is None


def test_get_active_task_returns_the_top_of_the_stack(
    manager: DialogueStateManager,
) -> None:
    """The newest task is the active one."""
    manager.push_task("first", {"x": 1})
    manager.push_task("second", {"x": 2})
    active = manager.get_active_task()
    assert active is not None
    assert active.intent == "second"


def test_dialogue_context_summarises_state(manager: DialogueStateManager) -> None:
    """The AI-facing context carries history, entities, and stack depth."""
    manager.add_turn("hello", intent="greeting")
    manager.update_last_response("hi there")
    manager.push_task("work", {})
    context = manager.get_dialogue_context()
    assert context["history"][0]["user"] == "hello"
    assert context["history"][0]["jarvis"] == "hi there"
    assert context["task_stack_depth"] == 1
    assert context["active_task"] is not None


def test_clear_resets_everything(manager: DialogueStateManager) -> None:
    """Clearing returns the manager to its initial state."""
    manager.add_turn("hello", entities={"app": "spotify"})
    manager.push_task("work", {})
    manager.clear()
    assert manager.history == []
    assert manager.active_tasks == []
    assert all(value is None for value in manager.resolved_entities.values())


def test_concurrent_turns_do_not_lose_history() -> None:
    """The manager is documented as thread-safe; hold it to that."""
    manager = DialogueStateManager(max_history=1000)
    barrier = threading.Barrier(8)

    def worker(index: int) -> None:
        barrier.wait()
        for step in range(20):
            manager.add_turn(f"worker {index} step {step}")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(manager.history) == 160
