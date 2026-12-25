from __future__ import annotations

import copy
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

DEFAULT_TRIAGE_MODEL_ID = "anthropic.claude-3-5-haiku-20241022-v1:0"

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "toolSpec": {
            "name": "search_docs",
            "description": "Search product documentation for passages relevant to the ticket.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {"query_text": {"type": "string"}},
                    "required": ["query_text"],
                }
            },
        }
    },
    {
        "toolSpec": {
            "name": "search_similar_issues",
            "description": "Search historical issues similar to the ticket.",
            "inputSchema": {
                "json": {
                    "type": "object",
                    "properties": {"query_text": {"type": "string"}},
                    "required": ["query_text"],
                }
            },
        }
    },
]


class TransientLLMError(Exception):
    pass


class TriageLLMProvider(Protocol):
    model_id: str

    def converse(
        self,
        *,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]: ...


class BedrockConverseClient(Protocol):
    def converse(self, **kwargs: Any) -> Mapping[str, Any]: ...


ScriptTurn = (
    Mapping[str, Any]
    | BaseException
    | Callable[[Sequence[Mapping[str, Any]]], Mapping[str, Any]]
)


class FakeTriageLLMProvider:
    def __init__(
        self,
        turns: Sequence[ScriptTurn],
        *,
        model_id: str = "fake-triage",
    ) -> None:
        self._turns = list(turns)
        self.model_id = model_id
        self.calls: list[dict[str, Any]] = []

    def converse(
        self,
        *,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        recorded_messages = copy.deepcopy(list(messages))
        self.calls.append(
            {
                "messages": recorded_messages,
                "tools": copy.deepcopy(list(tools)),
            }
        )
        if not self._turns:
            raise AssertionError("FakeTriageLLMProvider ran out of scripted turns")
        turn = self._turns[0]
        if callable(turn) and not isinstance(turn, BaseException):
            response = dict(turn(recorded_messages))
            if len(self._turns) > 1:
                self._turns.pop(0)
            return response
        self._turns.pop(0)
        if isinstance(turn, BaseException):
            raise turn
        if isinstance(turn, Mapping):
            return dict(turn)
        raise AssertionError("unsupported fake turn")


class BedrockTriageLLMProvider:
    def __init__(
        self,
        client: BedrockConverseClient,
        *,
        model_id: str | None = None,
    ) -> None:
        self._client = client
        self.model_id = model_id or os.environ.get(
            "BEDROCK_TRIAGE_MODEL",
            DEFAULT_TRIAGE_MODEL_ID,
        )

    def converse(
        self,
        *,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        try:
            response = self._client.converse(
                modelId=self.model_id,
                messages=list(messages),
                toolConfig={"tools": list(tools)},
            )
        except Exception as exc:
            if _is_transient_bedrock_error(exc):
                raise TransientLLMError(str(exc)) from exc
            raise
        return dict(response)


def _is_transient_bedrock_error(exc: BaseException) -> bool:
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "timeout" in name or "timeout" in text:
        return True
    if "throttl" in name or "429" in text or "too many requests" in text:
        return True
    status = getattr(exc, "response", None)
    if isinstance(status, dict):
        metadata = status.get("ResponseMetadata")
        if isinstance(metadata, dict) and metadata.get("HTTPStatusCode") == 429:
            return True
        error = status.get("Error")
        if isinstance(error, dict) and str(error.get("Code", "")).endswith("Throttling"):
            return True
    return False
