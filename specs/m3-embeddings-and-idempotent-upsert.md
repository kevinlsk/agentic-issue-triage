## Technical Constraints
- Python 3.12 package `issue-triage` adds an `EmbeddingProvider` protocol (`dimensions: int`, `embed(texts: Sequence[str]) -> list[list[float]]`), a `DeterministicEmbeddingProvider` (default `dimensions=1024`) used by every offline test, and a `BedrockEmbeddingProvider` that talks to AWS Bedrock Runtime `invoke_model` through a constructor-injected client (tests never construct a real boto3 session).
- Titan Text Embeddings V2 model id is `amazon.titan-embed-text-v2:0` unless overridden; `.env.example` may list `AWS_REGION` and `BEDROCK_EMBEDDING_MODEL` with no secret values. Runtime Bedrock calls are out of scope for the pytest suite.
- Persistence is `ingest_corpus(conn, source, embeddings) -> IngestStats` against the M1 `documents` and `historical_issues` tables (`vector(1024)`, unique `(source_path, chunk_index)` and `github_issue_number`). Issues are embedded as `title + "\n" + body`; document chunks as `title + "\n" + content`. The source is an in-memory iterable of issues and per-path document chunks so this milestone does not require live GitHub HTTP.
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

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

## Feature: Idempotent Persistence

**Scenario: Re-ingesting an unchanged corpus keeps row counts stable**
- Given a migrated database and an in-memory source of `N` issues and `M` document chunks
- And `ingest_corpus` has already been run once against that source with a `DeterministicEmbeddingProvider`
- When `ingest_corpus` is run a second time with the same source
- Then `historical_issues` still has exactly `N` rows and `documents` still has exactly `M` rows
- And no `github_issue_number` or `(source_path, chunk_index)` is duplicated

**Scenario: Existing issue and chunk primary keys are preserved on upsert**
- Given an ingested issue `github_issue_number=42` with id `I` and a document chunk `("docs/a.md", 0)` with id `D`
- When the same issue and chunk are ingested again (content unchanged or changed)
- Then those rows still have ids `I` and `D`
- And `created_at` is unchanged

**Scenario: A changed issue body updates body, tsv, embedding, and updated_at**
- Given an ingested issue whose `body` is `"old body unique-token-alpha"`
- When the same `github_issue_number` is ingested with `body="new body unique-token-omega"`
- Then the stored `body` equals the new text
- And `updated_at` is strictly later than `created_at`
- And `ts_rank_cd` for `unique-token-omega` is greater than for `unique-token-alpha`
- And cosine similarity of the stored embedding to `embed` of the new `title` plus newline plus new body is strictly greater than to `embed` of the previous title plus newline plus previous body
- And `title`, `raw_labels`, `triage_category`, `resolution_summary`, and `metadata` are also replaced with the newly supplied values

**Scenario: Shrinking a document drops stale higher chunk_index rows**
- Given `docs/a.md` previously ingested as three chunks at `chunk_index` 0, 1, and 2
- And an unrelated `docs/b.md` chunk at `chunk_index` 2 exists
- When `docs/a.md` is ingested again as a single chunk at `chunk_index` 0
- Then `documents` contains only `chunk_index` 0 for `docs/a.md`
- And the `docs/b.md` row is untouched
- And a subsequent hybrid-search-style `SELECT` on `documents` cannot return the deleted `docs/a.md` chunks

**Scenario: An empty document removes prior chunks for that source_path**
- Given `docs/a.md` previously ingested as two chunks
- When the source yields `docs/a.md` with zero chunks (empty / whitespace-only document)
- Then no `documents` row remains with `source_path="docs/a.md"`
- And chunks for other `source_path` values are untouched

**Scenario: Expanding a document inserts new tail chunks without deleting existing ones**
- Given `docs/a.md` previously ingested as one chunk at `chunk_index` 0
- When it is ingested again as chunks 0 and 1
- Then both `(docs/a.md, 0)` and `(docs/a.md, 1)` exist
- And `IngestStats.documents_deleted` is `0`

**Scenario: IngestStats reports upserted and deleted counts accurately**
- Given a first ingest of 2 issues and 3 document chunks
- When a second ingest updates 1 issue, upserts 2 chunks for a path that previously had 3 (deleting 1 stale chunk), and leaves the other issue unchanged
- Then `IngestStats` on the first call reports `issues_upserted=2`, `documents_upserted=3`, `documents_deleted=0`
- And `IngestStats` on the second call reports `issues_upserted=2`, `documents_upserted=2`, `documents_deleted=1`

**Scenario: An empty source is a clean no-op**
- Given a migrated database that already has ingested rows
- When `ingest_corpus` is called with a source that yields zero issues and zero documents
- Then no row counts change
- And `IngestStats` is `issues_upserted=0`, `documents_upserted=0`, `documents_deleted=0`

**Scenario: Issues-only and documents-only sources do not touch the other table**
- Given a database with existing `historical_issues` and `documents` rows
- When a source yields only issues, then separately only documents
- Then the issues-only ingest does not insert, update, or delete `documents` rows
- And the documents-only ingest does not insert, update, or delete `historical_issues` rows

**Scenario: Ingest never deletes historical_issues absent from the current source**
- Given issues `1` and `2` already ingested
- When the source yields only issue `1`
- Then issue `2` remains in `historical_issues`

**Scenario: Concurrent upserts of the same issue do not raise UniqueViolation to the caller**
- Given two connections ingesting the same `github_issue_number` at the same time
- When both `ingest_corpus` calls complete
- Then exactly one `historical_issues` row exists for that number
- And neither caller observes a raw unique-violation error

**Scenario: A failed embedding call does not persist a partial batch**
- Given a source of two issues and an embedding provider that raises on the second text
- When `ingest_corpus` is called
- Then the error is propagated
- And neither issue is visible in `historical_issues` after the transaction ends

**Scenario: An empty issue body is stored and embedded without error**
- Given a source issue with `body=""`
- When `ingest_corpus` is called
- Then a `historical_issues` row exists with `body=""` and a 1024-d embedding
