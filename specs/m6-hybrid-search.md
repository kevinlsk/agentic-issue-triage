## Technical Constraints
- Depends on: M3, M5. Owns: `src/issue_triage/search.py`, `tests/test_search.py`, `tests/fixtures_m6.py`. M3 is a **direct** dependency (not only via M5): `hybrid_search` takes `query_embedding` produced by M3 `EmbeddingProvider.embed`.
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m6.py` or fixtures local to `tests/test_search.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- Python 3.12 package `issue-triage` exposes `hybrid_search(conn, *, table, query_text, query_embedding, metadata_filter=None, limit=10, candidate_k=50, rrf_k=60) -> list[SearchHit]` over M1 `historical_issues` and `documents` (`vector(1024)` HNSW cosine + generated `tsvector` GIN). Tests seed rows via M5 `ingest_corpus` or equivalent SQL using M3 `DeterministicEmbeddingProvider`.
- Reciprocal Rank Fusion uses `rrf_score = 1/(rrf_k + rank_vec) + 1/(rrf_k + rank_text)` for rows present in both candidate lists; a missing list contributes `0`. Default `rrf_k` is `60`. Vector order is `embedding <=> query_embedding` (rank `1` = nearest). Text order is `tsv @@ plainto_tsquery('english', query_text)` sorted by `ts_rank_cd` descending (rank `1` = highest). Optional `metadata_filter` is applied as JSONB containment `metadata @> :filter` on both lists.
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Hybrid Search & Metadata Filtering

**Scenario Outline: RRF score matches the closed-form fusion on both tables**
- Given a migrated database with at least three `historical_issues` rows and three `documents` rows whose titles/bodies make one row clearly nearest in vector space and also the top lexical hit for the query
- When `hybrid_search` is called on `<table>` with `rrf_k=60` and a query that places that row at vector rank `V` and text rank `T`
- Then that hit's `rrf_score` equals `1/(60 + V) + 1/(60 + T)` within `1e-9`
- And `vector_rank == V`, `text_rank == T`, `cosine_distance` is set, and `ts_rank` is set

**Examples:**

| table |
| --- |
| `historical_issues` |
| `documents` |

**Scenario: Vector-only and text-only membership contribute a single RRF term**
- Given a row that appears in the vector candidate list at rank `V` and not in the text list
- And a row that appears in the text list at rank `T` and not in the vector list
- When `hybrid_search` returns both
- Then the vector-only hit has `text_rank is None`, `ts_rank is None`, and `rrf_score` equal to `1/(rrf_k + V)` within `1e-9`
- And the text-only hit has `vector_rank is None`, `cosine_distance is None`, and `rrf_score` equal to `1/(rrf_k + T)` within `1e-9`

**Scenario: Ties break by id ascending**
- Given two rows that receive the identical `rrf_score` (seeded so both lists assign them the same ranks, or one list is empty for both)
- When `hybrid_search` is called
- Then the hit with the lexicographically smaller UUID `id` appears first

**Scenario: Results are truncated to limit**
- Given more than 3 fused candidates
- When `hybrid_search` is called with `limit=3`
- Then exactly 3 hits are returned
- And they are the 3 highest `rrf_score` rows (id-asc as the tie-break)
- And no hit beyond rank 3 in that order is included

**Scenario: JSONB metadata containment matches a subset**
- Given rows with `metadata` `{"repo": "pydantic/pydantic", "kind": "issue"}`, `{"repo": "pydantic/pydantic", "kind": "markdown"}`, and `{"repo": "other/other", "kind": "issue"}`
- When `hybrid_search` is called with `metadata_filter={"repo": "pydantic/pydantic"}`
- Then only the two `pydantic/pydantic` rows can appear
- And extra keys on a stored document do not prevent a match (`@>` containment)

**Scenario: A metadata filter that matches nothing returns an empty list**
- Given rows whose metadata does not contain `{"topic": "no-such-topic"}`
- When `hybrid_search` is called with that filter
- Then the result is `[]`
- And no exception is raised

**Scenario: An empty-object metadata filter does not restrict rows**
- Given several rows with non-empty metadata
- When `hybrid_search` is called with `metadata_filter={}`
- Then the same ids are eligible as with `metadata_filter=None`

**Scenario: A lexical miss still returns vector-only hits**
- Given a row whose embedding is near the query embedding and whose `tsv` does not match `plainto_tsquery('english', query_text)` (a seeded lexical miss)
- When `hybrid_search` is called
- Then that row is present with `text_rank is None` and `vector_rank` set
- And `rrf_score` equals `1/(rrf_k + vector_rank)` within `1e-9`

**Scenario Outline: Empty or stopword-only query_text falls back to vector candidates without a SQL error**
- Given a non-empty table and a valid `query_embedding`
- When `hybrid_search` is called with `<query_text>`
- Then no database error is raised (`plainto_tsquery` producing an empty `tsquery` must not 500)
- And hits come from the vector candidate list (`vector_rank` set, `text_rank is None`)

**Examples:**

| query_text |
| --- |
| `""` |
| `" "` |
| `"the and or"` |
| `"a an the"` |

**Scenario: An empty table returns an empty list**
- Given `historical_issues` and `documents` contain no rows
- When `hybrid_search` is called on either table
- Then the result is `[]`

**Scenario: An unsupported table name is rejected cleanly**
- Given a migrated database
- When `hybrid_search` is called with `table` equal to `"tickets"`, `"triage_jobs"`, or any name other than `"historical_issues"` or `"documents"`
- Then a clear domain error is raised before SQL is executed
- And the result is not a raw `UndefinedTable` / programming error from PostgreSQL

**Scenario: SearchHit fields are populated from the source table**
- Given a matching `historical_issues` row and a matching `documents` row
- When `hybrid_search` is called on each table
- Then each hit exposes `id`, `title`, `content` (issue `body` or document `content`), `rrf_score`, `vector_rank`, `text_rank`, `cosine_distance`, `ts_rank`, and `metadata`
- And `content` for issues is the issue `body`, not the title

**Scenario: candidate_k bounds each list before fusion**
- Given 10 rows and a query that would rank all of them in at least one list
- When `hybrid_search` is called with `candidate_k=3` and `limit=10`
- Then no hit has `vector_rank > 3` or `text_rank > 3`
- And rows that were outside both top-3 lists are absent even if `limit` would allow them

**Scenario: candidate_k larger than the table is not an error**
- Given 2 rows
- When `hybrid_search` is called with `candidate_k=50`
- Then at most 2 hits are returned

**Scenario: A wrong-dimension query embedding is rejected**
- Given a 3-float query embedding
- When `hybrid_search` is called
- Then a clear domain error or PostgreSQL `DataError` is raised
- And the caller does not receive a partial / silently compared result

**Scenario: limit less than 1 is rejected**
- Given a non-empty table
- When `hybrid_search` is called with `limit=0` or `limit=-1`
- Then a clear domain error is raised
- And no SQL error leaks to the caller
