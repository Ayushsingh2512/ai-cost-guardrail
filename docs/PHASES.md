# Delivery log

## Phase 0 · Plan
Captured both existing frontends. Reviewed gateway routes, accounting, model dependencies, migration chain, service configuration and browser entry points. Verified the initial migration head and local Docker engine availability. Implementation and integration checks follow.

## Phase 1 · Hosted API
Added Alembic revision b7128810c002, accounts, membership checks, credential custody, tenant reads, plan enforcement, alerts, Checkout and webhook handling. Migrated a fresh pgvector database. With development routes explicitly enabled, 384 pytest checks passed including a production 404 check and signed fixture replay. Initial failures for test environment and validation order were resolved. External GitHub, Stripe and SMTP flows, concurrency hardening and full route coverage remain release gates.

## Phase 2 · Console
Moved account and organisation workflows to /app, added onboarding and isolated the explicitly labelled sandbox. Generated the hosted OpenAPI snapshot. Typecheck, production build and three decimal/forecast tests passed. Browser verification follows in Phase 5. Ledger pagination currently fetches all pages for local sorting, which needs load testing at higher volumes.

## Phase 3 · Public site
Kept the scroll scene, deferred WebGL until after paint and added entry points into signup, login and demo. Generated public pages, draft legal notices, sitemap and social PNGs. Production build and scenario test passed. Owner-supplied URLs, legal review, browser and Lighthouse checks remain.

## Phase 4 · Operations
Added container builds, private services, proxy routing, CI checks, deployment and incident procedures. Compose configuration validated. The full image build and service acceptance run are tracked in Phase 5. Cloud deployment, DNS, secrets, external services and a backup restoration exercise remain operator work.

## Phase 5 · Local acceptance and hardening

Tightened tenant switching and webhook processing, upgraded dependencies, added database connection checks, bound email verification to the signup browser and preloaded fonts. Added an isolated Compose journey to CI.

The final backend run passed 388 tests with 14 warnings. Ruff lint and formatting passed. Gitleaks reported no leaks across 79 commits before the documentation wrap-up.

- Fresh Alembic upgrade to b7128810c002 on disposable PostgreSQL with pgvector. Tests use a separate Redis instance. Both frontend typechecks and builds passed, along with three dashboard Vitest cases and one site case. Local npm and Python dependency audits reported no known vulnerabilities after upgrades. The product branch history was scanned with Gitleaks. The exact historical false positive for Stripe's idempotency parameter is recorded in .gitleaksignore.
- The local Edge journey exercised signup, console mail verification, provider and gateway keys, a metered stub chat, ledger, a forced quota limit, a signed Stripe subscription fixture with replay, restored access and logout. Keyboard checks covered signup, login and playground focus. Main-page axe checks passed. These checks do not establish WCAG conformance or the time a new customer takes to onboard.
- Reviewed 28 routes in light and dark at 390 and 1440 pixels. Mobile Lighthouse on local static builds scored Docs 94, Contact 100, Security 99, Privacy 92, Terms 92, DPA 99, Status 100, Changelog 100 and Acceptable Use 100. Pricing and About improved from 76 and 89 to 100 each after font preloading. Home scored 68 initially and 58 on rerun with 3,980 ms total blocking time. Profile 3D startup on physical phones. These single-run measurements varied with machine load.

### Before allowing customer traffic

- Exercise real Stripe sandbox Checkout and Portal, GitHub, SMTP delivery and recovery, Gemini and monitoring. Test duplicate checkout, delayed or conflicting events, cancellation during account deletion and paid recovery. Confirm the five-minute target with new users.
- Expand endpoint-specific tests and response schemas. Review session replay, role changes, invitations, account erasure and tenant isolation independently. Test concurrent reservations spanning UTC month rollover, provider outage isolation, alert retries after worker interruption and large ledgers. Review application and proxy log redaction in the deployed environment.
- Run hosted CI, manual assistive technology testing, backup restoration and the remaining [launch checklist](TODO-BEFORE-LAUNCH.md). Local tests use disposable data and no real payments.

### Final Compose run
The rebuild, migration and readiness probe passed. The proxy returned temporary 502 responses for about two minutes during cold startup. Increased the CI readiness retry window. The final Edge journey passed in 32.1 seconds (50.5 seconds with runner startup). This measures scripted actions with fixtures.

## Gaps P0 · Accounting, content safety and telemetry

Added tenant-serialized reservation recovery, provider-dispatch tracking, credential and PII handling, bounded RAG evidence, injection flags and audit events, protected Prometheus metrics and opt-in OTLP tracing. The smoke runner is manual. Live smoke was not run because no Gemini key was available. Deployment verification against an external metrics or trace collector remains pending. The heuristic matched four of four adversarial fixtures. This is a small regression dataset.

Apply Alembic revision e5cb3cb04088 before upgrading the API and worker. Reservation recovery defaults on, and the hosted provider timeout defaults to 120 seconds per SDK request. Incomplete chat usage now returns 502 with an estimated settlement. The RAG response adds injection and PII category arrays. The evidence framing increments the prompt version to rag-grounded-v2. Credential handling defaults to redact and injection detection defaults to log_only. PII is off by default. See [reservation upgrade instructions](RESERVATIONS.md) and [content settings](CONTENT-SAFETY.md).

The full P0 backend run passed 427 tests. The three focused tenant audit, tenant-specific PII and metrics access checks also passed. Ruff and Pyright on the new modules passed. The repository-wide exploratory Pyright run reported 18 diagnostics, including unresolved imports and existing annotations.

## Gaps P1 · Shared limits and provider boundary

Moved the hosted Gemini chat breaker to Redis with a leased probe and local fallback. Added plan-based tenant and key limits with an atomic Redis operation, and bounded Redis socket calls. Wrapped Gemini SDK operations and usage reporting behind an adapter. Gateway accounting remains synchronous. Alert delivery and stale reservation recovery run in the worker. A second provider and scheduled rollups were deferred because the current scope has no demonstrated need for either.

All 433 backend tests passed, including concurrent Redis admissions and limiter requests, an expired and stale probe, and Redis failure. Ruff and targeted Pyright passed. Both frontend typechecks passed, with the site checked using a fresh dependency tree outside its locked working directory.

The default breaker backend is Redis. Per-key limits now apply to gateway API keys, and paid plans have higher tenant limits. The response shapes are unchanged. No database migration is required. Upgrade gateway instances together as described in SHARED-LIMITS.md.

## Gaps P2 · Evaluation and vector search

Added validated review export and import, separate correctness and citation-support labels, a development-set comparison command and an explicit optional model judge. The deterministic comparison ran both configurations on the same 20 development questions. The review export and judge fixture passed. The live smoke, live judge and frozen test split remain pending.

Exact pgvector search exceeded the 100 ms p95 target on three synthetic corpus sizes. The optional HNSW migration applied on PostgreSQL 17.11 with pgvector 0.8.7. In the paired 10,000-vector run, HNSW achieved 223.462 ms p95 and 91.33% recall at five. Exact search stays the default, and caching is deferred. Apply f0b786da1922 to build the index and review [build settings, benchmark data and the opt-in procedure](VECTOR-BENCHMARK.md). The public API shape is unchanged.

Final backend Pyright passed after small typing fixes in account responses, document extraction and telemetry and returning the affected ID from the existing membership and webhook statements. Both frontend typechecks passed. The trace fixture checks request correlation and rejects exception text in exported span events.

The final backend suite passed all 440 tests with 18 dependency and framework deprecation warnings. Ruff, Compose configuration validation, and redacted secret scans of the earlier gap commits and staged P2 changes passed.
