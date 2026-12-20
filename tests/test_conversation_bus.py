"""Tests for the conversation bus (core/conversation_bus.py).

The bus is the channel that carries ONLY the conversation (user inputs +
JARVIS replies) from the CLI to the web dashboard — never system logs or
VERONICA noise. These tests verify publish/subscribe, replay, thread-safety,
and that a broken subscriber can't break the producer.
"""

from __future__ import annotations

import asyncio
import threading

from core.conversation_bus import ConversationBus


def test_publish_user_and_jarvis_shape():
    bus = ConversationBus()
    bus.publish_user("open chrome")
    bus.publish_jarvis("Opening chrome, Boss.")
    turns = bus.recent()
    assert turns[0] == {"role": "user", "text": "open chrome", "ts": turns[0]["ts"]}
    assert turns[1]["role"] == "jarvis"
    assert turns[1]["text"] == "Opening chrome, Boss."
    assert turns[0]["ts"] <= turns[1]["ts"]


def test_subscriber_receives_every_turn():
    bus = ConversationBus()
    seen = []
    bus.subscribe(seen.append)
    bus.publish_user("a")
    bus.publish_jarvis("b")
    bus.publish_user("c")
    assert [t["text"] for t in seen] == ["a", "b", "c"]


def test_replay_returns_last_n_oldest_first():
    bus = ConversationBus(max_history=100)
    for i in range(10):
        bus.publish_user(f"msg{i}")
    recent = bus.recent(3)
    assert [t["text"] for t in recent] == ["msg7", "msg8", "msg9"]


def test_history_is_bounded():
    bus = ConversationBus(max_history=5)
    for i in range(20):
        bus.publish_user(f"m{i}")
    assert len(bus.recent()) == 5
    assert bus.recent()[-1]["text"] == "m19"


def test_unsubscribe_stops_delivery():
    bus = ConversationBus()
    seen = []
    bus.subscribe(seen.append)
    bus.publish_user("first")
    bus.unsubscribe(seen.append)  # same function object
    bus.publish_user("second")
    # only the first turn reached the (now-removed) subscriber
    assert [t["text"] for t in seen] == ["first"]


def test_broken_subscriber_does_not_break_producer():
    bus = ConversationBus()
    good = []

    def bad(turn):
        raise RuntimeError("dashboard blew up")

    bus.subscribe(bad)
    bus.subscribe(good.append)
    # Should not raise even though `bad` throws.
    bus.publish_user("hello")
    assert [t["text"] for t in good] == ["hello"]


def test_concurrent_publish_is_safe():
    bus = ConversationBus(max_history=1000)
    errors = []

    def worker(prefix):
        try:
            for i in range(200):
                bus.publish_user(f"{prefix}{i}")
        except Exception as e:  # pragma: no cover - would indicate a real bug
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(f"t{n}",)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    # recent() defaults to the last 50; pass 0 for the full bounded buffer.
    assert len(bus.recent(0)) == 800  # 4 * 200, within max_history=1000


def test_singleton_exists():
    from core.conversation_bus import conversation_bus
    assert isinstance(conversation_bus, ConversationBus)


def test_dashboard_typed_input_is_echoed_to_conversation():
    """Regression: dashboard HTTP input must appear even though it never
    passes through the CLI input publisher."""
    import time
    from dashboard.manager import DashboardManager
    from core import conversation_bus as cb_module

    original = cb_module.conversation_bus
    bus = ConversationBus(max_history=10)
    cb_module.conversation_bus = bus
    manager = DashboardManager()
    manager._jarvis_engine = type("Engine", (), {"handle_command": lambda self, text: None})()
    # Keep the real router but do not include another router in the test app.
    route = next(
        route for route in manager.router.routes
        if getattr(route, "path", "") == "/dashboard/chat/send"
    )
    endpoint = route.endpoint
    try:
        message = type("Message", (), {"text": "search crex"})()
        asyncio.run(endpoint(message))
        # The HTTP handler starts execution on a worker; publishing user input
        # happens synchronously before that thread starts.
        assert any(t["role"] == "user" and t["text"] == "search crex"
                   for t in bus.recent())
    finally:
        cb_module.conversation_bus = original