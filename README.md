# ai-cost-guardrail

[![Tests](https://github.com/Ayushsingh2512/ai-cost-guardrail/actions/workflows/test.yml/badge.svg)](https://github.com/Ayushsingh2512/ai-cost-guardrail/actions/workflows/test.yml)

An open-source FastAPI gateway for metering LLM calls, enforcing per-organisation budgets and auditing usage. The hosted edition includes a public site, a React console, Gemini credentials supplied by each organisation, and monthly plan enforcement.

**Pre-release.** Start with the [local Compose setup](docs/DEPLOY.md#local-acceptance). The proxy serves the site at `/`, the console at `/app/`, a read-only demo at `/app/demo/` and the API at `/api`. Review [verification results](docs/PHASES.md) and [launch blockers](docs/TODO-BEFORE-LAUNCH.md) before using customer data or accepting payments.

---

## Hosted product

Start with the [authentication setup guide](docs/AUTH-SETUP.md) and [design and provider references](docs/AUTH-PLAN.md). Signup and recovery use browser-bound six-digit email codes. The API accepts the code in the token field. Verify in the same browser. GitHub and Google sign-in require registered OAuth applications. Existing accounts link explicitly in Settings, which also offers email changes and logout on all devices. The public demo remains read-only.

Run Alembic through revision aea475c01ac5 before starting the new API or alerts worker. Existing email links expire on upgrade. Test mode suppresses delivery. Local console mail requires explicit development mode. Only use the mock identity provider override in an isolated browser-test stack.

See the [plan](docs/PLAN.md), [product decisions](docs/DECISIONS.md), [console](dashboard/README.md) and [incident runbook](docs/RUNBOOK.md).

Hosted browser sessions use `/api/auth/*`. The console uses organisation-scoped reporting, keys and settings under `/api`, with billing at `/api/billing`, `/api/checkout`, `/api/portal` and `/api/webhook`. Gateway calls at `/api/v1/chat` and `/api/v1/rag/query` accept gateway API keys and legacy JWTs. The standalone FastAPI routes `POST /token` and `POST /tenants/` exist only with `ENVIRONMENT=development`. They are absent in test and production and are outside the Compose proxy's API routing.

See [reservation recovery](docs/RESERVATIONS.md) and the [remaining work by priority](docs/GAPS-PLAN.md).
Operator settings for [content safety](docs/CONTENT-SAFETY.md) and [telemetry](docs/OBSERVABILITY.md) are documented separately.

## Original gateway engineering notes

The sections below describe the original standalone backend. For current routing, environment settings, service startup and deployment, follow [DEPLOY.md](docs/DEPLOY.md).

<details>
<summary>Standalone architecture and historical development notes</summary>

## What it does

### LLM gateway

- JWT authentication with tenant/user identification
- Per-tenant Redis rate limiting with a distinct `429` response
- Model allowlisting and output-token limits checked before the provider call
- Provider-native input token counting using Gemini `count_tokens`
- Budget reservation **before** LLM generation
- PostgreSQL row locking to prevent concurrent requests from overspending a tenant budget
- Actual-usage settlement after generation
- Reservation refund when actual cost is lower than the reservation
- Reservation adjustment when actual cost exceeds the reservation
- Reservation release when a request fails
- Circuit breaker around the upstream LLM call
- Fail-closed behavior when provider token counting is unavailable
- Explicit upstream timeout handling with `504` responses
- Auditable `usage_records` containing request ID, operation, token usage, reserved/actual cost, and status
- Operation-aware usage accounting with separate `embed` and `generate` operations
- Decimal-based monetary calculations backed by PostgreSQL `NUMERIC(12,6)`
- Development-only token and tenant management endpoints

### RAG foundation

- PDF text extraction with page-level provenance
- Deterministic, structure-aware recursive chunking
- Gemini `gemini-embedding-001` document/query embeddings
- PostgreSQL + pgvector vector storage
- Tenant-scoped document and chunk ownership enforced at the database level
- `vector(768)` embedding storage
- Embedding configuration fingerprints
- Composite tenant/document foreign-key enforcement
- `ON DELETE CASCADE` from documents to chunks
- Provider-independent `ContextPassage` retrieval interface
- Exact cosine-distance retrieval with tenant and fingerprint filtering
- Async grounded generation using the Google GenAI API
- Citation marker validation against retrieved passages
- Provenance tracking for retrieved context sent to the model
- Controlled handling of provider safety blocks and provider failures
- `POST /api/v1/rag/query` API endpoint with authentication, guardrails, request validation, tenant lookup, and response mapping
- Sequential RAG budget reservation and settlement across embedding and generation
- Preflight query token counting using Gemini `count_tokens`
- Automatic reservation release on embedding or generation failure
- Grounded generation cost accounting with prompt token counting and thinking-token awareness

### Intentionally not implemented yet

- Semantic caching
- A second LLM provider beyond the Gemini adapter

---

## Architecture

![Architecture diagram](./docs/architecture_diagram.png)

The diagram represents the current gateway direction. Some broader extensions remain future work.

---

## Core request flow: LLM generation

```text
Client
  │
  ▼
JWT Authentication
  │
  ▼
Tenant / User Identification
  │
  ▼
Guardrails
  ├── Model Policy
  ├── Output Token Limit
  └── Redis Rate Limit
  │
  ▼
Provider Token Counting
  │
  ▼
Cost Reservation
  │
  ▼
PostgreSQL Budget Check + Row Lock
  │
  ▼
Circuit Breaker
  │
  ▼
LLM Provider
  │
  ├───────────────┐
  ▼               ▼
Success         Failure
  │               │
  ▼               ▼
Actual Usage   Release Reservation
  │               │
  └───────┬───────┘
          ▼
    Cost Settlement
          │
          ▼
      Usage Record
          │
          ▼
        Response
```

### Concurrency model

Budget enforcement is backed by PostgreSQL rather than an in-memory counter.

The tenant row is locked during reservation:

```text
Request A ─────┐
               ▼
          Lock tenant
               │
               ▼
          Check budget
               │
               ▼
             Reserve
               │
               ▼
             Commit
               │
               ▼
          Release lock
               │
               ▼
Request B ───────────────────► Lock tenant
                                │
                                ▼
                           Check updated budget
                                │
                                ▼
                               ...
```

This prevents concurrent requests from independently seeing the same remaining budget and both spending against it.

---

## Cost and budget accounting

For the current `/api/v1/chat` flow:

1. Count estimated input tokens using the provider token-counting API.
2. Combine estimated input tokens with the maximum requested output tokens.
3. Calculate the maximum expected cost from model pricing.
4. Lock the tenant row with `SELECT ... FOR UPDATE`.
5. Verify that enough budget remains.
6. Reserve the amount and create a `usage_records` row with `status="reserved"`.
7. Call the LLM through the circuit breaker.
8. Read actual provider usage metadata.
9. Calculate the actual cost.
10. Settle the reservation.

Settlement rules:

```text
actual < reserved  → refund difference
actual > reserved  → charge shortfall
request fails      → release reservation
```

For Gemini thinking models, the billable output usage includes visible output tokens and thinking tokens.

Money is stored using PostgreSQL `NUMERIC(12,6)` and handled using Python `Decimal` rather than floating-point arithmetic.

Upstream provider timeouts are mapped separately from generic provider failures:

```text
provider timeout  → 504
other provider failure → 502
```

This keeps timeout semantics explicit at the API boundary instead of treating every provider failure as the same condition.

---

## Usage accounting model

`UsageRecord` now distinguishes the billable operation associated with a request:

```text
UsageOperation

├── embed
└── generate
```

The uniqueness boundary is:

```text
(request_id, operation)
```

This allows a future RAG request to have one embedding operation and one generation operation under the same request ID without creating duplicate records for the same operation.

The usage service also supports atomic batch reservation for multiple operations under one tenant budget check.

However, the current RAG lifecycle intentionally does **not** use the batch reservation path because the generation cost cannot be known until retrieval has completed and the final generation prompt is available.

The RAG accounting model is therefore sequential:

```text
Embed query
    │
    ▼
Reserve embedding cost
    │
    ▼
Retrieve context
    │
    ▼
Determine final generation prompt size
    │
    ▼
Reserve generation cost
    │
    ▼
Generate response
    │
    ▼
Settle embedding + generation
```

This avoids fabricating generation token estimates before the retrieved context is known.

### Incomplete usage metadata

When a provider returns a successful response but with missing or invalid usage fields (e.g. `prompt_tokens` or `completion_tokens` is `None`), the gateway applies a **fail-closed** policy:

- The generation `usage_record` is **not** settled at zero cost.
- The generation reservation is **preserved** (kept in `"reserved"` status) rather than released.
- `current_spend` retains the reserved amount, so the tenant's effective budget is protected.
- The API responds with **HTTP 502** (`GenerationProviderError`), signalling an upstream fault rather than a client error.
- The embedding `usage_record` is **not** double-released because `release_all()` skips records that are no longer in `"reserved"` status.
- The generation reservation is **not** released by `release_all()` when the preservation flag is set.

The scheduled recovery pass finalizes expired RAG reservations at the reserved amount when dispatch is possible and records the reconciliation reason. Chat settles incomplete usage at the reserved amount before responding with 502. See [reservation recovery](docs/RESERVATIONS.md).

---

## Circuit breaker


The gateway uses a circuit breaker around the upstream LLM call.

```text
CLOSED
  │
  │ repeated failures
  ▼
OPEN
  │
  │ recovery timeout
  ▼
HALF_OPEN
  │
  ├── success ──► CLOSED
  │
  └── failure ──► OPEN
```

The circuit breaker includes a single recovery probe when entering `HALF_OPEN`, preventing multiple concurrent requests from independently probing the failing provider.

Hosted Gemini chat uses a shared Redis breaker with a leased recovery probe and in-memory fallback. See [shared limits and circuit state](docs/SHARED-LIMITS.md).

---

## API failure mapping

| Condition | HTTP response |
|---|---:|
| Missing/invalid authentication or invalid token claims | 401 |
| Invalid request / unsupported model / rejected token limit | 400 |
| Request schema validation failure | 422 |
| Rate limit exceeded | 429 |
| Redis/rate-limiter unavailable | 503 |
| Circuit breaker open | 503 |
| Provider token counting unavailable | 503 |
| Upstream LLM timeout | 504 |
| Other upstream LLM failure | 502 |
| RAG tenant not found | 404 |

---

## RAG workload

The project now contains the core RAG building blocks as well as the first API boundary.

### Current RAG path

```text
PDF
  ↓
Text Extraction
  ↓
Page-Level Provenance
  ↓
Deterministic Chunking
  ↓
Gemini Embeddings
  ↓
PostgreSQL + pgvector
  ↓
Exact Cosine Retrieval
  ↓
ContextPassage[]
  ↓
Grounded Generation
  ↓
Validated Citations
  ↓
RAG API Response
```

### Document storage

Documents are tenant-owned:

```text
tenants
  │
  └── documents
        │
        └── document_chunks
```

A document uses a UUID as its database identity.

A chunk uses an integer primary key while its logical identity is:

```text
(document_id, chunk_index)
```

The database also enforces the ownership relationship using:

```text
(tenant_id, document_id)
        ↓
documents(tenant_id, id)
```

This prevents a chunk belonging to one tenant from being attached to a document belonging to another tenant.

The chunk table stores:

- chunk text
- page provenance
- JSON metadata
- `vector(768)` embedding
- embedding fingerprint

Deleting a document cascades to its chunks.

### Embeddings

The current embedding model is:

```text
gemini-embedding-001
```

with:

```text
768 dimensions
```

Document and query embeddings use the provider's appropriate retrieval task configuration.

The embedding layer also maintains a configuration fingerprint so stored vectors can be associated with the embedding configuration that produced them.

Embedding pricing is represented separately in `CostEngine`, because embedding is a distinct billable operation from text generation.

Query token counts are obtained through the Gemini `count_tokens` API. This is a preflight token count run by the model tokenizer before the embedding call, rather than usage metadata returned in the embedding response (as verified by provider diagnostics, Gemini embedding API responses do not expose usage metadata). The preflight token count is used to reserve budget before calling the provider and is then reused to settle embedding cost, eliminating duplicate tokenizer requests while strictly adhering to the principle against fabricated usage data.

### Chunking

Chunking is deterministic and structure-aware so that the same source text and configuration produce stable chunks.

The current splitter supports configurable chunk size and overlap and preserves page-level provenance from ingestion.

### Retrieval

The retrieval layer is separate from generation and uses a provider-independent `ContextPassage` representation.

The current retrieval strategy is exact nearest-neighbor search using cosine distance in pgvector, with:

- tenant filtering
- embedding fingerprint filtering
- configurable `top_k`
- optional maximum distance filtering
- provenance mapping back to source/page information

HNSW has **not** been added yet. The project will benchmark exact search before introducing approximate nearest-neighbor indexing.

The planned index, only if benchmarking justifies it, is HNSW with:

```text
vector_cosine_ops
```

### Generation

The RAG generation layer is intentionally independent of the vector store. It accepts retrieved evidence through `ContextPassage` and returns a structured `GenerationResult` containing the answer, validated citations, provenance, provider metadata, finish reason, and prompt version.

The generation layer:

- uses the asynchronous Google GenAI API
- refuses to call the LLM when no evidence is available
- treats retrieved document content as untrusted data rather than instructions
- validates citation markers against the passages actually supplied
- records invalid citation markers separately
- distinguishes expected safety blocks from provider failures
- applies a server-side maximum output-token cap

---

## RAG API

The current API boundary is:

```text
POST /api/v1/rag/query
```

The request body is intentionally small:

```json
{
  "query": "What is the refund policy?",
  "top_k": 5
}
```

Tenant and user identity come from the authenticated JWT rather than from the request body.

The current RAG API flow is:

```text
JWT
  ↓
Tenant / User Identification
  ↓
RAG Guardrails
  ├── output-token policy
  ├── model policy
  └── Redis rate limiting
  ↓
Tenant Validation
  ↓
RAGService
  ├── Query Embedding
  ├── Retrieval
  └── Grounded Generation
  ↓
RAGResponse
```

The endpoint is intentionally separated from `/api/v1/chat`.

`/chat` represents the normal LLM gateway path, while `/rag/query` represents the retrieval-augmented workload.

### RAG response

The API returns a structured response containing:

- `status` — request outcome: `"answered"`, `"no_context"`, or `"blocked"`
- `answer` — the grounded response text, or `null` when status is not `"answered"`
- `citations` — validated passage references used to ground the answer
- `top_k` — number of passages requested
- `retrieved_count` — number of passages actually retrieved
- `timings_ms` — per-stage wall-clock timings in milliseconds
- `embedding_tokens` — preflight query token count obtained through Gemini `count_tokens`, reserved before the embedding call and settled into the usage ledger; `null` if no budget was attached
- `request_id` — UUID that correlates this RAG request with its `embed` and `generate` usage records in the ledger
- `total_cost` — total accounted cost for the request (embedding + generation) as a decimal string; `"0.000000"` when no budget was attached

Example shape:

```json
{
  "status": "answered",
  "answer": "The refund window is 30 days.",
  "citations": [
    {
      "ref": ["refund_policy.pdf", 3],
      "source": "refund_policy.pdf",
      "page": 3
    }
  ],
  "top_k": 5,
  "retrieved_count": 1,
  "timings_ms": {
    "embedding": 12,
    "retrieval": 8,
    "generation": 140,
    "total": 160
  },
  "embedding_tokens": 42,
  "request_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "total_cost": "0.000312"
}
```

`total_cost` is serialized as a JSON string by Pydantic v2's default `Decimal` serializer. Its value represents the total accounted cost for the request using the database's six-decimal monetary precision.

`embedding_tokens` reflects the preflight input token count returned by Gemini's `count_tokens` API. It is reserved before the embedding call and then settled into the usage ledger.

---

## RAG service boundaries

The RAG implementation is intentionally split into independent layers:

```text
Ingestion
    ↓
Chunking
    ↓
Embedding
    ↓
Retriever
    ↓
RAGService
    ↓
GenerationService
```

The pipeline orchestrator returns an `RAGAnswer` wrapper containing:

- generation result
- retrieved passage references
- per-stage timings
- embedding token usage when available

The pipeline does not own HTTP concerns, authentication, tenant lookup, rate limiting, or budget accounting.

Those responsibilities belong to the API/orchestration layer.

This separation makes it possible to test the RAG mechanics independently from the HTTP boundary.

---

## Database and migration design

The database uses PostgreSQL with pgvector.

Current vector extension configuration:

```text
pgvector
vector(768)
```

The RAG schema enforces tenant-safe document/chunk ownership at the database layer.

Important integrity rules:

```text
documents

    tenant_id + document_id
          ↓
   document_chunks
```

and:

```text
document deletion
       ↓
chunk deletion
```

The migration history includes:

```text
tenants/users
    ↓
usage_records
    ↓
money → NUMERIC
    ↓
thinking_tokens
    ↓
remove orphaned budget status
    ↓
documents + document_chunks + pgvector
    ↓
usage operation
```

The current usage uniqueness boundary is:

```text
(request_id, operation)
```

The standalone `request_id` index is intentionally not part of the current model because the usage uniqueness boundary is now defined by `(request_id, operation)`.

Migration/model drift can be checked with:

```bash
uv run alembic check
```

The model and migration state are expected to remain aligned without reintroducing the removed standalone request ID index.

---

## Security and trust boundaries

Authentication and tenant identity are derived from JWT claims rather than accepting tenant identity directly from normal request bodies.

Tenant-owned document and chunk relationships are additionally enforced by PostgreSQL constraints.

Retrieved RAG content is treated as untrusted document data rather than instructions to the model.

Citation validation is performed against the actual retrieved passages supplied to generation.

The current development token endpoint and tenant-creation endpoint are intentionally restricted to the development environment and are not mounted in production.

The development tenant endpoint also validates:

- tenant name length
- positive monthly budget
- decimal monetary representation

These endpoints exist to make local development and testing easier. They are not intended to represent the project's final production identity or tenant-management system.

---

## Current status

The gateway currently provides:

- JWT-based tenant/user authentication
- Per-tenant Redis rate limiting
- Model allowlisting and output-token limits
- Provider-based input token counting
- PostgreSQL-backed budget reservation
- Actual usage settlement with refund/overage handling
- PostgreSQL usage auditing
- Circuit breaker protection around LLM generation
- Fail-closed provider token-counting behavior
- Explicit timeout-to-`504` handling
- PostgreSQL + pgvector RAG storage
- Tenant-safe document/chunk ownership
- Deterministic PDF chunking
- Gemini embeddings
- Exact cosine retrieval
- Provider-independent RAG pipeline orchestration
- Grounded generation with validated citations
- RAG API guardrails
- `POST /api/v1/rag/query`
- Operation-aware usage accounting foundation
- `(request_id, operation)` uniqueness boundary
- Atomic batch budget reservation support
- Development-only `/token` and `/tenants/` tooling
- Automated unit, service, database, pipeline, and API tests
- Alembic model/schema drift verification

### Test status

**278 tests passing**

The suite currently covers the gateway, accounting, guardrails, circuit breaker, RAG pipeline, RAG API boundary, tenant-safe schema rules, development-only routes, and migration/model consistency checks.

---

## Implemented

- [x] Project setup and dependency management
- [x] FastAPI application structure
- [x] `/api/v1/chat` endpoint
- [x] JWT authentication with tenant/user identification
- [x] Authentication failure handling
- [x] Model policy and output-token limits
- [x] Redis-backed per-tenant rate limiting
- [x] Redis-unavailable handling
- [x] PostgreSQL tenant/user models + Alembic migrations
- [x] PostgreSQL-backed budget tracking with row-locked reservation
- [x] Provider-native input token counting
- [x] Fail-closed handling for provider token-counting failures
- [x] Model-aware CostEngine
- [x] Gemini thinking-token-aware generation cost calculation
- [x] Embedding cost model in CostEngine
- [x] Reservation/settlement lifecycle with actual usage-based costs
- [x] Reservation settlement when actual cost exceeds the reservation
- [x] Failed-request reservation release
- [x] `NUMERIC(12,6)` money storage with Python `Decimal`
- [x] Circuit breaker: closed/open/half-open
- [x] Single recovery probe protection in half-open state
- [x] Circuit-breaker integration test coverage
- [x] Explicit upstream timeout handling with `504`
- [x] Docker Compose development stack
- [x] Atomic Redis rate limiting using Lua
- [x] PDF text extraction with page-level provenance
- [x] Deterministic structure-aware document chunking
- [x] Gemini `gemini-embedding-001` embeddings
- [x] Async grounded generation
- [x] Numbered citation validation and provenance tracking
- [x] Generation provider error and safety handling
- [x] Server-side generation output-token cap
- [x] PostgreSQL + pgvector RAG storage
- [x] `documents` and `document_chunks` tables
- [x] Tenant-scoped document/chunk ownership
- [x] Composite tenant/document foreign-key enforcement
- [x] Document-to-chunk `ON DELETE CASCADE`
- [x] `vector(768)` embedding storage
- [x] Embedding fingerprint storage
- [x] Exact cosine-distance retriever
- [x] Retrieval tenant/fingerprint filtering
- [x] RAG pipeline service
- [x] RAG API schemas
- [x] `POST /api/v1/rag/query` endpoint
- [x] RAG authentication and guardrail API tests
- [x] RAG tenant-not-found handling
- [x] RAG response mapping tests
- [x] Operation-aware `UsageRecord`
- [x] `(request_id, operation)` uniqueness constraint
- [x] Atomic batch budget reservation in `UsageService`
- [x] RAG schema integrity tests
- [x] Development-only `/token` route
- [x] Development-only `/tenants/` route
- [x] Development tenant input validation
- [x] Development route production-isolation tests
- [x] Alembic schema-drift verification with `alembic check`
- [x] Sequential RAG budget reservation and settlement across embedding and generation
- [x] Preflight query token counting with Gemini `count_tokens` API
- [x] Reuse of preflight query token count between reservation and settlement without duplicate count requests
- [x] Fail-closed handling and error mapping for RAG accounting misconfigurations
- [x] Automatic reservation release on embedding and generation failure paths

---

## Next

The next focus is completing real-dependency validation, failure recovery, and system hardening without inventing inaccurate token estimates.

### RAG integration & smoke testing

- [ ] End-to-end RAG smoke testing with real database boundaries and live provider keys (pending verification with real dependencies)

### Reliability

- [ ] Validate RAG recovery during live provider and database interruptions

### Security

- [ ] Validate hosted authentication and tenant isolation under production deployment conditions

### RAG evaluation

- [ ] Freeze settings and run the live held-out evaluation once
- [ ] Collect human correctness and citation-support labels for live results

### Scale

- [ ] Validate optional HNSW with production-like tenant distributions before enabling it
- [ ] Evaluate semantic caching only after equivalence and isolation can be validated
- [ ] Validate shared Redis protections under deployed traffic and outages

---

## Project structure

### Repository root

```text
ai-cost-guardrail/

├── .env.example
├── .gitignore
├── .python-version
├── alembic/
│   ├── README
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 086da34b695d_add_pgvector_documents_and_chunks.py
│       ├── 3f4fef3dda06_remove_orphaned_budget_status_column.py
│       ├── 40a0497e9652_create_tenants_and_users.py
│       ├── 41f01c67162a_convert_tenant_money_fields_to_numeric.py
│       ├── a593c7273588_add_usage_operation.py
│       ├── d0037b857ee4_add_usage_records.py
│       └── f9540b35ac35_add_thinking_tokens_to_usage_records.py
├── alembic.ini
├── docs/
│   └── architecture_diagram.png
├── docker-compose.yml
├── Dockerfile
├── LICENSE
├── pyproject.toml
├── README.md
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_chat_api.py
│   ├── test_chunking.py
│   ├── test_circuit_breaker.py
│   ├── test_circuit_breaker_integration.py
│   ├── test_cost_engine.py
│   ├── test_dev_token.py
│   ├── test_embeddings.py
│   ├── test_generation.py
│   ├── test_guardrail.py
│   ├── test_ingestion.py
│   ├── test_model_registry.py
│   ├── test_pipeline.py
│   ├── test_rag_accounting.py
│   ├── test_rag_api.py
│   ├── test_rag_budget.py
│   ├── test_rag_schema.py
│   ├── test_rag_schemas.py
│   ├── test_retriever.py
│   ├── test_usage_record.py
│   └── test_usage_service.py
└── uv.lock

### Python package

```
ai-cost-guardrail/app/
├── __init__.py
├── main.py
├── api/
│   ├── dependencies.py
│   └── v1/
│       ├── __init__.py
│       ├── chat.py
│       ├── health.py
│       ├── rag.py
│       └── tenants.py
├── core/
│   ├── __init__.py
│   ├── config.py
│   ├── model_registry.py
│   └── security.py
├── rag/
│   ├── __init__.py
│   ├── accounting.py
│   ├── chunking.py
│   ├── embeddings.py
│   ├── generation.py
│   ├── ingestion.py
│   ├── pipeline.py
│   └── retriever.py
├── schemas/
│   ├── __init__.py
│   ├── chat.py
│   └── rag.py
└── services/
    ├── __init__.py
    ├── circuit_breaker.py
    ├── cost_engine.py
    ├── database.py
    ├── guardrail.py
    ├── models.py
    ├── redis_client.py
    └── usage.py
```

---

## Stack

### In use

- Python
- FastAPI
- PostgreSQL
- pgvector
- SQLAlchemy
- Alembic
- Redis
- JWT
- Google Gemini
- Google GenAI SDK
- PyMuPDF
- uv
- pytest
- Docker / Docker Compose

### Planned

- RAG workload evaluation and hardening
- Semantic caching
- Background processing where justified
- Advanced observability
- Additional LLM provider integration
- Distributed breaker state

---

## Running locally

### Prerequisites

The project expects:

- Python environment managed through `uv`
- PostgreSQL with pgvector support
- Redis
- Gemini API credentials configured through environment variables

### Start PostgreSQL and Redis

```bash
docker compose up -d postgres redis
```

### Install dependencies

```bash
uv sync
```

### Apply migrations

```bash
uv run alembic upgrade head
```

### Start the API

```bash
uv run uvicorn app.main:app --reload
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### Development token

The development `/token` endpoint can be used to obtain a JWT for local testing.

It is mounted only when the application environment is `development`.

It is development tooling and is not intended to represent a production authentication system.

### Development tenant creation

The development `/tenants/` endpoint can be used for local tenant setup.

It is also mounted only in the `development` environment and validates the tenant name and positive monthly budget.

These routes are intentionally excluded from the production application's OpenAPI surface.

---

## Docker Compose

The development stack can be started with:

```bash
docker compose up --build
```

This provides the application, PostgreSQL, and Redis development services according to the Compose configuration.

For application startup details and environment-specific configuration, use the repository's `.env.example` and Compose configuration.

---

## Health checks

The API exposes health-related endpoints for development and service verification.

The health boundary is intentionally kept separate from the core generation and RAG request paths.

---

## Verification commands

### Full test suite

```bash
uv run pytest -q
```

Expected current result:

```text
278 passed
```

### Verbose tests

```bash
uv run pytest tests -v
```

### Development endpoint tests

The development route isolation tests verify that:

```text
development:
    /token
    /tenants/

production:
    neither route is mounted
```

### Migration/model drift

```bash
uv run alembic check
```

This verifies that the SQLAlchemy model metadata and Alembic migration state do not contain unexpected schema changes.

The current usage model intentionally does not recreate a standalone `request_id` index because usage uniqueness is defined by:

```text
(request_id, operation)
```

### Docker migration check

When using the Docker development environment:

```bash
docker compose exec api uv run alembic check
```

### Docker test suite

When the test environment is available inside the container:

```bash
docker compose exec api uv run pytest -q
```

---

## Testing philosophy

The test suite is intentionally split by layer instead of relying only on large end-to-end tests.

```text
Unit tests
    ↓
Service / pipeline tests
    ↓
Database integrity tests
    ↓
API boundary tests
```

Examples:

- `test_cost_engine.py` validates monetary calculations and model/embedding pricing behavior.
- `test_usage_record.py` validates the `(request_id, operation)` uniqueness boundary.
- `test_usage_service.py` validates reservation, settlement, failure release, and atomic multi-operation reservation behavior.
- `test_retriever.py` validates tenant/fingerprint-aware vector retrieval.
- `test_pipeline.py` validates embed → retrieve → generate orchestration.
- `test_rag_api.py` validates HTTP authentication, guardrails, tenant handling, request validation, and response mapping.
- `test_rag_schema.py` validates database-level tenant ownership and cascade integrity.
- `test_rag_schemas.py` validates the external RAG request/response contract.
- `test_dev_token.py` validates development-only route mounting and production isolation.
- Circuit-breaker integration tests validate failure transitions and upstream protection.
- Chat API tests validate explicit timeout-to-`504` behavior.

The objective is to make correctness boundaries explicit and keep unfinished infrastructure from being hidden behind a single happy-path integration test.

---

## Scope

This section describes the original gateway engineering scope.

The primary focus is everything around the LLM call:

- authentication
- tenant isolation
- rate limiting
- guardrails
- cost reservation
- reliability
- usage accounting
- settlement
- retrieval
- grounded generation

PostgreSQL provides durable state, accounting, document metadata, and vector storage.

Redis provides fast, ephemeral state such as rate-limit counters.

Use [Next](#next) for open work and [the phase log](docs/PHASES.md) for verified changes.

---

## Why this project?

Calling an LLM API is the easy part.

The interesting engineering problems appear around it:

- What happens when many users share one budget?
- How do you prevent concurrent requests from overspending?
- How do you account for actual token usage?
- What happens when the provider fails?
- What happens when the provider times out?
- How do you stop repeatedly sending traffic to a failing provider?
- How do you isolate tenants?
- How do you rate-limit requests?
- How do you recover a reservation if a process crashes?
- How do you support RAG without losing control of cost and reliability?
- How do you reserve RAG cost when the final generation prompt is unknown before retrieval?
- How do you make vector retrieval tenant-safe?
- How do you verify that a generated answer is supported by retrieved evidence?
- When is approximate vector search worth the recall/complexity trade-off?

This project is an attempt to build those systems, test them, understand their trade-offs, and document what is actually implemented rather than pretending unfinished infrastructure is production-ready.

---

## Engineering principles

### Measure before adding infrastructure

Exact pgvector search is being benchmarked before adding HNSW.

Caching, distributed state, and additional infrastructure should be justified by measured workload requirements rather than added for appearance.

### Never fabricate usage data

The system should prefer real provider usage metadata or explicit provider token-counting APIs over guessed token counts.

This is especially important for RAG because retrieval changes the final generation prompt.

### Keep domain layers independent

RAG ingestion, chunking, embedding, retrieval, orchestration, and generation are kept separate from HTTP, authentication, tenant lookup, rate limiting, and financial accounting.

This keeps each layer testable and makes future integrations easier.

### Prefer durable correctness for financial state

Tenant budgets and usage records are persisted in PostgreSQL.

Concurrent budget reservation uses database row locking so the correctness of financial state does not depend on a single API process.

Money is represented with `Decimal` and PostgreSQL `NUMERIC(12,6)`.

### Security boundaries should be explicit

Development convenience endpoints should not silently become production write surfaces.

Tenant isolation should be enforced both at the application boundary and through database relationships where possible.

RAG evidence should be treated as untrusted input rather than model instructions.

---

## Design rationale

The RAG gateway integrates retrieval-augmented generation into the same durable accounting model used by the standard chat gateway path.

The implemented sequential lifecycle is:

```text
1. Authenticate
2. Apply guardrails
3. Embed query
4. Reserve embedding cost
5. Retrieve tenant-safe evidence
6. Build final generation prompt with retrieved context
7. Count final generation prompt tokens
8. Reserve generation cost
9. Generate response through circuit breaker
10. Read actual provider usage metadata
11. Settle embedding and generation usage records
12. Persist auditable usage records
13. Return grounded response
```

The critical design constraint is that embedding and generation reservations are **sequential**, rather than a single upfront batch, because generation token counts and costs depend directly on the retrieved context passages.

---

## Status at the end of today's session

**279 tests passing.**

The project now has the gateway accounting foundation, timeout handling, development-route isolation, operation-aware usage records, tenant-safe pgvector RAG storage, deterministic ingestion/chunking, exact retrieval, grounded generation, citation validation, the `/api/v1/rag/query` API boundary, and end-to-end sequential RAG budget reservation and settlement without fabricated token counts.

The next major milestone is real-provider/database smoke testing and hardening.

---

## RAG Evaluation

See the [evaluation workflow](evals/README.md) for configuration comparisons, human review, optional judging, live smoke and held-out results.

> **Pass 1 (complete):** retrieval metrics (Recall@5), abstention metrics, latency/cost capture, JSON report, deterministic tests.
> **Pass 1.5 (complete):** corpus hardening with distractors (~50 chunks), ranking metrics (Recall@1, Recall@3, MRR), analytic random-chance references, live-mode runner hardening, dedicated tenant isolation, and live dev baseline smoke test.
> **Pass 2 (planned):** human-review export/import, answer-correctness labels, citation support labels.
> **Pass 3 (planned):** configuration comparison, optional LLM judge, complete README.

### What is measured

| Metric | Pass | Method |
|---|---|---|
| Recall@1, @3, @5 | 1 & 1.5 | Macro average over answerable questions |
| MRR (Mean Reciprocal Rank) | 1.5 | Macro average of 1.0 / rank of first expected evidence hit (0 if none) |
| Random-chance reference | 1.5 | Analytic expected value min(1.0, k / N) under uniform random retrieval |
| Abstention quality | 1 | Correct abstentions, unsupported answers, unnecessary abstentions |
| Latency | 1 | Per-question end-to-end ms; mean / p50 / p95 |
| Cost | 1 | Sum from RAGBudget when live credentials are present |
| Answer correctness | 2 | Human-reviewed labels |
| Citation support | 2 | Human-reviewed labels (separate from citation validity) |

### Corpus hardening and distractors (Pass 1.5)

The initial corpus had only 13 chunks across 5 documents, meaning top-5 retrieval selected ~38% of the entire corpus by chance alone. In Pass 1.5, `evals/datasets/corpus.py` is expanded to 50 chunks across 18 documents (`corpus_version: "1.5.0"`):

- **Preserved golden evidence:** All original document IDs and chunk indices remain unchanged so existing evidence references in `rag_golden.jsonl` stay strictly valid.
- **Topically adjacent distractors:** Synthetic policies covering different regional jurisdictions (e.g. EMEA statutory leave), plan tiers (e.g. enterprise software and appliance refunds), role categories (e.g. contractor billing and leave exclusions, executive travel caps), and logistics (freight vs courier) sharing vocabulary with answer documents to require fine-grained retriever discrimination.
- **Unrelated distractors:** Documents on office facilities, IT hardware allocation, corporate conduct, data classification, and intellectual property to evaluate noise rejection.
- **Invariant unanswerability:** Distractors were explicitly verified to contain no facts that answer any of the 8 unanswerable questions (q_016–q_020 on dev; q_026, q_027, q_029 on test).

### Dataset schema

Each line in `evals/datasets/rag_golden.jsonl` is a JSON object:

```json
{
  "id": "q_001",
  "split": "dev",
  "query": "...",
  "reference_answer": "...",
  "answerable": true,
  "expected_evidence": [
    {"document_id": "synthetic_hr_policy", "chunk_index": 0}
  ]
}
```

- `id`: unique string; validated for duplicates.
- `split`: `"dev"` or `"test"`. Dev questions for calibration; `test` for headline numbers.
- `answerable`: when `false`, `reference_answer` must be `null` and `expected_evidence` must be empty.
- `expected_evidence`: must reference chunks that exist in `evals/datasets/corpus.py`.

### Dev/test split rule

Use `dev` for calibration and baseline smoke runs. Report headline numbers from `test` only. **Never run live evaluations on `test` until configuration is frozen.** The runner enforces this by rejecting live evaluation on the `test` split.

### Running deterministic evaluation (no credentials needed)

```bash
uv run python -m evals.evaluate_rag \
    --dataset evals/datasets/rag_golden.jsonl \
    --mode deterministic \
    --split dev \
    --output evals/results/latest.json
```

Deterministic mode uses `FakeEmbedder` and `FakeGenerator`. It validates the harness only — numbers do **not** reflect real quality.

### Running live evaluation on dev (requires credentials and database)

```bash
uv run python -m evals.evaluate_rag \
    --dataset evals/datasets/rag_golden.jsonl \
    --mode live \
    --split dev \
    --output evals/results/baseline_dev_before_abstention.json
```

Live mode automatically connects to PostgreSQL, creates/uses a dedicated evaluation tenant (`rag-eval-suite-tenant`), purges any previous evaluation documents for that tenant, ingests the synthetic corpus into pgvector using `GeminiEmbedder`, and evaluates questions with per-question failure isolation.

### Running evaluation pytest tests

```bash
uv run pytest tests/test_eval_pass1.py tests/test_eval_pass1_5.py -v
```

### Interpreting metrics and their limitations

- **Recall@1, @3, @5**: fraction of expected chunks retrieved in top-k, macro-averaged over answerable questions.
- **MRR (Mean Reciprocal Rank)**: macro-average of 1.0 / rank of the first retrieved expected chunk. For multi-evidence questions, the first hit determines the score.
- **Random-chance reference**: reported next to each recall value as an analytic baseline reference min(1.0, k / N), representing uniform random retrieval without replacement.
- **Abstention**: the pipeline returns `status="no_context"` when the retriever finds zero passages. No configurable threshold exists. Inspect `unsupported_answer_rate` and `unnecessary_abstention_rate` to assess coverage and safety.
- **Sample size**: the corpus is synthetic and controlled. Human review is required before drawing real-world conclusions (Pass 2).
- **Deterministic vs. live**: deterministic results validate the harness only.

### Generated artifacts

Reports in `evals/results/` are git-ignored. The corpus (`evals/datasets/corpus.py`) and golden dataset (`evals/datasets/rag_golden.jsonl`) are committed.

</details>
