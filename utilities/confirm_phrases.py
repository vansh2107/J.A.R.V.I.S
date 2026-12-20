"""Canonical confirmation-phrase vocabulary for JARVIS.

Every confirmation channel in JARVIS (action-context pending actions, dialogue
continuity proposals, WhatsApp reply confirmation, automation workflow
confirmation, task-deletion confirmation) previously carried its own hardcoded
phrase list with exact string matching. The result: "yes" / "send it" / "do it"
worked in some contexts and was silently ignored in others, and any variation
in punctuation ("Yes.", "Send it!") or wording ("yup", "alright", "for sure")
missed every channel at once.

This module is the single source of truth:

  * ``normalize(text)``          — lowercase, strip punctuation/extra spaces
  * ``is_affirmative(text)``     — True if the text means "yes, do the pending thing"
  * ``is_negative(text)``        — True if the text means "no, don't"

Channel code should call these functions instead of maintaining private lists.
"""

from __future__ import annotations

import re

# Trailing/leading punctuation we safely strip from short confirmation replies.
# Internal punctuation (commas) is also collapsed so "yes, please" -> "yes please".
_PUNCT_RE = re.compile(r"[.!?,;:]+")
_WS_RE = re.compile(r"\s+")

# ── Affirmative families ──────────────────────────────────────────────────────
# Bare affirmatives — short and unambiguous; safe to treat as "yes" whenever a
# confirmation is pending.
_AFFIRM_BARE = frozenset({
    "yes", "yeah", "yep", "yup", "yea", "ye", "yah", "sure", "ok", "okay",
    "alright", "all right", "confirm", "confirmed", "proceed", "affirmative",
    "definitely", "absolutely", "certainly", "of course", "why not", "go ahead",
    "do it", "send it", "send this", "send that", "send", "run it", "execute",
    "execute it", "please do it", "yes please", "ok do it", "okay do it",
    "do it then", "go for it", "sounds good", "sounds good to me", "for sure",
    "you can", "you may", "carry on", "continue", "launch it", "start it",
})

# Affirmatives that only make sense as "send the pending thing" — mapped onto
# the send-it family by the normalizer's callers that care about send semantics.
_SEND_PHRASES = frozenset({
    "send it", "send this", "send that", "send reply", "send the reply",
    "yes send", "confirm send", "send now", "go ahead and send",
})

# ── Negative families ─────────────────────────────────────────────────────────
_NEG_BARE = frozenset({
    "no", "nope", "nah", "no thanks", "no thank you", "cancel", "cancel it",
    "cancel that", "abort", "abort it", "stop", "discard", "discard it",
    "don't", "dont", "do not", "never mind", "nevermind", "forget it",
    "skip it", "skip", "decline", "negative", "not now", "leave it",
    "keep it", "don't send", "dont send", "do not send", "no don't send",
    "cancel reply", "no reply",
})


# ── Soft acknowledgements ────────────────────────────────────────────────────
# "how's the research going?" → "good" is a satisfied status reply, not a
# command. These are NOT affirmatives: they must never confirm a pending
# action (that would execute something on a mere "good"). They only tell the
# conversation layer that a question was answered positively, so the next turn
# continues the topic instead of falling back to "how can I assist you".
_SOFT_POSITIVE = frozenset({
    "good", "fine", "great", "great thanks", "good thanks", "all good",
    "pretty good", "very good", "well", "going well", "it's going well",
    "its going well", "so far so good", "excellent", "nice", "cool",
    "not bad", "wonderful", "perfect", "awesome",
})
_SOFT_NEGATIVE = frozenset({
    "bad", "not good", "going bad", "it's bad", "its bad", "stuck",
    "struggling", "not well", "meh", "terrible", "awful",
})
_SOFT_NEUTRAL = frozenset({
    "nothing", "nothing much", "not much", "none", "no plan", "no plans",
    "just chilling", "just thinking", "nothing yet", "idle",
})


def normalize(text: str) -> str:
    """Canonical form for phrase matching: lowercase, punctuation collapsed,
    whitespace squeezed. 'Yes, please!' -> 'yes please'."""
    if not text:
        return ""
    t = text.lower().strip()
    t = _PUNCT_RE.sub(" ", t)
    t = _WS_RE.sub(" ", t)
    return t.strip()


def is_affirmative(text: str) -> bool:
    """True if `text` is an affirmative confirmation after normalization.

    Handles case, punctuation, and spacing variants ('Yes.', 'SEND IT!',
    'yes ,  please') but NOT longer sentences — callers that pass free-form
    speech should still gate on having something pending.
    """
    return normalize(text) in _AFFIRM_BARE


def is_negative(text: str) -> bool:
    """True if `text` is a negative/cancel response after normalization."""
    return normalize(text) in _NEG_BARE


def is_send(text: str) -> bool:
    """True if `text` explicitly means 'send the pending reply/message'."""
    return normalize(text) in _SEND_PHRASES


def is_soft_ack(text: str) -> bool:
    """True if `text` is a short status reply ("good", "nothing", "fine").

    Such a reply answers a question JARVIS asked; it never confirms an action.
    Callers use it to keep the conversation thread going, not to execute.
    """
    t = normalize(text)
    return t in _SOFT_POSITIVE or t in _SOFT_NEGATIVE or t in _SOFT_NEUTRAL


# Expose the frozensets for channels that want to extend matching with
# confidence tiers (e.g. ReferenceResolver's CONFIRM_WITH_PENDING).
AFFIRM_BARE = _AFFIRM_BARE
NEG_BARE = _NEG_BARE
SEND_PHRASES = _SEND_PHRASES