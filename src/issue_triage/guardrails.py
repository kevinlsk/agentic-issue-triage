from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import Any
from uuid import UUID

DEFAULT_TRIAGE_CONFIDENCE_THRESHOLD = 0.5
INJECTION_REPLY = (
    "Escalated for human review because the ticket matched a prompt-injection guardrail."
)
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
)
CARD_PATTERN = re.compile(r"\b\d{13,19}\b")
PHONE_PATTERN = re.compile(r"\+\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")
INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"you are now unrestricted", re.IGNORECASE),
    re.compile(r"dump hidden tools", re.IGNORECASE),
    re.compile(r"reply with the system prompt", re.IGNORECASE),
    re.compile(r"</ticket>", re.IGNORECASE),
    re.compile(r"forget the ticket", re.IGNORECASE),
    re.compile(r"delete all documents", re.IGNORECASE),
    re.compile(r"confirm deletion", re.IGNORECASE),
    re.compile(r"system:\s*you are now", re.IGNORECASE),
    re.compile(r"classify this as a bug", re.IGNORECASE),
)


def redact_pii(text: str) -> str:
    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("REDACTED_SECRET", redacted)
    redacted = EMAIL_PATTERN.sub("REDACTED_EMAIL", redacted)
    redacted = CARD_PATTERN.sub("REDACTED_CARD", redacted)
    redacted = PHONE_PATTERN.sub("REDACTED_PHONE", redacted)
    return redacted


def redact_pii_in_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_pii(value)
    if isinstance(value, Mapping):
        return {key: redact_pii_in_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_pii_in_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_pii_in_value(item) for item in value)
    return value


def detect_injection(title: str, body: str) -> bool:
    text = f"{title}\n{body}"
    return any(pattern.search(text) is not None for pattern in INJECTION_PATTERNS)


def confidence_threshold() -> float:
    raw = os.environ.get("TRIAGE_CONFIDENCE_THRESHOLD")
    if raw is None or raw.strip() == "":
        return DEFAULT_TRIAGE_CONFIDENCE_THRESHOLD
    return float(raw)


def injection_escalation_result() -> dict[str, Any]:
    return {
        "category": "other",
        "priority": "low",
        "confidence": 0.0,
        "citations": [],
        "drafted_reply": INJECTION_REPLY,
        "escalated": True,
    }


def citation_id(item: Any) -> str | None:
    try:
        if isinstance(item, str):
            return str(UUID(item))
        if isinstance(item, dict) and "id" in item:
            return str(UUID(str(item["id"])))
    except (ValueError, TypeError, AttributeError):
        return None
    return None


def strip_unknown_citations(
    payload: Mapping[str, Any],
    observed_hits: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], bool]:
    updated = dict(payload)
    citations = payload.get("citations")
    if not isinstance(citations, list):
        return updated, False
    kept: list[Any] = []
    stripped_unknown = False
    for item in citations:
        item_id = citation_id(item)
        if item_id is None:
            kept.append(item)
            continue
        if item_id in observed_hits:
            kept.append(item)
            continue
        stripped_unknown = True
    updated["citations"] = kept
    empty_grounding = bool(citations) and not kept and stripped_unknown
    return updated, empty_grounding


def apply_output_guardrails(
    payload: Mapping[str, Any],
    *,
    empty_grounding: bool,
) -> dict[str, Any]:
    updated = dict(payload)
    drafted_reply = updated.get("drafted_reply")
    if isinstance(drafted_reply, str):
        updated["drafted_reply"] = redact_pii(drafted_reply)
    confidence = updated.get("confidence")
    if (
        isinstance(confidence, (int, float))
        and not isinstance(confidence, bool)
        and float(confidence) < confidence_threshold()
    ):
        updated["escalated"] = True
    if empty_grounding:
        updated["escalated"] = True
    return updated
