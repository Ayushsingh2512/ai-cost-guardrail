# pgvector retrieval benchmark

The target for this experiment was p95 below 100 ms per database search. The disposable database ran PostgreSQL 17.11 and pgvector 0.8.7 on the local Docker host. Each search returned five rows. Each size used 30 seeded query vectors selected from the corpus after a warm-up. Data consisted of synthetic 768-dimensional random vectors. Timings include the Python client round trip. This approximates one large tenant and excludes provider calls, corpus filtering skew, concurrent traffic and cold-start time.

## Exact search

| Vectors | Median | p95 | p99 | Self recall at 1 |
| --- | ---: | ---: | ---: | ---: |
| 1,000 | 53.391 ms | 174.805 ms | 332.856 ms | 100% |
| 10,000 | 343.448 ms | 605.255 ms | 959.236 ms | 100% |
| 50,000 | 1,749.618 ms | 15,363.098 ms | 17,191.302 ms | 100% |

These are measurements on a constrained, variable-load development host. Self recall checks that each selected corpus vector returns its own row at rank one. It is not a measure of document relevance.

```sh
uv run python -m evals.benchmark_vectors --sizes 1000 10000 50000 --dimensions 768 --probes 30 --target-ms 100
uv run python -m evals.benchmark_vectors --sizes 1000 10000 --dimensions 768 --probes 30 --ann-ef 300
```

The benchmark requires an explicit `DATABASE_URL` pointing to an isolated database with pgvector installed. It uses a temporary table and cleans up at transaction completion.

## HNSW comparison

The paired run used the same vectors and queries within each size. Index settings were `m=16`, `ef_construction=64` and `ef_search=300`. Recall at five is the mean fraction of exact top-five IDs returned by HNSW.

| Vectors | Paired exact p95 | HNSW median | HNSW p95 | HNSW p99 | Recall at 5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 118.353 ms | 46.605 ms | 87.751 ms | 111.993 ms | 100% |
| 10,000 | 1,928.532 ms | 104.100 ms | 223.462 ms | 236.523 ms | 91.33% |

The 10,000-row run improved latency and still missed the 100 ms target. The paired exact timings show host variability. HNSW was not benchmarked at 50,000 rows. Keep exact search as the default while evaluating real tenant data and performance.

## Deployment

Apply Alembic revision `f0b786da1922` to build the HNSW index, or use `alembic -x hnsw_m=16 -x hnsw_ef_construction=64 upgrade head` when benchmarking different build settings. Schedule a maintenance window on populated databases because the regular index creation can block writes. Measure memory, index build time and insert latency on the deployed storage profile.

Exact search remains the default. On pgvector 0.8 or newer, set `RAG_VECTOR_SEARCH=hnsw` to evaluate the index with tenant and fingerprint filtering and transaction-local strict iterative scans. `RAG_HNSW_EF_SEARCH` defaults to 300. The query falls back to exact search when filtering returns fewer than the requested number of rows. This protects coverage in sparse tenants and can add latency. Validate recall and query plans with actual tenant sizes before enabling it. See [pgvector's filtering and HNSW configuration](https://github.com/pgvector/pgvector#filtering).
