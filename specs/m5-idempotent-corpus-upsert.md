## Technical Constraints
- Depends on: M2, M3. Owns: `src/issue_triage/ingest.py`, `tests/test_ingest.py`, `tests/fixtures_m5.py`. Parallel with M9 after Wave 1 (disjoint paths).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m5.py` or fixtures local to `tests/test_ingest.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- Persistence is `ingest_corpus(conn, source, embeddings, *, repo: str = "pydantic/pydantic") -> IngestStats` against the M1 `documents` and `historical_issues` tables (`vector(1024)`, unique `(source_path, chunk_index)` and `github_issue_number`). The source is an in-memory iterable of M2 `IssueRecord` and `DocumentRecord` objects (M2 `FixtureCorpusSource` / `GithubCorpusSource` shapes) so this milestone does not require live GitHub HTTP. Document chunks are produced with M2 chunking (`Chunk.source_path`, `chunk_index`, `title`, `content`).
- Column mapping from M2 `IssueRecord`: `github_issue_number=issue.number`, `title=issue.title`, `body=issue.body`, `raw_labels` is the JSON array of `issue.labels` (order preserved), `triage_category=map_triage_category(issue.labels)`, `resolution_summary=extract_resolution_summary(issue.body)`. Issues are embedded as `title + "\n" + body`; document chunks as `title + "\n" + content` via M3 `DeterministicEmbeddingProvider`.
- Exact `metadata` JSONB keys: issues store `{"repo": <repo>, "html_url": issue.html_url, "closed_at": issue.closed_at, "triage_category": <mapped category>}` (`closed_at` may be JSON `null`). Documents store `{"repo": <repo>, "kind": "markdown"}`. No other keys are written by ingest.
- Absent `source_path` values: a `source_path` that was ingested previously and is **not** present in a later run is **kept** (not pruned). Pruning of leftover `chunk_index` rows happens only for paths that **are** present in the current run (shrink / empty-document cases). `historical_issues` rows absent from the current source are likewise kept.
- `IngestStats.issues_upserted` counts every issue row processed in this run (inserts **and** unchanged upserts), not only rows whose content changed. `documents_upserted` likewise counts every chunk written/upserted. `documents_deleted` counts stale higher-index rows actually deleted.
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Idempotent Persistence

**Scenario: Re-ingesting an unchanged corpus keeps row counts stable**
- Given a migrated database and an in-memory source of `N` `IssueRecord`s and `M` document chunks
- And `ingest_corpus` has already been run once against that source with a `DeterministicEmbeddingProvider`
- When `ingest_corpus` is run a second time with the same source
- Then `historical_issues` still has exactly `N` rows and `documents` still has exactly `M` rows
- And no `github_issue_number` or `(source_path, chunk_index)` is duplicated
- And both calls report `issues_upserted=N` (all processed rows, including unchanged)

**Scenario: Existing issue and chunk primary keys are preserved on upsert**
- Given an ingested issue `github_issue_number=42` with id `I` and a document chunk `("docs/a.md", 0)` with id `D`
- When the same issue and chunk are ingested again (content unchanged or changed)
- Then those rows still have ids `I` and `D`
- And `created_at` is unchanged

**Scenario: IssueRecord fields map onto historical_issues columns and metadata**
- Given an `IssueRecord` with `number=42`, `title="T"`, `body="First paragraph.\n\nSecond."`, `html_url="https://github.com/pydantic/pydantic/issues/42"`, `closed_at="2024-01-02T03:04:05Z"`, `labels=("bug v2", "documentation")`
- When `ingest_corpus` is called with `repo="pydantic/pydantic"`
- Then the row has `github_issue_number=42`, `title="T"`, `body` equal to the record body, `raw_labels` equal to `["bug v2", "documentation"]`
- And `triage_category` equals `map_triage_category(("bug v2", "documentation"))` (`documentation` wins over `bug` per M2 priority)
- And `resolution_summary` equals `extract_resolution_summary` of that body (`"First paragraph."`, truncated at 240)
- And `metadata` is exactly `{"repo": "pydantic/pydantic", "html_url": "https://github.com/pydantic/pydantic/issues/42", "closed_at": "2024-01-02T03:04:05Z", "triage_category": "documentation"}`

**Scenario: DocumentRecord chunks store markdown metadata**
- Given a `DocumentRecord` that chunks to one `Chunk` at `("docs/a.md", 0)`
- When `ingest_corpus` is called with `repo="pydantic/pydantic"`
- Then the `documents` row has that `source_path` / `chunk_index` / `title` / `content`
- And `metadata` is exactly `{"repo": "pydantic/pydantic", "kind": "markdown"}`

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

**Scenario: A previously ingested path absent from a later run is kept**
- Given `docs/a.md` and `docs/b.md` already ingested
- When the source yields only `docs/a.md` (no `docs/b.md` and no empty placeholder for it)
- Then `docs/b.md` rows remain
- And `documents_deleted` does not count `docs/b.md`

**Scenario: IngestStats reports upserted and deleted counts accurately**
- Given a first ingest of 2 issues and 3 document chunks
- When a second ingest updates 1 issue, upserts 2 chunks for a path that previously had 3 (deleting 1 stale chunk), and leaves the other issue unchanged
- Then `IngestStats` on the first call reports `issues_upserted=2`, `documents_upserted=3`, `documents_deleted=0`
- And `IngestStats` on the second call reports `issues_upserted=2` (both issues processed, including the unchanged one), `documents_upserted=2`, `documents_deleted=1`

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
- And `issues_upserted` is `1`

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
- And `resolution_summary` is `""`
