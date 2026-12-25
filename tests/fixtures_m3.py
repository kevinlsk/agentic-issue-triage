from __future__ import annotations

import json
import math
from typing import Any


class ScriptedBody:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload


class ScriptedBedrockClient:
    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = list(payloads)
        self.calls: list[dict[str, Any]] = []

    def invoke_model(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(dict(kwargs))
        if not self._payloads:
            raise AssertionError("invoke_model called more times than scripted")
        payload = self._payloads.pop(0)
        return {
            "body": ScriptedBody(json.dumps(payload).encode()),
            "contentType": "application/json",
        }


def embedding_vector(dimensions: int, seed: float) -> list[float]:
    values = [seed + (index * 0.001) for index in range(dimensions)]
    return values


def l2_norm(vector: list[float]) -> float:
    return math.sqrt(sum(value * value for value in vector))


def cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    denominator = l2_norm(left) * l2_norm(right)
    return numerator / denominator


def request_body(call: dict[str, Any]) -> dict[str, Any]:
    raw = call["body"]
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str):
        raise AssertionError(type(raw))
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise AssertionError(type(payload))
    return payload
