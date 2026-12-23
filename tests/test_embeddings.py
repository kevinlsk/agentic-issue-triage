from __future__ import annotations

import io
import json
from typing import Any

from issue_triage.embeddings.bedrock import BedrockEmbeddingProvider
from issue_triage.embeddings.deterministic import DeterministicEmbeddingProvider
from issue_triage.embeddings.protocol import EmbeddingProvider


def _l2(vector: list[float]) -> float:
    return sum(component * component for component in vector) ** 0.5


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def test_deterministic_provider_satisfies_protocol() -> None:
    provider: EmbeddingProvider = DeterministicEmbeddingProvider(dimensions=1024)
    assert provider.dimensions == 1024


def test_deterministic_embeddings_are_unit_length_and_stable() -> None:
    provider = DeterministicEmbeddingProvider(dimensions=1024)
    first = provider.embed(["json schema generation", ""])
    second = provider.embed(["json schema generation", ""])
    assert first == second
    assert len(first) == 2
    for vector in first:
        assert len(vector) == 1024
        assert abs(_l2(vector) - 1.0) < 1e-6


def test_overlapping_tokens_are_closer_than_disjoint_tokens() -> None:
    provider = DeterministicEmbeddingProvider(dimensions=1024)
    json_schema, schema_json, mypy = provider.embed(
        ["json schema generation", "schema json", "mypy plugin crash"]
    )
    assert _cosine(json_schema, schema_json) > _cosine(json_schema, mypy)


class _FakeBedrock:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def invoke_model(self, *, modelId: str, body: str | bytes) -> dict[str, Any]:
        payload = json.loads(body)
        self.calls.append({"modelId": modelId, "body": payload})
        embedding = [0.0] * int(payload["dimensions"])
        embedding[0] = 1.0
        return {
            "body": io.BytesIO(
                json.dumps({"embedding": embedding, "inputTextTokenCount": 3}).encode()
            )
        }


def test_bedrock_provider_sends_titan_v2_payload_and_reads_embedding() -> None:
    client = _FakeBedrock()
    provider = BedrockEmbeddingProvider(client=client, dimensions=1024)
    vectors = provider.embed(["hello titan"])
    assert provider.dimensions == 1024
    assert len(vectors) == 1
    assert vectors[0][0] == 1.0
    assert len(vectors[0]) == 1024
    assert client.calls[0]["modelId"] == "amazon.titan-embed-text-v2:0"
    assert client.calls[0]["body"] == {
        "inputText": "hello titan",
        "dimensions": 1024,
        "normalize": True,
    }
