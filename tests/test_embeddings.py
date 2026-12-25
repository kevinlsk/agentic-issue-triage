from __future__ import annotations

import random

import pytest

from fixtures_m3 import (
    ScriptedBedrockClient,
    cosine_similarity,
    embedding_vector,
    l2_norm,
    request_body,
)
from issue_triage.embeddings import (
    BedrockEmbeddingProvider,
    DeterministicEmbeddingProvider,
    EmbeddingError,
)


def test_deterministic_embeddings_are_1024_dimensional_unit_vectors() -> None:
    provider = DeterministicEmbeddingProvider()
    vectors = provider.embed(["json schema generation", "mypy plugin crash"])
    assert provider.dimensions == 1024
    assert len(vectors) == 2
    for vector in vectors:
        assert len(vector) == 1024
        assert l2_norm(vector) == pytest.approx(1.0, abs=1e-6)


def test_the_same_text_always_embeds_to_the_same_vector(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse_rng(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("process RNG was consulted")

    monkeypatch.setattr(random, "random", refuse_rng)
    monkeypatch.setattr(random, "randint", refuse_rng)
    monkeypatch.setattr(random, "randrange", refuse_rng)
    monkeypatch.setattr(random, "choice", refuse_rng)
    monkeypatch.setattr(random, "shuffle", refuse_rng)
    monkeypatch.setattr(random, "uniform", refuse_rng)
    monkeypatch.setattr(random.Random, "random", refuse_rng)

    first = DeterministicEmbeddingProvider().embed(["json schema generation"])[0]
    second = DeterministicEmbeddingProvider().embed(["json schema generation"])[0]
    third = DeterministicEmbeddingProvider().embed(["json schema generation"])[0]
    assert first == second
    assert first == third


def test_overlapping_tokens_score_higher_cosine_similarity_than_disjoint_tokens() -> None:
    provider = DeterministicEmbeddingProvider()
    query = provider.embed(["json schema generation"])[0]
    overlapping = provider.embed(["schema json"])[0]
    disjoint = provider.embed(["mypy plugin crash"])[0]
    overlapping_score = cosine_similarity(query, overlapping)
    disjoint_score = cosine_similarity(query, disjoint)
    assert overlapping_score > disjoint_score
    assert cosine_similarity(query, query) == pytest.approx(1.0, abs=1e-6)


def test_an_empty_string_still_returns_a_unit_vector() -> None:
    provider = DeterministicEmbeddingProvider()
    vectors = provider.embed([""])
    assert len(vectors) == 1
    assert len(vectors[0]) == 1024
    assert l2_norm(vectors[0]) == pytest.approx(1.0, abs=1e-6)


def test_batch_embeddings_preserve_input_order() -> None:
    provider = DeterministicEmbeddingProvider()
    texts = ["alpha", "beta", "gamma"]
    batched = provider.embed(texts)
    assert len(batched) == 3
    for index, text in enumerate(texts):
        assert batched[index] == provider.embed([text])[0]


def test_an_empty_batch_returns_an_empty_list() -> None:
    provider = DeterministicEmbeddingProvider()
    result = provider.embed([])
    assert result == []
    assert all(len(vector) != provider.dimensions for vector in result)


def test_bedrock_titan_v2_request_payload_and_response_parsing() -> None:
    scripted = embedding_vector(1024, 0.25)
    client = ScriptedBedrockClient(
        [{"embedding": scripted, "inputTextTokenCount": 4}]
    )
    provider = BedrockEmbeddingProvider(client=client)
    vectors = provider.embed(["hello titan"])
    assert len(client.calls) == 1
    assert client.calls[0]["modelId"] == "amazon.titan-embed-text-v2:0"
    body = request_body(client.calls[0])
    assert body["inputText"] == "hello titan"
    assert body["dimensions"] == provider.dimensions
    assert body["normalize"] is True
    assert vectors == [scripted]


def test_bedrock_batch_invokes_once_per_text_in_order() -> None:
    first = embedding_vector(1024, 0.1)
    second = embedding_vector(1024, 0.9)
    client = ScriptedBedrockClient(
        [
            {"embedding": first, "inputTextTokenCount": 1},
            {"embedding": second, "inputTextTokenCount": 1},
        ]
    )
    provider = BedrockEmbeddingProvider(client=client)
    vectors = provider.embed(["first", "second"])
    assert len(client.calls) == 2
    assert request_body(client.calls[0])["inputText"] == "first"
    assert request_body(client.calls[1])["inputText"] == "second"
    assert vectors == [first, second]


def test_bedrock_dimension_mismatch_is_a_domain_error() -> None:
    client = ScriptedBedrockClient(
        [{"embedding": embedding_vector(512, 0.3), "inputTextTokenCount": 1}]
    )
    provider = BedrockEmbeddingProvider(client=client, dimensions=1024)
    with pytest.raises(EmbeddingError) as raised:
        provider.embed(["x"])
    assert not isinstance(raised.value, (KeyError, IndexError))
    assert "1024" in str(raised.value)
    assert "512" in str(raised.value)


def test_bedrock_empty_batch_makes_zero_client_calls() -> None:
    client = ScriptedBedrockClient([])
    provider = BedrockEmbeddingProvider(client=client)
    assert provider.embed([]) == []
    assert client.calls == []


def test_bedrock_missing_embedding_field_is_a_domain_error() -> None:
    client = ScriptedBedrockClient([{"inputTextTokenCount": 1}])
    provider = BedrockEmbeddingProvider(client=client)
    with pytest.raises(EmbeddingError) as raised:
        provider.embed(["x"])
    assert not isinstance(raised.value, (KeyError, IndexError))
    assert "embedding" in str(raised.value).lower()


def test_bedrock_model_id_is_overridable() -> None:
    client = ScriptedBedrockClient(
        [{"embedding": embedding_vector(1024, 0.4), "inputTextTokenCount": 1}]
    )
    provider = BedrockEmbeddingProvider(
        client=client,
        model_id="custom.embed-model:1",
    )
    provider.embed(["x"])
    assert len(client.calls) == 1
    assert client.calls[0]["modelId"] == "custom.embed-model:1"
