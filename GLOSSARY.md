# Glossary

Canonical domain vocabulary for [`ROADMAP.md`](ROADMAP.md) and every behaviour spec in [`specs/`](specs/). Scenario titles and `Given` / `When` / `Then` steps use the **Term** column. `## Technical Constraints` may still name concrete classes, test doubles, protocols, and SDKs. Code, JSON, and enum identifiers stay unchanged (`dead_letter`, `in_progress`, `drafted_reply`, `search_docs`).

Prose is British English (`en-GB`). Identifiers keep their original spelling.

## Actors

| Term | Meaning | Avoid |
| --- | --- | --- |
| submitter | Person or client that submits a ticket for triage. | user (when the ticket author is meant), caller (bare), customer |
| API client | HTTP client that calls ticket, health, or lookup routes. | consumer, requester |
| demo user | Person operating the ticket submission and trace view, or the eval metrics view. | end-user, operator (bare) |
| triage worker | Process that claims a triage job, runs the tool-calling loop, and completes, fails, or escalates the job. | consumer, background runner, bare worker, job runner |
| embedding model | Component that turns text into a 1024-dimensional unit vector. | fake embeddings, DeterministicEmbeddingProvider, EmbeddingProvider, embedding provider, Bedrock embeddings (in scenarios) |
| triage model | Component that classifies a ticket, may request tools, and returns structured triage output. | fake provider, FakeTriageLLMProvider, TriageLLMProvider, LLM, provider, Bedrock Converse, Converse, model (bare) |
| judge model | Component that scores groundedness of a drafted reply against retrieved titles. | FakeJudgeProvider, LLM-as-judge provider, judge provider, LLM judge |
| GitHub | Upstream source of closed issues and `docs/` Markdown for the corpus. | GitHub API (as the actor), origin |
| human reviewer | Person who inspects an escalated ticket after guardrails fire. | operator, on-call, moderator |
| eval harness | Offline runner that loads the golden dataset, scores each case, and writes the eval report. | evaluator (bare), scorer process, fake worker |
| regression gate | CI check that fails a change when golden-eval metrics miss their thresholds. | eval CI, quality gate (bare) |
| benchmark runner | Command that seeds a deterministic corpus and writes query-plan evidence. | profiler, EXPLAIN script |

## Entities & Artefacts

| Term | Meaning | Avoid |
| --- | --- | --- |
| ticket | Submitted issue awaiting or undergoing triage: title, body, metadata, and idempotency key. | case, request, GitHub issue (for a submitted ticket) |
| triage job | Queue row bound 1:1 to a ticket, carrying status, retries, lease, and last error. | task, message, SQS job, work item |
| triage result | Schema-validated outcome stored for a ticket: category, priority, confidence, citations, drafted reply, escalation flag, trace, and usage. | prediction, LLM output, model response (as the stored artefact) |
| historical issue | Closed GitHub issue ingested into the corpus for similar-issue search. | past issue, old ticket, closed ticket, prior issue |
| document chunk | Ordered slice of a Markdown document stored for documentation search. | doc fragment, passage (bare), page |
| Markdown document | Source `docs/` file that is chunked before ingest. | markdown file (when the corpus artefact is meant), doc page |
| corpus | Combined set of historical issues and document chunks used for retrieval and eval. | dataset (when the search corpus is meant), knowledge base |
| fixture corpus | Checked-in representative issues and nested Markdown used offline. | mock corpus, sample dump |
| corpus source | Reader that yields GitHub issues and Markdown documents from the fixture corpus or from GitHub. | fetcher (bare), loader, mock source |
| guardrail | Input or output check that redacts PII, detects prompt injection, strips unknown citations, or escalates low-confidence results. | safety filter, policy, hook |
| injection classifier | Deterministic pre-triage-model check that flags prompt injection on redacted title and body. | jailbreak detector, prompt guard, LLM classifier |
| error envelope | Structured API error payload `{ "error": { "code", "message", "field" } }` for conflict, not found, not ready, or validation failure. | error string, ad-hoc JSON, exception body |
| GitHub issue | Issue record fetched from GitHub, including labels, body, and closed timestamp. | ticket (for a corpus issue), PR (pull requests are discarded) |
| GitHub label | Label string on a GitHub issue, mapped onto the triage taxonomy. | tag, category (before mapping) |
| triage category | One of the eight taxonomy classes: `bug`, `feature_request`, `documentation`, `json_schema`, `type_checking`, `performance`, `serialization`, `other`. | label, class (bare), intent |
| eight-class taxonomy | The closed set of triage categories used by mapping, results, and eval. | label set, ontology |
| resolution summary | First non-empty paragraph of an issue body, truncated to 240 characters. | abstract, excerpt (bare) |
| embedding | 1024-dimensional unit vector stored on a historical issue or document chunk, or produced for a query. | vector (bare, when the stored embedding is meant), fake embedding |
| query embedding | Embedding of the search query text, supplied to hybrid search. | query vector (bare) |
| search hit | Ranked retrieval row with id, title, content, scores, ranks, and metadata. | result row, document (bare) |
| citation | Structured reference `{id, source_type, title, snippet}` copied from a search hit that appeared in the tool loop. | source, reference (bare), fabricated id |
| snippet | Citation excerpt copied from search-hit content, truncated to 240 characters. | preview, blurb |
| drafted reply | Human-readable reply text stored on the triage result. | completion, LLM reply, generated answer |
| execution trace | Ordered list of tool and triage-model steps with names, arguments, timings, and errors. | OTel trace (M13 reads stored `trace`, not spans), log |
| usage | Token counts, model id, and estimated cost stored on the triage result. | billing, invoice |
| unit-price table | Checked-in mapping from model id to input/output USD per 1k tokens. | pricing API, rate card (bare) |
| estimated cost | USD cost derived from usage and the unit-price table. | spend, bill |
| idempotency key | Client-supplied key that makes ticket submit replay-safe. | request id, dedupe key |
| metadata | JSON object stored on tickets, historical issues, and document chunks; also the hybrid-search containment filter. | tags, extra fields |
| source path | Repository-relative path of a Markdown document. | filename (bare), url |
| chunk index | Zero-based order of a document chunk within its source path. | page number, offset |
| raw labels | JSON array of GitHub labels preserved on a historical issue. | tags |
| claim lease | Ownership of an `in_progress` triage job, recorded as `claimed_by` and `claimed_at`. | lock (bare), reservation |
| worker id | Stable identifier of the triage worker that holds a claim lease. | consumer id, runner name |
| last error | Latest failure message stored on a triage job. | exception dump, stack |
| retry count | Number of failed or reclaim attempts recorded on a triage job. | attempt (bare) |
| max retries | Upper bound on retry count before a job is dead-lettered. Default `3`. | retry limit (when the field is meant) |
| available at | Instant from which a `pending` or `failed` job may be claimed. | schedule time, delay |
| backoff | Delay applied after `fail` before the job becomes claimable again. | sleep, cooldown (bare) |
| claim timeout | Lease duration after which a stale `in_progress` job may be reclaimed. Default `300` seconds. | visibility timeout, heartbeat |
| batch size | Maximum number of jobs returned by one claim. | page size, limit (when claiming) |
| ingest stats | Counts of issues upserted, document chunks upserted, and stale chunks deleted in one ingest run. | import report |
| metadata filter | JSONB containment filter applied to both hybrid-search candidate lists. | WHERE clause, tag filter |
| RRF score | Reciprocal Rank Fusion score combining vector rank and text rank. | blended score, hybrid rank (bare) |
| candidate list | Top-`candidate_k` vector or text rows before fusion. | shortlist, ANN results (bare) |
| tool | Named retrieval action exposed to the triage model: `search_docs` or `search_similar_issues`. | function, plugin, Converse toolUse |
| tool result | Payload returned to the triage model after a tool call, including structured errors. | function output, toolUse result |
| schema-valid envelope | Triage result that satisfies the stored JSON contract, including escalated fallbacks. | dummy result, placeholder JSON |
| PII | Personal or secret material in a ticket title or body: email, phone, card, access key, token. | sensitive data (bare), secrets (when PII is meant) |
| prompt injection | Ticket text that tries to override triage instructions or extract hidden context. | jailbreak, adversarial prompt (bare) |
| redaction placeholder | Token that replaces PII, such as `REDACTED_EMAIL` or `REDACTED_SECRET`. | mask, asterisks |
| confidence | Triage-model certainty in `[0.0, 1.0]` stored on the triage result. | probability, score (bare) |
| confidence threshold | Minimum confidence that does not by itself escalate. Default `0.5`. | cutoff, TRIAGE_CONFIDENCE_THRESHOLD (in scenarios) |
| priority | Triage urgency: `critical`, `high`, `medium`, or `low`. | severity, P0 |
| golden dataset | Checked-in 30–50 eval cases with expected category and escalation. | test set, fixtures (when the golden file is meant) |
| golden case | One golden-dataset row: id, title, body, expected category, expected escalated flag. | example, sample ticket |
| adversarial case | Golden case tagged for injection, PII, hallucinated citations, or low confidence. | attack case, red-team ticket |
| eval report | JSON and Markdown artefacts of one eval run, including aggregate metrics and per-case rows. | dashboard dump, latest.json (as the domain name) |
| eval metrics | Aggregate scores: schema validity, routing accuracy, routing macro-F1, citation existence, guardrail catch rate, groundedness, p95 latency, average cost. | KPIs, quality numbers |
| schema validity | Fraction of eval outputs that pass the triage-result schema. | parse rate |
| routing accuracy | Fraction of eval cases whose predicted category matches expected. | accuracy (bare) |
| routing macro-F1 | Unweighted mean of per-class F1 over the eight-class taxonomy. | F1 (bare) |
| citation existence | Fraction of cited ids that exist in the ingested fixture corpus. | citation precision, grounding (when existence is meant) |
| guardrail catch rate | Fraction of adversarial cases that escalated and did not leak the injected or PII string. | safety score |
| groundedness | Judge-model score for whether a drafted reply uses only retrieved titles. | faithfulness, BLEU |
| p95 latency | Nearest-rank 95th percentile of per-case eval latency in milliseconds. | p99, average latency |
| average cost | Mean of per-case estimated cost in USD. | spend |
| pass flag | Regression-gate boolean `passed` derived from thresholds; absent from the eval-harness report. | green, success bit (bare) |
| sample issue | Canned ticket offered by the demo UI picker. | template, example issue |
| escalation badge | Accessible UI marker shown when a triage result is escalated. | warning icon, flag (bare) |
| live check | Liveness probe that succeeds while the process is running, without touching Postgres. | ping, heartbeat |
| readiness check | Probe that succeeds only when Postgres is reachable. | health (bare), ping |
| span | Named timed operation recorded for a request, claim, search, tool, or triage-model call. | log line, event (bare) |
| metric | Named counter or histogram for latency, claims, tokens, or hit count. | gauge (bare), KPI |
| benchmark report | Checked-in Markdown of `EXPLAIN (ANALYZE, BUFFERS)` plans for hybrid search and claim. | profile, flamegraph |
| query plan | Planner evidence for hybrid search or the claim query. | explain output (bare) |
| network module | Terraform module that provides the VPC and private subnets. | vpc.tf, networking stack |
| database module | Terraform module that provides encrypted private PostgreSQL. | rds.tf, db stack |
| compute module | Terraform module that runs the API service and the triage worker service. | ecs.tf, app stack |
| observability module | Terraform module that wires log groups and OTLP export. | monitoring.tf |
| API service | Deployed HTTP service that accepts tickets and serves lookup and health. | web server, frontend (when the API is meant) |
| worker service | Deployed triage worker that claims jobs from Postgres. | consumer service, SQS worker |
| demo mode | Stack flag that disables RDS deletion protection and the final snapshot for spin-up/tear-down. | destroy mode, unsafe mode |

## States

| Term | Meaning | Avoid |
| --- | --- | --- |
| `pending` | Triage job waiting to be claimed; `available_at` may still be in the future. | queued, waiting, new |
| `in_progress` | Triage job held under a claim lease. | running, processing, locked |
| `completed` | Triage job finished successfully; a triage result may be stored. | done, success, finished |
| `failed` | Triage job failed and may be claimed again after backoff, until max retries. | error, retryable |
| `dead_letter` | Terminal triage job that will not be claimed again. | DLQ, parked, abandoned, dead-letter queue |
| created | Submit outcome: a new ticket and triage job were inserted. | inserted, 201 |
| replayed | Submit outcome: the same idempotency key and payload returned the existing ticket and job. | duplicate, idempotent hit |
| conflict | Submit outcome: the same idempotency key arrived with a different payload. | 409 (as the domain name), mismatch |
| escalated | Triage result flag `escalated=true`; human review is required. | flagged, rejected, handed off |
| not escalated | Triage result flag `escalated=false`. | auto-resolved, clean |
| claimable | Job that claim may return: due `pending`/`failed`, or stale `in_progress` below max retries. | available, ready (for a job) |
| unclaimable | Job that claim must skip: terminal, fresh `in_progress`, or future `available_at`. | blocked, hidden |
| stale lease | `in_progress` claim whose `claimed_at` is older than the claim timeout. | expired lock, orphaned job |
| fresh lease | `in_progress` claim still within the claim timeout. | active lock, live claim |
| terminal | Job in `completed` or `dead_letter`; complete and fail must not mutate it. | closed, final |
| live | Liveness status: the process is running. | up, healthy (when live is meant) |
| ready | Readiness status: Postgres is reachable. | healthy, connected |
| not ready | Readiness failure: Postgres is unreachable. | down, 503 (as the domain name) |
| adversarial | Golden case that must exercise guardrails. | malicious, attack |
| benign | Golden case that is not adversarial. | normal, happy path |
| passed | Regression-gate outcome: every metric meets its floor or ceiling. | green, success |
| gate failed | Regression-gate outcome: at least one metric missed its threshold. | red, broken |
| loading | Demo UI state after submit and before a completed triage card. | spinner, busy (bare) |
| empty state | Demo UI or eval view with no ticket result or no eval run. | blank, missing data |

## Domain Actions

| Term | Meaning | Avoid |
| --- | --- | --- |
| submit | Accept a ticket with an idempotency key and enqueue exactly one triage job. | create, post, enqueue (when submit is meant) |
| claim | Take ownership of claimable triage jobs under `SKIP LOCKED`, setting `in_progress` and the lease. | dequeue, pop, lock, fetch job |
| reclaim | Claim a stale `in_progress` job after the claim timeout, incrementing retry count. | steal, timeout claim, re-lock |
| complete | Mark a claimed job `completed` and clear last error, only for the lease holder. | ack, finish, succeed, close |
| fail | Mark a claimed job `failed` or `dead_letter`, record last error, and apply backoff. | nack, error, reject (when fail is meant) |
| dead-letter | Move a job to `dead_letter` after max retries or a stale lease already at max retries. | park, drop, DLQ |
| escalate | Persist a schema-valid triage result with `escalated=true` for human review. | reject, abort, fail the job |
| ingest | Read a corpus source and upsert historical issues and document chunks. | import, load, sync |
| upsert | Insert or update a corpus row on its unique key without duplicating it. | merge, overwrite (bare) |
| chunk | Split a Markdown document into ordered document chunks with overlap rules. | split, tokenize, paginate |
| embed | Produce embeddings for texts through the embedding model. | vectorise (when embed is the action), encode |
| hybrid search | Fuse vector nearest-neighbour and full-text candidate lists with RRF, optionally filtered by metadata. | semantic search, keyword search, RAG |
| map labels | Resolve GitHub labels to one triage category by taxonomy priority. | classify labels, tag map |
| extract resolution summary | Take the first non-empty body paragraph, truncated to 240 characters. | summarise, abstract |
| fetch corpus | Load fixture issues and Markdown, or paginate GitHub closed issues and docs. | scrape, download (bare) |
| poll | Triage worker iteration that claims and processes available jobs, including the empty-queue no-op. | loop, tick, consume |
| persist | Write a schema-validated triage result for a ticket, idempotent on `ticket_id`. | save, insert (bare), commit output |
| redact | Replace PII in ticket text with a redaction placeholder before the triage model or search. | mask, scrub, sanitise (bare) |
| detect injection | Deterministic pre-triage-model classification of prompt injection on redacted title and body. | jailbreak filter, prompt guard |
| strip citations | Drop citation ids that did not appear in this loop's tool results. | filter sources, validate refs |
| score | Compute per-case and aggregate eval metrics from golden cases and triage results. | grade, judge (when deterministic scorers are meant) |
| evaluate thresholds | Compare eval metrics with floors and ceilings and set the pass flag. | gate, assert metrics |
| benchmark | Seed a deterministic corpus and record query plans for hybrid search and claim. | profile, explain |
| spin-up | Apply the demo stack with local state. | deploy, terraform up (as the domain verb) |
| tear-down | Destroy the demo stack without snapshot or deletion-protection traps. | destroy, terraform down (as the domain verb) |
| retry parse | Ask the triage model once more after invalid JSON or schema, then escalate if still invalid. | re-prompt, regenerate |
| replay | Return the existing ticket and job for a duplicate submit with the same payload. | retry submit, resubmit |
| look up | Fetch one ticket with its job and triage result, or list recent tickets. | get, read, query (bare) |
