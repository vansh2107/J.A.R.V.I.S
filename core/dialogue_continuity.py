"""
core/dialogue_continuity.py — J.A.R.V.I.S Dialogue Continuity & Active State Engine
─────────────────────────────────────────────────────────────────────────────
Manages conversational state, pending cognitive proposals, follow-up intents,
short reply interpretations, and multi-turn branch resolution.

Integrates with both J.A.R.V.I.S action_ctx and VERONICA's event bus.
"""

from __future__ import annotations

import json
import logging
import os
import random
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("jarvis.continuity")

class DialogueState(Enum):
    IDLE = auto()
    PROPOSED = auto()      # Proposal waiting for yes/no confirmation
    AWAITING_INPUT = auto()# Expecting general follow-up input
    ACTIVE_TOPIC = auto()  # In a focused multi-turn discussion

@dataclass
class ConversationProposal:
    """
    A specific conversational suggestion/initiative made by JARVIS or VERONICA.
    """
    id: str
    text: str
    intent: str
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    ttl: float = 120.0  # Proposal expires in 2 minutes
    
    # Callback executes if accepted
    on_accept: Optional[Callable[[ConversationProposal], Tuple[bool, str]]] = None
    # Callback executes if rejected / declined
    on_reject: Optional[Callable[[ConversationProposal], Tuple[bool, str]]] = None

    def is_expired(self) -> bool:
        return (time.time() - self.timestamp) > self.ttl

@dataclass
class ConversationTurn:
    speaker: str  # "user" or "jarvis"
    text: str
    intent: Optional[str] = None
    timestamp: float = field(default_factory=time.time)

class DialogueContinuityEngine:
    """
    State machine that tracks conversational context, short-reply references,
    and proposal branches.
    """

    def __init__(self, persistence_path: str = "logs/continuity_state.json"):
        self.path = persistence_path
        self.state = DialogueState.IDLE
        self.current_topic: Optional[str] = None
        self.active_proposal: Optional[ConversationProposal] = None
        # Open-ended question JARVIS last asked (e.g. a proactive check-in).
        # Unlike a proposal it promises no action: a short reply to it should be
        # answered conversationally, not treated as a dangling "yes".
        self.awaiting_input: Optional[str] = None
        self._awaiting_since: float = 0.0
        # Aligned with timeout_threshold (5 min): a reply given a minute or two
        # after the question is still an answer to it. Kept short enough that a
        # stale question from a previous session can never claim a later "yes".
        self._awaiting_ttl: float = 300.0

        # Sliding history window (30 entries = 15 user+assistant turns so short
        # commands between questions do not evict active conversation context).
        self.history: List[ConversationTurn] = []
        self.max_history = 30
        self.context_metadata: Dict[str, Any] = {}
        self.last_interaction_time: float = time.time()
        self.timeout_threshold: float = 300.0  # Context decays after 5 minutes
        
        self._lock = threading.Lock()
        self._load_state()

    def record_turn(self, speaker: str, text: str, intent: Optional[str] = None) -> None:
        """
        Record a conversational turn and update the interaction timestamp.
        """
        with self._lock:
            turn = ConversationTurn(speaker=speaker, text=text, intent=intent)
            self.history.append(turn)
            if len(self.history) > self.max_history:
                self.history.pop(0)
            self.last_interaction_time = time.time()
            self._save_state()

    def set_proposal(self, proposal: ConversationProposal) -> None:
        """
        Register an active conversational proposal.
        """
        with self._lock:
            self.active_proposal = proposal
            self.state = DialogueState.PROPOSED
            self.last_interaction_time = time.time()
            log.debug(f"DialogueContinuity: Set active proposal -> {proposal.text}")
            self._save_state()

    def set_awaiting_input(self, question: str, ttl: float = 300.0) -> None:
        """Remember that JARVIS just asked an open-ended question (a proactive
        check-in, not an action proposal), so a short reply like "yes" is
        answered as conversation instead of hitting the dangling-yes guard."""
        with self._lock:
            self.awaiting_input = (question or "").strip() or None
            self._awaiting_since = time.time()
            self._awaiting_ttl = ttl
            if self.state == DialogueState.IDLE:
                self.state = DialogueState.AWAITING_INPUT
            self._save_state()

    def clear_awaiting_input(self) -> None:
        with self._lock:
            if self.awaiting_input is not None:
                self.awaiting_input = None
                if self.state == DialogueState.AWAITING_INPUT:
                    self.state = DialogueState.IDLE
                self._save_state()

    def record_assistant_turn(self, text: str, kind: str = "chat") -> None:
        """Record an assistant-initiated utterance (proactive line, check-in)
        in the conversation history. Without this the history contains only
        user turns, so a follow-up like "you" after "What are we tackling
        next?" has no assistant message to resolve against."""
        with self._lock:
            turn = ConversationTurn(speaker="jarvis", text=text, intent=kind)
            self.history.append(turn)
            if len(self.history) > self.max_history:
                self.history.pop(0)
            self.last_interaction_time = time.time()
            self._save_state()

    def recent_history(self, limit: int = 10) -> List[Tuple[str, str]]:
        """Recent turns as (speaker, text) pairs, oldest first."""
        with self._lock:
            return [(t.speaker, t.text) for t in self.history[-limit:]]

    def take_awaiting_reply(self, text: str) -> Optional[str]:
        """If an open question is pending and `text` is a short reply to it,
        consume the pending question and return a conversational response.
        Returns None when nothing is pending or the input is a new command."""
        from utilities.confirm_phrases import (
            normalize as _norm, is_affirmative, is_negative, is_soft_ack,
        )
        with self._lock:
            question = self.awaiting_input
            if not question:
                return None
            ttl = getattr(self, "_awaiting_ttl", 300.0)
            # >= so a zero (or already-elapsed) ttl expires immediately, even
            # when both timestamps fall in the same clock tick.
            if (time.time() - self._awaiting_since) >= ttl:
                self.awaiting_input = None
                if self.state == DialogueState.AWAITING_INPUT:
                    self.state = DialogueState.IDLE
                self._save_state()
                return None
            clean = _norm(text)
            if is_affirmative(clean):
                reply = "Glad to hear it, Boss. What are we tackling next?"
            elif is_negative(clean):
                reply = "Understood, Boss. What would you like me to look at?"
            elif clean in ("maybe", "perhaps", "not sure", "possibly"):
                reply = "No rush, Boss. I'm here when you decide."
            elif is_soft_ack(clean):
                # "good" / "nothing" answer the check-in without a yes/no.
                # Without this they fell through to the AI, which had no idea
                # a question was pending and reset to "how can I assist you".
                reply = "Good to hear, Boss. What are we tackling next?"
                if clean in ("nothing", "nothing much", "not much", "none",
                             "no plan", "no plans", "nothing yet", "idle"):
                    reply = "No problem, Boss. I'm standing by: say the word when you want something."
            else:
                # Not a reply to the check-in: a new command. Leave the state
                # alone and let the normal pipeline handle it.
                return None
            self.awaiting_input = None
            if self.state == DialogueState.AWAITING_INPUT:
                self.state = DialogueState.IDLE
            self._save_state()
            return reply

    def clear_proposal(self) -> None:
        with self._lock:
            self.active_proposal = None
            if self.state == DialogueState.PROPOSED:
                self.state = DialogueState.IDLE
            self._save_state()

    def propose_action(
        self,
        text: str,
        intent: str,
        on_accept: Callable[[ConversationProposal], Tuple[bool, str]],
        payload: Optional[Dict[str, Any]] = None,
        ttl: float = 120.0,
        proposal_id: Optional[str] = None,
    ) -> ConversationProposal:
        """Register an ad-hoc action proposal so a bare "yes"/"no" resolves to a
        real action instead of falling through to the AI router (which would
        otherwise improvise an answer).

        `on_accept` is called with the proposal when the user confirms; it must
        return (success, feedback). `on_reject` is left None — a "no" simply
        clears the proposal with a pleasant acknowledgement.

        Returns the created proposal so callers can inspect/track it.
        """
        proposal = ConversationProposal(
            id=proposal_id or f"adhoc_{int(time.time()*1000)}",
            text=text,
            intent=intent,
            payload=payload or {},
            ttl=ttl,
            on_accept=on_accept,
        )
        self.set_proposal(proposal)
        return proposal

    def check_context_expiry(self) -> None:
        """
        Check if the current context has expired due to silence.
        """
        with self._lock:
            if self.state != DialogueState.IDLE:
                age = time.time() - self.last_interaction_time
                if age > self.timeout_threshold:
                    log.debug(f"DialogueContinuity: Conversational context expired after {age:.0f}s")
                    self._reset_state()

    def _reset_state(self) -> None:
        self.state = DialogueState.IDLE
        self.current_topic = None
        self.active_proposal = None
        self.awaiting_input = None
        self.context_metadata = {}

    def interpret_reply(self, text: str) -> Tuple[str, float]:
        """
        Interpret brief or single-word replies.
        Returns:
            (classification, confidence)
            classification: "yes" | "no" | "later" | "maybe" | "stop" | "continue" | "none"
        """
        from utilities.confirm_phrases import normalize as _norm, is_affirmative, is_negative
        clean = _norm(text)

        yes_set = {"yes", "yeah", "yep", "sure", "ok", "okay", "do it", "go ahead", "proceed", "definitely"}
        no_set = {"no", "nope", "dont", "don't", "nevermind", "never mind", "forget it", "cancel", "decline"}
        later_set = {"later", "afterwards", "not now", "maybe later", "some other time", "remind me later"}
        maybe_set = {"maybe", "perhaps", "not sure", "possibly"}
        stop_set = {"stop", "halt", "quit", "exit", "silence"}
        continue_set = {"continue", "resume", "go on", "keep going"}

        if clean in yes_set or is_affirmative(clean):
            return "yes", 0.95
        if clean in no_set or is_negative(clean):
            return "no", 0.95
        if clean in later_set:
            return "later", 0.90
        if clean in maybe_set:
            return "maybe", 0.85
        if clean in stop_set:
            return "stop", 0.95
        if clean in continue_set:
            return "continue", 0.90

        return "none", 0.0

    def resolve_and_execute(self, user_input: str) -> Optional[Tuple[bool, str]]:
        """
        Attempt to resolve a reply against the active proposal or context.
        Returns:
            (success, feedback_text) if a proposal context was hit and resolved.
            None otherwise.
        """
        self.check_context_expiry()

        with self._lock:
            proposal = self.active_proposal
            if not proposal or proposal.is_expired():
                if proposal and proposal.is_expired():
                    self.active_proposal = None
                    self.state = DialogueState.IDLE
                return None

            classification, confidence = self.interpret_reply(user_input)
            if classification == "none" or confidence < 0.8:
                return None

            # Reset state now that we are resolving the proposal
            self.active_proposal = None
            self.state = DialogueState.IDLE

            if classification == "yes":
                if proposal.on_accept:
                    try:
                        success, feedback = proposal.on_accept(proposal)
                        self._save_state()
                        return success, feedback
                    except Exception as e:
                        log.error(f"DialogueContinuity: Error in proposal on_accept: {e}")
                        return False, "An error occurred while executing that command."
                return True, "Understood, Boss."

            elif classification == "no":
                if proposal.on_reject:
                    try:
                        success, feedback = proposal.on_reject(proposal)
                        self._save_state()
                        return success, feedback
                    except Exception as e:
                        log.error(f"DialogueContinuity: Error in proposal on_reject: {e}")
                
                # Standard pleasant rejection responses
                rejections = [
                    "Understood, Sir.",
                    "Very well. Standing by.",
                    "Alright. I won't reopen the session.",
                    "Okay, keeping this session suspended."
                ]
                self._save_state()
                return True, random.choice(rejections)

            elif classification == "later":
                self._save_state()
                return True, "No problem. Let me know when you're ready to pick it up, Sir."

            elif classification == "maybe":
                self._save_state()
                return True, "I'll keep the session context active if you decide to jump back in."

            elif classification == "stop":
                self._save_state()
                return True, "Understood. Dialogue closed."

        return None

    # ── Persistence Layer ─────────────────────────────────────────────────────

    def _load_state(self) -> None:
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self.current_topic = data.get("current_topic")
                    state_val = data.get("state")
                    if state_val:
                        self.state = DialogueState[state_val]
                    self.awaiting_input = data.get("awaiting_input")
                    self._awaiting_since = data.get("awaiting_since", 0.0)
                    # The TTL is instance state, not persisted: a question saved
                    # with a long ttl must not be revived forever by a reload
                    # that resets _awaiting_ttl to its default.
                    self._awaiting_ttl = data.get("awaiting_ttl", self._awaiting_ttl)
                    self.context_metadata = data.get("context_metadata", {})
                    self.last_interaction_time = data.get("last_interaction_time", time.time())
                    # Restore the sliding history window: it used to be lost on
                    # every restart, so a follow-up right after boot had no
                    # thread to resolve against.
                    for t in (data.get("history") or [])[-self.max_history:]:
                        if isinstance(t, dict) and t.get("text"):
                            self.history.append(ConversationTurn(
                                speaker=t.get("speaker", "user"),
                                text=t["text"],
                                intent=t.get("intent"),
                                timestamp=t.get("timestamp", 0.0) or 0.0,
                            ))
                    # A question from a past session (older than its ttl) is
                    # stale: drop it so a later short reply is never answered
                    # as if it belonged to this conversation.
                    if (self.awaiting_input
                            and (time.time() - self._awaiting_since) >= self._awaiting_ttl):
                        self.awaiting_input = None
                        if self.state == DialogueState.AWAITING_INPUT:
                            self.state = DialogueState.IDLE
        except Exception as e:
            log.warning(f"DialogueContinuity: Failed to load state ({e})")

    def _save_state(self) -> None:
        # ":memory:" (and any path without a directory) is a test/no-persistence
        # sentinel: keep state in the instance only.
        if not os.path.dirname(self.path):
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            temp = self.path + ".tmp"
            data = {
                "state": self.state.name,
                "current_topic": self.current_topic,
                "awaiting_input": self.awaiting_input,
                "awaiting_since": self._awaiting_since,
                "awaiting_ttl": self._awaiting_ttl,
                "context_metadata": self.context_metadata,
                "last_interaction_time": self.last_interaction_time,
                "history": [
                    {"speaker": t.speaker, "text": t.text,
                     "intent": t.intent, "timestamp": t.timestamp}
                    for t in self.history
                ],
            }
            with open(temp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            
            # Safe atomic replace on Windows
            if os.path.exists(self.path):
                os.replace(temp, self.path)
            else:
                os.rename(temp, self.path)
        except Exception as e:
            log.error(f"DialogueContinuity: Failed to save state ({e})")


# Module-level singleton
continuity_engine = DialogueContinuityEngine()
