from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, Protocol


class BedrockRuntimeClient(Protocol):
    def invoke_model(self, *, modelId: str, body: str | bytes) -> Mapping[str, Any]: ...


class BedrockEmbeddingProvider:
    def __init__(
        self,
        client: BedrockRuntimeClient,
        dimensions: int = 1024,
        model_id: str = "amazon.titan-embed-text-v2:0",
    ) -> None:
        self.dimensions = dimensions
        self._client = client
        self._model_id = model_id

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            response = self._client.invoke_model(
                modelId=self._model_id,
                body=json.dumps(
                    {
                        "inputText": text,
                        "dimensions": self.dimensions,
                        "normalize": True,
                    }
                ),
            )
            payload = json.loads(_read_body(response["body"]))
            vectors.append([float(value) for value in payload["embedding"]])
        return vectors


def _read_body(body: Any) -> str | bytes:
    read = getattr(body, "read", None)
    if callable(read):
        result = read()
        if isinstance(result, (bytes, str)):
            return result
        return bytes(result)
    if isinstance(body, (bytes, str)):
        return body
    return bytes(body)
