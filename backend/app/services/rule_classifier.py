from __future__ import annotations

import re
from dataclasses import dataclass


class IntentClassificationError(Exception):
    """Raised when intent classification fails."""


@dataclass(frozen=True)
class RuleClassification:
    intent: str
    confidence: float
    reason: str


YES_PATTERNS = [
    r"\b(?:yes|yeah|yep|yup|sure|okay|ok|haan|han|ji|bilkul|correct|right)\b",
]

NO_PATTERNS = [
    r"\b(?:no|nope|nahi|nahin|nai|never|wrong|galat)\b",
    r"\b(?:not interested|do not want|don't want)\b",
]

CALLBACK_PATTERNS = [
    r"\b(?:call me|call back|callback|later|baad mein|baad me|phir|tomorrow|busy|not now|another time)\b",
]

UNCLEAR_PATTERNS = [
    r"\b(?:i don't understand|don't know|not sure|unclear|repeat|pardon|what|sorry)\b",
]


def _matches(text: str, patterns: list[str]) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def classify_intent(text: str) -> RuleClassification:
    """
    Classify caller input into yes, no, callback, or unclear.

    This classifier is deterministic and does not use an LLM.
    """

    normalized = " ".join(text.casefold().strip().split())

    if not normalized:
        return RuleClassification(
            intent="unclear",
            confidence=0.0,
            reason="empty_input",
        )

    matches = {
        "yes": _matches(normalized, YES_PATTERNS),
        "no": _matches(normalized, NO_PATTERNS),
        "callback": _matches(normalized, CALLBACK_PATTERNS),
        "unclear": _matches(normalized, UNCLEAR_PATTERNS),
    }

    detected = [
        intent
        for intent, matched in matches.items()
        if matched
    ]

    # Conflicting signals must never result in a guess.
    if len(detected) > 1:
        return RuleClassification(
            intent="unclear",
            confidence=0.35,
            reason="conflicting_intent_signals",
        )

    if detected:
        intent = detected[0]

        confidence = 0.85 if intent == "unclear" else 0.90

        return RuleClassification(
            intent=intent,
            confidence=confidence,
            reason=f"matched_{intent}_pattern",
        )

    return RuleClassification(
        intent="unclear",
        confidence=0.35,
        reason="no_matching_pattern",
    )
