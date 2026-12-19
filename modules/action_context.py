"""
modules/action_context.py — JARVIS Structured Action Context Memory

Replaces scattered _pending_* variables with a single, typed, expiry-aware
action memory that all parts of JARVIS read from and write to.

Architecture:
  ActionType          — enum of all supported action categories
  PendingAction       — structured record of one actionable item
  ActionContextManager— singleton store + resolver
  ReferenceResolver   — maps vague pronouns/phrases to concrete actions

Usage:
  from modules.action_context import action_ctx, ActionType

  # Store a pending WhatsApp reply
  action_ctx.set_pending(PendingAction(
      type=ActionType.WHATSAPP_REPLY,
      target="Jilay Sg",
      payload={"message": "Etlu thi khabar padi che"},
      source="whatsapp_intelligence",
  ))

  # In handle_command — check BEFORE AI routing
  resolved = action_ctx.resolve(cmd_lower)
  if resolved:
      resolved.execute()
      action_ctx.clear_pending()
      return
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Tuple


# ── Action Types ──────────────────────────────────────────────────────────────

class ActionType(Enum):
    WHATSAPP_REPLY        = auto()
    APP_LAUNCH            = auto()
    FILE_OPEN             = auto()
    MEDIA_PLAY            = auto()
    MEDIA_CONTROL         = auto()
    SEARCH_QUERY          = auto()
    TASK_CONFIRMATION     = auto()
    AUTOMATION_CONFIRM    = auto()
    BROWSER_TARGET        = auto()
    CALL_REQUEST          = auto()
    DOWNLOAD_ACTION       = auto()
    GENERIC               = auto()


# ── Expiry times per action type (seconds) ────────────────────────────────────

_EXPIRY: Dict[ActionType, float] = {
    ActionType.WHATSAPP_REPLY:     120.0,   # 2 min — reply window
    ActionType.APP_LAUNCH:         300.0,   # 5 min
    ActionType.FILE_OPEN:          300.0,
    ActionType.MEDIA_PLAY:         600.0,   # 10 min — song context lasts longer
    ActionType.MEDIA_CONTROL:       60.0,
    ActionType.SEARCH_QUERY:       180.0,
    ActionType.TASK_CONFIRMATION:  120.0,
    ActionType.AUTOMATION_CONFIRM: 120.0,
    ActionType.BROWSER_TARGET:     300.0,
    ActionType.CALL_REQUEST:        60.0,
    ActionType.DOWNLOAD_ACTION:    300.0,
    ActionType.GENERIC:            120.0,
}


# ── Pending Action ────────────────────────────────────────────────────────────

@dataclass
class PendingAction:
    """
    A structured, executable action waiting for user confirmation or follow-up.

    Fields:
      type        — ActionType enum value
      target      — primary target (contact name, app name, file path, URL, …)
      payload     — arbitrary extra data (message text, song name, query, …)
      source      — which subsystem created this (e.g. "whatsapp_intelligence")
      description — human-readable summary shown in logs / debug
      execute_fn  — optional callable(action) → (success, feedback_str)
      timestamp   — creation time (auto-set)
      confidence  — how confident we are this is the right action (0-1)
    """
    type:        ActionType
    target:      str                          = ""
    payload:     Dict[str, Any]               = field(default_factory=dict)
    source:      str                          = "unknown"
    description: str                          = ""
    execute_fn:  Optional[Callable[["PendingAction"], Tuple[bool, str]]] = field(
        default=None, repr=False
    )
    cancel_fn:   Optional[Callable[["PendingAction"], Tuple[bool, str]]] = field(
        default=None, repr=False
    )
    timestamp:   float                        = field(default_factory=time.time)
    confidence:  float                        = 0.95

    def is_expired(self) -> bool:
        ttl = _EXPIRY.get(self.type, 120.0)
        return (time.time() - self.timestamp) > ttl

    def age_seconds(self) -> float:
        return time.time() - self.timestamp

    def execute(self) -> Tuple[bool, str]:
        """Execute this action via its registered execute_fn."""
        if self.execute_fn is None:
            return False, "No executor registered for this action."
        try:
            return self.execute_fn(self)
        except Exception as exc:
            logging.error(f"PendingAction.execute [{self.type.name}]: {exc}")
            return False, str(exc)

    def summary(self) -> str:
        """Short human-readable description for logging."""
        if self.description:
            return self.description
        parts = [self.type.name]
        if self.target:
            parts.append(f"→ {self.target}")
        return " ".join(parts)


# ── Active Session Context ────────────────────────────────────────────────────

@dataclass
class SessionContext:
    """
    Snapshot of the current operational session state.
    Updated by various subsystems as they run.
    """
    active_app:       str = ""
    active_chat:      str = ""    # last WhatsApp/Telegram contact
    active_media:     str = ""    # last song/video title
    active_media_url: str = ""
    active_browser_tab: str = ""
    last_opened_file: str = ""
    last_opened_url:  str = ""
    last_search_query: str = ""
    last_sender:      str = ""    # last person who messaged us
    current_task:     str = ""
    last_command:     str = ""


# ── Reference Resolver ────────────────────────────────────────────────────────

class ReferenceResolver:
    """
    Maps vague pronoun/follow-up phrases to concrete pending actions
    or session context entries.

    Priority:
      1. Pending actionable confirmation (highest confidence)
      2. Active media / app / file context
      3. Recent entities from session context
    """

    # Phrases that mean "execute the pending action"
    # NOTE: Only use SPECIFIC phrases here — bare "yes"/"no" would intercept
    # normal conversation whenever any pending action exists.
    CONFIRM_PHRASES = frozenset({
        "send it", "send this", "send that",
        "do it", "go ahead", "proceed",
        "ok do it", "okay do it",
        "send reply", "yes send", "confirm send", "send now",
        "yes confirm", "confirm it", "execute it",
    })

    # Phrases that mean "cancel the pending action"
    CANCEL_PHRASES = frozenset({
        "don't send", "dont send", "discard",
        "no don't send", "cancel reply", "never mind",
        "forget it", "abort", "cancel it", "cancel that",
    })

    # Confirmation phrases that ONLY apply when a pending action exists
    # (checked separately with a pending-action guard)
    CONFIRM_WITH_PENDING = frozenset({
        "yes", "yeah", "yep", "sure", "confirm", "ok", "okay",
    })

    # Cancel phrases that ONLY apply when a pending action exists
    CANCEL_WITH_PENDING = frozenset({
        "no", "nope", "cancel", "stop", "don't", "dont",
    })

    # Phrases that mean "play the last media"
    PLAY_IT_PHRASES = frozenset({
        "play it", "play that", "play this", "play again",
        "play the song", "play the video", "resume that",
    })

    # Phrases that mean "open the last thing"
    OPEN_IT_PHRASES = frozenset({
        "open it", "open that", "open this", "open again",
        "launch it", "start it", "reopen it",
    })

    # Phrases that mean "close the current thing"
    CLOSE_IT_PHRASES = frozenset({
        "close it", "close this", "close that", "close the app",
        "shut it", "exit it",
    })

    # Phrases that mean "reply to the last sender"
    REPLY_IT_PHRASES = frozenset({
        "reply to him", "reply to her", "reply to them",
        "reply back", "reply to it",
    })

    @classmethod
    def classify(
        cls,
        cmd: str,
        pending: Optional[PendingAction],
        ctx: SessionContext,
    ) -> Tuple[str, float]:
        """
        Classify a command into a resolution category.

        Returns:
          (category, confidence)
          category: "confirm" | "cancel" | "play_it" | "open_it" |
                    "close_it" | "reply_it" | "none"
        """
        from utilities.confirm_phrases import normalize as _norm
        c = _norm(cmd)

        # ── Confirm / cancel pending action ───────────────────────────────────
        if pending and not pending.is_expired():
            # Unambiguous confirm phrases — always match
            if c in cls.CONFIRM_PHRASES:
                return "confirm", 0.98
            # Unambiguous cancel phrases — always match
            if c in cls.CANCEL_PHRASES:
                return "cancel", 0.98
            # Ambiguous short phrases — only match when pending action exists
            # AND the command is EXACTLY the phrase (not a prefix of something longer)
            if c in cls.CONFIRM_WITH_PENDING:
                return "confirm", 0.92
            if c in cls.CANCEL_WITH_PENDING:
                return "cancel", 0.92
            # Canonical affirmative/negative vocabulary (utilities.confirm_phrases)
            # — covers punctuation/spacing variants and synonyms the local sets
            # above don't list ('yup', 'alright', 'for sure', 'Yes.', ...).
            from utilities.confirm_phrases import is_affirmative, is_negative
            if is_affirmative(c):
                return "confirm", 0.95
            if is_negative(c):
                return "cancel", 0.95

        # ── Play it ───────────────────────────────────────────────────────────
        if c in cls.PLAY_IT_PHRASES:
            return "play_it", 0.95

        # ── Open it ───────────────────────────────────────────────────────────
        if c in cls.OPEN_IT_PHRASES:
            return "open_it", 0.95

        # ── Close it ──────────────────────────────────────────────────────────
        if c in cls.CLOSE_IT_PHRASES:
            return "close_it", 0.95

        # ── Reply to him/her ──────────────────────────────────────────────────
        if c in cls.REPLY_IT_PHRASES:
            return "reply_it", 0.90

        return "none", 0.0


# ── Action Context Manager ────────────────────────────────────────────────────

class ActionContextManager:
    """
    Central store for all pending actions and session context.

    Thread-safe. All subsystems write here; handle_command reads here
    BEFORE routing to the AI.
    """

    def __init__(self):
        self._pending:  Optional[PendingAction] = None
        self._ctx:      SessionContext          = SessionContext()
        self._history:  List[PendingAction]     = []   # last 20 completed/expired
        self._lock      = threading.Lock()
        self._resolver  = ReferenceResolver()

    # ── Pending action API ────────────────────────────────────────────────────

    def set_pending(self, action: PendingAction) -> None:
        """
        Store a new pending action.

        Priority rules:
          - If no existing pending action → always store.
          - If existing action is expired → replace it.
          - If incoming action has HIGHER priority (lower enum value) → replace.
          - If incoming action has SAME or LOWER priority → replace anyway
            (newer context wins for same-priority actions).
          - Exception: if existing action is WHATSAPP_REPLY awaiting confirmation,
            keep it unless the new action is also WHATSAPP_REPLY or higher priority.
        """
        with self._lock:
            old = self._pending
            if old is not None and not old.is_expired():
                # Incoming has lower priority (higher enum value) than existing
                # AND existing is a high-priority confirmation — keep existing
                if (old.type.value < action.type.value and
                        old.type in (ActionType.WHATSAPP_REPLY,
                                     ActionType.TASK_CONFIRMATION,
                                     ActionType.AUTOMATION_CONFIRM)):
                    logging.debug(
                        f"ActionCtx: keeping existing {old.type.name} "
                        f"(priority {old.type.value}) over incoming "
                        f"{action.type.name} (priority {action.type.value})"
                    )
                    return
                # Archive the old one
                self._history.append(old)
                if len(self._history) > 20:
                    self._history = self._history[-20:]
            self._pending = action
            logging.debug(f"ActionCtx: set_pending → {action.summary()}")

    def get_pending(self) -> Optional[PendingAction]:
        """Return the current pending action if not expired, else None."""
        with self._lock:
            if self._pending is None:
                return None
            if self._pending.is_expired():
                logging.debug(
                    f"ActionCtx: pending {self._pending.type.name} expired "
                    f"({self._pending.age_seconds():.0f}s old)"
                )
                self._history.append(self._pending)
                self._pending = None
            return self._pending

    def clear_pending(self) -> None:
        """Clear the pending action (after execution or cancellation)."""
        with self._lock:
            if self._pending:
                self._history.append(self._pending)
                if len(self._history) > 20:
                    self._history = self._history[-20:]
            self._pending = None

    def has_pending(self, action_type: Optional[ActionType] = None) -> bool:
        """Return True if there is a live (non-expired) pending action."""
        p = self.get_pending()
        if p is None:
            return False
        if action_type is not None:
            return p.type == action_type
        return True

    # ── Session context API ───────────────────────────────────────────────────

    def update_ctx(self, **kwargs) -> None:
        """Update one or more fields of the session context."""
        with self._lock:
            for k, v in kwargs.items():
                if hasattr(self._ctx, k):
                    setattr(self._ctx, k, v)
                else:
                    logging.warning(f"ActionCtx.update_ctx: unknown field '{k}'")

    def get_ctx(self) -> SessionContext:
        with self._lock:
            return self._ctx

    # ── Resolution ────────────────────────────────────────────────────────────

    def resolve(self, cmd: str) -> Optional[Tuple[str, PendingAction, float]]:
        """
        Try to resolve a vague command against pending actions and session context.

        Returns:
          (category, action, confidence)  if resolved
          None                            if not a follow-up command

        category: "confirm" | "cancel" | "play_it" | "open_it" |
                  "close_it" | "reply_it"
        """
        pending = self.get_pending()
        ctx     = self.get_ctx()

        category, confidence = self._resolver.classify(cmd, pending, ctx)

        if category == "none":
            return None

        # For confirm/cancel we need a pending action
        if category in ("confirm", "cancel"):
            if pending is None:
                return None
            return category, pending, confidence

        # For play_it / open_it / close_it / reply_it we synthesise a
        # virtual PendingAction from session context so the caller can
        # execute it uniformly.
        if category == "play_it":
            if ctx.active_media or ctx.active_media_url:
                synthetic = PendingAction(
                    type=ActionType.MEDIA_PLAY,
                    target=ctx.active_media,
                    payload={"url": ctx.active_media_url},
                    source="session_context",
                    description=f"Play {ctx.active_media}",
                )
                return category, synthetic, confidence
            return None

        if category == "open_it":
            # Prefer last opened URL, then file, then app
            if ctx.last_opened_url:
                synthetic = PendingAction(
                    type=ActionType.BROWSER_TARGET,
                    target=ctx.last_opened_url,
                    payload={"url": ctx.last_opened_url},
                    source="session_context",
                    description=f"Open {ctx.last_opened_url}",
                )
                return category, synthetic, confidence
            if ctx.last_opened_file:
                synthetic = PendingAction(
                    type=ActionType.FILE_OPEN,
                    target=ctx.last_opened_file,
                    source="session_context",
                    description=f"Open {ctx.last_opened_file}",
                )
                return category, synthetic, confidence
            if ctx.active_app:
                synthetic = PendingAction(
                    type=ActionType.APP_LAUNCH,
                    target=ctx.active_app,
                    source="session_context",
                    description=f"Open {ctx.active_app}",
                )
                return category, synthetic, confidence
            return None

        if category == "close_it":
            target = ctx.active_app or ""
            synthetic = PendingAction(
                type=ActionType.APP_LAUNCH,   # reuse; executor handles close
                target=target,
                source="session_context",
                description=f"Close {target or 'current app'}",
            )
            return category, synthetic, confidence

        if category == "reply_it":
            sender = ctx.last_sender or ctx.active_chat
            if sender:
                synthetic = PendingAction(
                    type=ActionType.WHATSAPP_REPLY,
                    target=sender,
                    source="session_context",
                    description=f"Reply to {sender}",
                )
                return category, synthetic, confidence
            return None

        return None

    # ── Debug ─────────────────────────────────────────────────────────────────

    def status(self) -> Dict[str, Any]:
        pending = self.get_pending()
        ctx     = self.get_ctx()
        return {
            "pending": {
                "type":        pending.type.name if pending else None,
                "target":      pending.target    if pending else None,
                "age_seconds": round(pending.age_seconds(), 1) if pending else None,
                "confidence":  pending.confidence if pending else None,
            },
            "context": {
                "active_app":    ctx.active_app,
                "active_chat":   ctx.active_chat,
                "active_media":  ctx.active_media,
                "last_sender":   ctx.last_sender,
                "last_opened_url": ctx.last_opened_url,
            },
            "history_count": len(self._history),
        }


# ── Module-level singleton ────────────────────────────────────────────────────

action_ctx = ActionContextManager()
