# Gateway gaps plan

## P0

| Item | Starting state | Design and files | Verification |
| --- | --- | --- | --- |
| Reservations | Chat and RAG commit reservations before provider calls. RAG retains incomplete usage, and request settlement has no replay guard. | Add dispatch and reconciliation markers, tenant-first locking, terminal-state checks and a bounded recovery job. Touch the usage model and service, migration, chat, RAG accounting, Compose and reservation runbook. | PostgreSQL crash, incomplete metadata, competing sweepers, request settlement race and replay tests. |
| Secrets | Eval reports scrub some patterns. Gateway calls and diagnostics have no common scrubber. | Add shared detectors and diagnostics scrubbing in app safety, chat and RAG. Keep secrets out of stored text and error telemetry at every mode. | Pattern and near-miss cases plus captured request, log and persistence checks. |
| Live smoke | CI uses provider stubs. Existing ingest/query code can operate against pgvector. | Add an explicitly invoked smoke runner and isolated workflow with environment-only credentials, disposable tenant and controlled failure fixtures. | Check answers, citations, timing, accounting and cleanup. Report the live portion pending until run with authorised credentials. |
| Prompt injection | RAG has separate system instructions and numbered evidence. Raw passages can imitate control markup. | Bound and delimit passages in generation. Screen query and passages in pipeline, add metadata and audit events without raw evidence. | Adversarial fixture corpus and measured detection rate. |
| PII | No gateway detector. | Add locale-selectable detectors and tenant settings, and integrate at the shared text boundaries. | Luhn, regional identifiers, negative cases and tenant policy isolation. |
| Production routes | Hosted routers are mounted and development routes are gated in app/main.py. | Keep the explicit gate and document the hosted API and proxy routing in README. | Strengthen gating and isolation coverage for changed routes. |
| Telemetry | app/safety.py emits access events and supports optional Sentry. The pipeline records internal timings. | Add bounded-label metrics, opt-in OpenTelemetry and JSON access fields around gateway stages. | Disabled/protected endpoint, error accounting and trace propagation tests. |

Live smoke status is pending. This environment has no Gemini API key. The supplied runner uses real embeddings and generation for the answered case, real embeddings for empty retrieval, and controlled generation outcomes for blocked, timeout and provider error.

## P1

| Item | Starting state | Design and files | Verification |
| --- | --- | --- | --- |
| Circuit breaker | app/services/circuit_breaker.py holds local state. | Add Redis state transitions using Redis time and a leased half-open probe, with isolated local fallback. | Multiple instances and Redis failure. |
| Rate limits | app/services/guardrail.py uses Redis counters. Hosted quotas use SQL. | Keep SQL quotas fail-closed. Audit Redis atomicity, use server time and add plan-based key and tenant limits. | Shared Redis concurrency, expiry and outage. |
| Provider boundary | Gemini is called directly from chat and RAG. | Introduce provider operations and Gemini adapter. Defer a second live provider until the accounting contract is proven with a test adapter. No provider routing or fallback. | Error mapping and existing Decimal accounting regressions. |
| Request path | Alerts have a worker. Reservation settlement is synchronous. | Sweep stale reservations in the worker. Keep reservation and settlement committed synchronously. Assess rollups after measuring read load. | Worker restart and accounting invariants. |

## P2

| Item | Starting state | Design and files | Verification |
| --- | --- | --- | --- |
| Evaluation | evals contains datasets, retrieval calibration and reports. | Add validated, attributed review files, separate citation validity and support, paired comparison and optional recorded judge configuration. Document the frozen split policy. | Invalid import, repeated IDs, unsupported citations and deterministic report tests. Hold out test results until configuration is frozen. |
| Vector search | Tenant-scoped exact pgvector search in app/rag/retriever.py. | Benchmark seeded synthetic vectors with exact baseline and document latency and recall. Add a tunable HNSW migration only if the exact baseline misses the stated target. | Repeat benchmark across several sizes and report any ANN recall against exact search. |
| Semantic cache | No cache. | Defer semantic reuse because similarity alone cannot establish answer equivalence, and result reuse also requires policy, evidence and document-version invalidation. Record the design constraints in docs/CACHING.md. | Any implementation requires tenant isolation, invalidation and near-duplicate correctness tests. |

## Completion and deferrals

- **P0.** Added recovery, content handling, route verification, telemetry and the manual smoke runner. Verified the local paths with disposable PostgreSQL, Redis and controlled providers. Live smoke and delivery to an external trace collector are pending because neither a Gemini credential nor an authorised collector endpoint was available. No claim of comprehensive detection or compliance is made.
- **P1.** Shared breaker, plan limits and the Gemini boundary passed concurrency and fallback checks. A second provider is deferred until a validated pricing and usage contract exists for an additional provider. Monthly enforcement and settlement stay synchronous. No asynchronous rollup was added because the audit did not establish a read-volume problem.
- **P2.** The human review workflow, deterministic development comparisons and model-judge fixture passed. Live judging is pending without Gemini credentials. The live held-out split remains pending because the retrieval and generation settings have yet to be frozen. Exact vector search missed the p95 target, so the HNSW migration and opt-in query mode were added. The measured 10,000-row recall and latency support keeping exact search as the default. Semantic caching is deferred for correctness as described in [CACHING.md](CACHING.md).
