## Technical Constraints
- Depends on: M1. Owns: `src/issue_triage/embeddings.py`, `tests/test_embeddings.py`, `tests/fixtures_m3.py`. Parallel with M4 and M12 (disjoint paths). May append `AWS_REGION` and `BEDROCK_EMBEDDING_MODEL` lines to `.env.example` (no secret values) and a `boto3` dependency; do not reformat unrelated keys. If another same-wave PR also appends to `pyproject.toml` / `.env.example`, land in ascending milestone number.
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m3.py` or fixtures local to `tests/test_embeddings.py`.
- Python 3.12 package `issue-triage` adds an `EmbeddingProvider` protocol (`dimensions: int`, `embed(texts: Sequence[str]) -> list[list[float]]`), a `DeterministicEmbeddingProvider` (default `dimensions=1024`) used by every offline test, and a `BedrockEmbeddingProvider` that talks to AWS Bedrock Runtime `invoke_model` through a constructor-injected client (tests never construct a real boto3 session).
- Titan Text Embeddings V2 model id is `amazon.titan-embed-text-v2:0` unless overridden. Runtime Bedrock calls are out of scope for the pytest suite.
- Tests run 100% offline (no PostgreSQL required). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Embedding Providers

**Scenario: Deterministic embeddings are 1024-dimensional unit vectors**
- Given a `DeterministicEmbeddingProvider` with the default dimension
- When `embed` is called with one or more non-empty texts
- Then every returned vector has length `1024` and L2 norm `1.0` within `1e-6`
- And the provider's `dimensions` attribute is `1024`

**Scenario: The same text always embeds to the same vector**
- Given a `DeterministicEmbeddingProvider`
- When `embed(["json schema generation"])` is called twice, including on a newly constructed provider instance
- Then the two vectors are element-wise equal
- And the process RNG is not consulted

**Scenario: Overlapping tokens score higher cosine similarity than disjoint tokens**
- Given a `DeterministicEmbeddingProvider`
- When cosine similarity is computed between `"json schema generation"` and `"schema json"`, and between `"json schema generation"` and `"mypy plugin crash"`
- Then the overlapping-token pair scores strictly higher than the disjoint-token pair
- And a vector's cosine similarity with itself is `1.0` within `1e-6`

**Scenario: An empty string still returns a unit vector**
- Given a `DeterministicEmbeddingProvider`
- When `embed([""])` is called
- Then the result is a single vector of length `1024` with L2 norm `1.0` within `1e-6`

**Scenario: Batch embeddings preserve input order**
- Given a `DeterministicEmbeddingProvider` and texts `["alpha", "beta", "gamma"]`
- When `embed` is called with that list
- Then the result has length `3`
- And result `i` equals `embed([texts[i]])[0]` for every index

**Scenario: An empty batch returns an empty list**
- Given a `DeterministicEmbeddingProvider`
- When `embed([])` is called
- Then the result is `[]`
- And no vector of the configured dimension is produced

**Scenario: Bedrock Titan v2 request payload and response parsing**
- Given a `BedrockEmbeddingProvider` constructed with an injected client and default model id `amazon.titan-embed-text-v2:0`
- And the client is scripted to return JSON `{"embedding": <1024 floats>, "inputTextTokenCount": 4}` for `invoke_model`
- When `embed(["hello titan"])` is called
- Then the client is invoked once with `modelId="amazon.titan-embed-text-v2:0"`
- And the request body JSON contains `inputText="hello titan"`, `dimensions` equal to the provider dimension, and `normalize: true`
- And the returned vector equals the scripted `embedding` list

**Scenario: Bedrock batch invokes once per text in order**
- Given a `BedrockEmbeddingProvider` with an injected client scripted to return a distinct 1024-d embedding per call
- When `embed(["first", "second"])` is called
- Then `invoke_model` is called twice, first with `inputText="first"` and then with `inputText="second"`
- And the returned list is those two embeddings in that order

**Scenario: Bedrock dimension mismatch is a domain error**
- Given a `BedrockEmbeddingProvider` with `dimensions=1024`
- And the injected client returns an embedding whose length is not `1024` (for example `512`)
- When `embed(["x"])` is called
- Then a clear domain error is raised (not a raw `KeyError` or `IndexError`)
- And the vector is neither padded nor truncated

**Scenario: Bedrock empty batch makes zero client calls**
- Given a `BedrockEmbeddingProvider` with an injected client
- When `embed([])` is called
- Then the result is `[]`
- And the injected client is not invoked

**Scenario: Bedrock missing embedding field is a domain error**
- Given a `BedrockEmbeddingProvider` with an injected client whose JSON body has no `embedding` key
- When `embed(["x"])` is called
- Then a clear domain error is raised
- And no vector is returned

**Scenario: Bedrock model id is overridable**
- Given a `BedrockEmbeddingProvider` constructed with `model_id="amazon.titan-embed-text-v2:0"` replaced by a non-default id and an injected client
- When `embed(["x"])` is called
- Then `invoke_model` is called with that overridden `modelId`
