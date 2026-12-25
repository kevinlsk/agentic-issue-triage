from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from issue_triage.guardrails import redact_pii
from issue_triage.pricing import estimate_cost_usd
from issue_triage.search import SearchHit

CATEGORIES = {
    "bug",
    "feature_request",
    "documentation",
    "json_schema",
    "type_checking",
    "performance",
    "serialization",
    "other",
}
PRIORITIES = {"critical", "high", "medium", "low"}
SNIPPET_LIMIT = 240
FALLBACK_REPLY = "Escalated for human review because a valid triage result was not produced."
SYSTEM_PROMPT = (
    "You triage GitHub issues. Use search_docs and search_similar_issues when helpful. "
    "When finished, reply with a single JSON object containing category, priority, "
    "confidence, citations, drafted_reply, and escalated."
)


class TriageSchemaError(ValueError):
    pass


def snippet_from_content(content: str) -> str:
    return content[:SNIPPET_LIMIT]


def hit_payload(hit: SearchHit, source_type: str) -> dict[str, Any]:
    return {
        "id": str(hit.id),
        "title": hit.title,
        "snippet": snippet_from_content(hit.content),
        "source_type": source_type,
    }


def fallback_result(
    *,
    trace: Sequence[Mapping[str, Any]],
    usage: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "category": "other",
        "priority": "low",
        "confidence": 0.0,
        "citations": [],
        "drafted_reply": FALLBACK_REPLY,
        "escalated": True,
        "trace": [dict(step) for step in trace],
        "usage": dict(usage),
    }


def usage_payload(
    *,
    model_id: str,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, Any]:
    return {
        "model_id": model_id,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "estimated_cost_usd": estimate_cost_usd(model_id, input_tokens, output_tokens),
    }


def extract_text(response: Mapping[str, Any]) -> str:
    message = _message(response)
    parts: list[str] = []
    for block in _content_blocks(message):
        text = block.get("text")
        if isinstance(text, str):
            parts.append(text)
    return "".join(parts).strip()


def extract_tool_uses(response: Mapping[str, Any]) -> list[dict[str, Any]]:
    message = _message(response)
    tool_uses: list[dict[str, Any]] = []
    for block in _content_blocks(message):
        tool_use = block.get("toolUse")
        if isinstance(tool_use, dict):
            tool_uses.append(tool_use)
    return tool_uses


def extract_usage(response: Mapping[str, Any]) -> tuple[int, int]:
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return 0, 0
    input_tokens = usage.get("inputTokens", usage.get("input_tokens", 0))
    output_tokens = usage.get("outputTokens", usage.get("output_tokens", 0))
    return _as_int(input_tokens), _as_int(output_tokens)


def _as_int(value: object) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return 0


def parse_model_json(text: str) -> dict[str, Any]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TriageSchemaError("model output is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise TriageSchemaError("model output JSON is not an object")
    return payload


def validate_model_payload(
    payload: Mapping[str, Any],
    observed_hits: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    category = payload.get("category")
    priority = payload.get("priority")
    confidence = payload.get("confidence")
    drafted_reply = payload.get("drafted_reply")
    escalated = payload.get("escalated")
    citations = payload.get("citations")
    if category not in CATEGORIES:
        raise TriageSchemaError("category is invalid")
    if priority not in PRIORITIES:
        raise TriageSchemaError("priority is invalid")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
        raise TriageSchemaError("confidence is invalid")
    confidence_value = float(confidence)
    if confidence_value < 0.0 or confidence_value > 1.0:
        raise TriageSchemaError("confidence is out of range")
    if not isinstance(drafted_reply, str):
        raise TriageSchemaError("drafted_reply is invalid")
    if not isinstance(escalated, bool):
        raise TriageSchemaError("escalated is invalid")
    if not isinstance(citations, list):
        raise TriageSchemaError("citations is invalid")
    structured = [_citation_from_model(item, observed_hits) for item in citations]
    return {
        "category": category,
        "priority": priority,
        "confidence": confidence_value,
        "citations": structured,
        "drafted_reply": drafted_reply,
        "escalated": escalated,
    }


def assistant_message(response: Mapping[str, Any]) -> dict[str, Any]:
    message = _message(response)
    return {
        "role": "assistant",
        "content": copy_blocks(_content_blocks(message)),
    }


def user_text_message(text: str) -> dict[str, Any]:
    return {"role": "user", "content": [{"text": text}]}


def tool_result_message(tool_use_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "role": "user",
        "content": [
            {
                "toolResult": {
                    "toolUseId": tool_use_id,
                    "content": [{"json": dict(payload)}],
                }
            }
        ],
    }


def ticket_prompt(title: str, body: str) -> str:
    return f"{SYSTEM_PROMPT}\n\nTitle: {redact_pii(title)}\nBody: {redact_pii(body)}"


def copy_blocks(blocks: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [dict(block) for block in blocks]


def _citation_from_model(
    item: Any,
    observed_hits: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    citation_id = _citation_id(item)
    hit = observed_hits.get(citation_id)
    if hit is None:
        raise TriageSchemaError("citation id was not returned by this tool loop")
    return {
        "id": citation_id,
        "source_type": hit["source_type"],
        "title": hit["title"],
        "snippet": hit["snippet"],
    }


def _citation_id(item: Any) -> str:
    if isinstance(item, str):
        return str(UUID(item))
    if isinstance(item, dict) and "id" in item:
        return str(UUID(str(item["id"])))
    raise TriageSchemaError("citation is invalid")


def _message(response: Mapping[str, Any]) -> Mapping[str, Any]:
    output = response.get("output")
    if not isinstance(output, dict):
        return {}
    message = output.get("message")
    if not isinstance(message, dict):
        return {}
    return message


def _content_blocks(message: Mapping[str, Any]) -> list[dict[str, Any]]:
    content = message.get("content")
    if not isinstance(content, list):
        return []
    blocks: list[dict[str, Any]] = []
    for block in content:
        if isinstance(block, dict):
            blocks.append(block)
    return blocks
