### Technical Constraints
- Pure Python 3.12 (`httpx` added to runtime dependencies in `pyproject.toml`; no database or embedding calls in M2).
- Checked-in representative fixture corpus under `tests/fixtures/` (`issues.json` + nested `docs/**/*.md`).
- All tests run 100% offline using `httpx.MockTransport`, an injectable sleeper, and an injectable clock—zero real GitHub calls or real sleeps.
- Update `ROADMAP.md` in the M2 PR to mark M2 complete.
- Zero comments and zero docstrings in code.

### Feature: Label Taxonomy & Markdown Chunking

**Scenario Outline: Label taxonomy mapping resolves priority, casing, and unknown labels**
- Given a list of GitHub issue labels `<labels>`
- When mapped to a triage category
- Then the highest-priority matching `<category>` is returned (case-insensitive, surrounding whitespace ignored)

| labels | category |
| --- | --- |
| `["bug V2", "topic-json schema"]` | `json_schema` |
| `["  Topic-JSON Schema  "]` | `json_schema` |
| `["bug V2", "topic-mypy plugin"]` | `type_checking` |
| `["topic-type assignability"]` | `type_checking` |
| `["topic-serialization"]` | `serialization` |
| `["topic-validators-serializers"]` | `serialization` |
| `["topic-performance"]` | `performance` |
| `["feature request", "documentation"]` | `documentation` |
| `["bug V2"]` | `bug` |
| `["relnotes-fix"]` | `bug` |
| `["feature request"]` | `feature_request` |
| `["question", "pending"]` | `other` |
| `[]` | `other` |

**Scenario Outline: Resolution summary extraction**
- Given an issue body `<body>`
- When its resolution summary is extracted
- Then `<expected>` is returned (first non-empty paragraph truncated to 240 characters, or empty string when blank)

| body | expected |
| --- | --- |
| `"\n\nFirst paragraph.\n\nSecond paragraph."` | `"First paragraph."` |
| `"x" * 300` | `"x" * 240` |
| `""` | `""` |
| `"   \n\t  "` | `""` |

**Scenario: Markdown heading split and title extraction**
- Given a Markdown document with a top-level `# Title` and multiple `##` / `###` sections
- When chunked
- Then every chunk uses the `#` heading text as `title`, sections split at level 2–6 headings, and `chunk_index` increments sequentially from `0`

**Scenario: Markdown document with no top-level heading falls back to file stem**
- Given a Markdown document at `docs/concepts/validators.md` with no `# ` heading
- When chunked
- Then chunks use `"validators"` as `title`

**Scenario: Long Markdown section splits on blank lines with overlap**
- Given a Markdown section exceeding 1,500 characters separated by blank lines
- When chunked
- Then each resulting chunk is at most 1,500 characters and consecutive windows share up to 120 characters of overlap

**Scenario: Unbreakable block exceeding 1,500 characters wraps cleanly**
- Given a single Markdown code block or paragraph exceeding 1,500 characters with no blank lines
- When chunked
- Then it is split into chunks each at most 1,500 characters with 120-character overlap without dropping text or hanging

**Scenario: Empty or whitespace-only Markdown produces no chunks**
- Given a Markdown document containing only whitespace or empty sections
- When chunked
- Then an empty list of chunks is returned

### Feature: Corpus Sources (Fixture & GitHub)

**Scenario: Fixture corpus loads issues and nested Markdown offline**
- Given a fixture directory containing `issues.json` (including an issue with `body: null`) and nested `docs/**/*.md` files
- When the fixture corpus source is read
- Then all issues (with `body: null` normalised to `""`) and all `.md` files are yielded with zero HTTP requests

**Scenario: Fixture corpus with missing or empty docs directory yields no docs**
- Given a fixture directory with `issues.json` and no `docs/` directory
- When `markdown_documents()` is iterated
- Then an empty sequence is returned without error

**Scenario: GitHub source paginates closed issues, discards PRs, and normalises null bodies**
- Given paginated GitHub `/issues` responses linked via `Link: <...>; rel="next"` containing real issues (including `body: null`) and pull-request items (`pull_request` key present)
- When `closed_issues()` is iterated
- Then all pages are followed, pull requests are discarded, and `body: null` is normalised to `""`

**Scenario: GitHub source recursively fetches nested Markdown docs only**
- Given a GitHub `/contents/docs` tree with nested directories, `.md` files, and non-`.md` files (plus an empty subdirectory)
- When `markdown_documents()` is iterated
- Then only `.md` files are downloaded and yielded with their repository-relative `source_path`

**Scenario Outline: GitHub source retries rate-limit responses via injectable sleeper**
- Given a first GitHub response with `<status>` and `<headers>` followed by a `200` response
- When the GitHub corpus source fetches with an injectable sleeper and clock
- Then the sleeper is called with `<expected_sleep>` seconds and the request succeeds on retry

| status | headers | expected_sleep |
| --- | --- | --- |
| `429` | `{"Retry-After": "7"}` | `7.0` |
| `403` | `{"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "<now + 12>"}` | `12.0` |

**Scenario: GitHub source raises after 5 consecutive rate-limit responses**
- Given GitHub always responds with HTTP `429` and `Retry-After: 0`
- When the GitHub corpus source fetches
- Then an error is raised after 5 attempts

**Scenario: GitHub source fails immediately on non-rate-limit errors**
- Given GitHub responds with HTTP `403` (without `X-RateLimit-Remaining: 0`), `404`, or `500`
- When the GitHub corpus source fetches
- Then an error is raised on the first attempt without sleeping or retrying
