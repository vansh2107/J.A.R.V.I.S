"""
friday/protocol.py — Shared JSON message schema for FRIDAY.

Every message exchanged between the desktop server and the Android app
follows this schema.  Both sides import this module to build / parse frames.

Message envelope
────────────────
{
    "type":       str,          # message type (see MessageType)
    "id":         str,          # UUID — used to correlate ACKs
    "timestamp":  float,        # unix epoch (seconds)
    "payload":    dict | null   # type-specific data
}

Payload shapes are documented per MessageType below.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


# ── Message types ─────────────────────────────────────────────────────────────

class MessageType(str, Enum):
    # ── Handshake ──────────────────────────────────────────────────────────────
    HELLO       = "hello"        # client → server  (first message after connect)
    WELCOME     = "welcome"      # server → client  (handshake accepted)
    REJECT      = "reject"       # server → client  (auth failed / version mismatch)

    # ── Heartbeat ─────────────────────────────────────────────────────────────
    PING        = "ping"         # server → client
    PONG        = "pong"         # client → server

    # ── Commands ──────────────────────────────────────────────────────────────
    COMMAND     = "command"      # server → client  (execute an action on phone)
    ACK         = "ack"          # client → server  (command received)
    RESULT      = "result"       # client → server  (command completed / failed)

    # ── Device info ───────────────────────────────────────────────────────────
    DEVICE_INFO  = "device_info"   # client → server  (device metadata)
    STATUS       = "status"        # client → server  (battery, connectivity, etc.)
    NOTIFICATION = "notification"  # client → server  (phone notification event)

    # ── Errors ────────────────────────────────────────────────────────────────
    ERROR        = "error"         # bidirectional


# ── Result status ─────────────────────────────────────────────────────────────

class ResultStatus(str, Enum):
    OK      = "ok"
    FAILED  = "failed"
    TIMEOUT = "timeout"
    DENIED  = "denied"          # permission not granted on device


# ── Message dataclass ─────────────────────────────────────────────────────────

@dataclass
class Message:
    type:      MessageType
    payload:   dict[str, Any] = field(default_factory=dict)
    id:        str             = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float           = field(default_factory=time.time)

    # ── Serialisation ─────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        d = asdict(self)
        d["type"] = self.type.value
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        return cls(
            type      = MessageType(data["type"]),
            payload   = data.get("payload") or {},
            id        = data.get("id", str(uuid.uuid4())),
            timestamp = data.get("timestamp", time.time()),
        )


# ── Factory helpers ───────────────────────────────────────────────────────────

def make_welcome(reconnect_delay: float, heartbeat_interval: float) -> Message:
    return Message(
        type    = MessageType.WELCOME,
        payload = {
            "reconnect_delay":    reconnect_delay,
            "heartbeat_interval": heartbeat_interval,
            "server":             "FRIDAY/1.0",
        },
    )


def make_reject(reason: str) -> Message:
    return Message(
        type    = MessageType.REJECT,
        payload = {"reason": reason},
    )


def make_ping() -> Message:
    return Message(type=MessageType.PING)


def make_command(action: str, params: dict[str, Any], command_id: str | None = None) -> Message:
    msg = Message(
        type    = MessageType.COMMAND,
        payload = {"action": action, "params": params},
    )
    if command_id:
        msg.id = command_id
    return msg


def make_error(reason: str, ref_id: str | None = None) -> Message:
    return Message(
        type    = MessageType.ERROR,
        payload = {"reason": reason, "ref_id": ref_id},
    )
