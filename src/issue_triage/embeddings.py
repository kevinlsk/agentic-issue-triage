from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

DEFAULT_DIMENSIONS = 1024
DEFAULT_BEDROCK_MODEL_ID = "amazon.titan-embed-text-v2:0"
_TOKEN = re.compile(r"[a-z0-9]+")


class EmbeddingError(RuntimeError):
    pass


class EmbeddingProvider(Protocol):
    dimensions: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class BedrockInvokeClient(Protocol):
    def invoke_model(self, **kwargs: Any) -> Mapping[str, Any]: ...


class DeterministicEmbeddingProvider:
    def __init__(self, dimensions: int = DEFAULT_DIMENSIONS) -> None:
        self.dimensions = dimensions

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [_deterministic_vector(text, self.dimensions) for text in texts]


class BedrockEmbeddingProvider:
    def __init__(
        self,
        client: BedrockInvokeClient,
        dimensions: int = DEFAULT_DIMENSIONS,
        model_id: str = DEFAULT_BEDROCK_MODEL_ID,
    ) -> None:
        self._client = client
        self.dimensions = dimensions
        self.model_id = model_id

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        payload = {
            "inputText": text,
            "dimensions": self.dimensions,
            "normalize": True,
        }
        response = self._client.invoke_model(
            modelId=self.model_id,
            body=json.dumps(payload),
            contentType="application/json",
            accept="application/json",
        )
        body = _response_json(response)
        if "embedding" not in body:
            raise EmbeddingError("Bedrock response is missing the embedding field")
        embedding = body["embedding"]
        if not isinstance(embedding, list):
            raise EmbeddingError("Bedrock embedding field is not a list")
        if len(embedding) != self.dimensions:
            raise EmbeddingError(
                "Bedrock embedding dimension mismatch: "
                f"expected {self.dimensions}, got {len(embedding)}"
            )
        try:
            return [float(value) for value in embedding]
        except (TypeError, ValueError) as exc:
            raise EmbeddingError("Bedrock embedding contains a non-numeric value") from exc


def _deterministic_vector(text: str, dimensions: int) -> list[float]:
    tokens = _TOKEN.findall(text.lower())
    if tokens:
        vector = [0.0] * dimensions
        for token in tokens:
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:8], "big") % dimensions
            sign = 1.0 if digest[8] % 2 == 0 else -1.0
            vector[index] += sign
        if _l2_norm(vector) == 0.0:
            vector = _dense_hash_vector(text, dimensions)
    else:
        vector = _dense_hash_vector(text, dimensions)
    return _normalize(vector)


def _dense_hash_vector(text: str, dimensions: int) -> list[float]:
    values: list[float] = []
    counter = 0
    while len(values) < dimensions:
        digest = hashlib.sha256(f"{text}:{counter}".encode()).digest()
        for offset in range(0, len(digest), 2):
            if len(values) >= dimensions:
                break
            raw = int.from_bytes(digest[offset : offset + 2], "big")
            values.append((raw / 32767.5) - 1.0)
        counter += 1
    return values


def _normalize(vector: list[float]) -> list[float]:
    norm = _l2_norm(vector)
    if norm == 0.0:
        raise EmbeddingError("embedding vector has zero length")
    return [value / norm for value in vector]


def _l2_norm(vector: Sequence[float]) -> float:
    return math.sqrt(sum(value * value for value in vector))


def _response_json(response: Mapping[str, Any]) -> dict[str, Any]:
    if "body" not in response:
        raise EmbeddingError("Bedrock response is missing the body field")
    raw = response["body"]
    if hasattr(raw, "read"):
        raw = raw.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str):
        raise EmbeddingError("Bedrock response body is not JSON text")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EmbeddingError("Bedrock response body is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise EmbeddingError("Bedrock response JSON is not an object")
    return payload
