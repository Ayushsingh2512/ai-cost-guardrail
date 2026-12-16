"""Benchmark exact cosine search on synthetic data in a temporary table."""

import argparse
import json
import os
import statistics
from math import ceil
from pathlib import Path
from time import perf_counter

from sqlalchemy import create_engine, text


def percentile(samples: list[float], percentile_value: float) -> float:
    rank = ceil(len(samples) * percentile_value)
    return round(sorted(samples)[rank - 1], 3)


def run(database_url, sizes, dimensions, probes, target_ms, ann_ef=None):
    engine = create_engine(database_url, hide_parameters=True)
    results = []
    try:
        with engine.begin() as db:
            db.execute(text("SELECT setseed(0.314159)"))
            if ann_ef:
                db.execute(text("SET LOCAL maintenance_work_mem = '256MB'"))
            db.execute(
                text(f"""
                CREATE TEMP TABLE synthetic_vectors (
                    id integer PRIMARY KEY, embedding vector({dimensions})
                ) ON COMMIT DROP
            """)
            )
            previous_size = 0
            for size in sizes:
                db.execute(
                    text("""
                    INSERT INTO synthetic_vectors
                    SELECT id, ARRAY(
                        SELECT (random() * 2 - 1)::real
                        FROM generate_series(1, CAST(:dimensions AS integer) + 0 * id)
                    )::vector
                    FROM generate_series(CAST(:start AS integer), CAST(:size AS integer)) AS src(id)
                """),
                    {
                        "dimensions": dimensions,
                        "start": previous_size + 1,
                        "size": size,
                    },
                )
                db.execute(text("ANALYZE synthetic_vectors"))
                previous_size = size
                queries = db.execute(
                    text("""
                    SELECT id, embedding::text FROM synthetic_vectors
                    WHERE id % :interval = 0 ORDER BY id LIMIT :probes
                """),
                    {"interval": max(1, size // probes), "probes": probes},
                ).all()
                statement = text("""
                    SELECT id FROM synthetic_vectors
                    ORDER BY embedding <=> CAST(:embedding AS vector)
                    LIMIT 5
                """)
                # Prime disk and SQL caches before measuring wall latency.
                db.execute(statement, {"embedding": queries[0][1]}).all()
                elapsed = []
                self_retrieved = 0
                exact = []
                for expected, embedding in queries:
                    started = perf_counter()
                    returned = (
                        db.execute(statement, {"embedding": embedding}).scalars().all()
                    )
                    elapsed.append((perf_counter() - started) * 1000)
                    self_retrieved += int(returned[0] == expected)
                    exact.append(set(returned))
                result = {
                    "rows": size,
                    "queries": len(elapsed),
                    "median_ms": round(statistics.median(elapsed), 3),
                    "p95_ms": percentile(elapsed, 0.95),
                    "p99_ms": percentile(elapsed, 0.99),
                    "self_recall_at_1": self_retrieved / len(queries),
                }
                if ann_ef:
                    result["hnsw"] = compare_hnsw(db, statement, queries, exact, ann_ef)
                results.append(result)
            return {
                "data": "synthetic uniform vectors",
                "dimensions": dimensions,
                "top_k": 5,
                "target_p95_ms": target_ms,
                "postgres": db.scalar(text("SHOW server_version")),
                "pgvector": db.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname='vector'")
                ),
                "results": results,
            }
    finally:
        engine.dispose()


def compare_hnsw(db, statement, queries, exact, ef_search):
    db.execute(
        text(
            "CREATE INDEX temporary_hnsw ON synthetic_vectors "
            "USING hnsw (embedding vector_cosine_ops) WITH (m=16,ef_construction=64)"
        )
    )
    db.execute(text("SET LOCAL enable_seqscan = off"))
    db.execute(
        text("SELECT set_config('hnsw.ef_search', :value, true)"),
        {"value": str(ef_search)},
    )
    db.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
    db.execute(statement, {"embedding": queries[0][1]}).all()
    elapsed, recall = [], []
    for (_, embedding), baseline in zip(queries, exact, strict=True):
        started = perf_counter()
        matches = set(db.execute(statement, {"embedding": embedding}).scalars().all())
        elapsed.append((perf_counter() - started) * 1000)
        recall.append(len(matches & baseline) / len(baseline))
    db.execute(text("SET LOCAL enable_seqscan = on"))
    db.execute(text("DROP INDEX temporary_hnsw"))
    return {
        "ef_search": ef_search,
        "median_ms": round(statistics.median(elapsed), 3),
        "p95_ms": percentile(elapsed, 0.95),
        "p99_ms": percentile(elapsed, 0.99),
        "recall_at_5_against_exact": round(statistics.mean(recall), 4),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 10000, 50000])
    parser.add_argument("--dimensions", type=int, default=768)
    parser.add_argument("--probes", type=int, default=30)
    parser.add_argument("--target-ms", type=float, default=100)
    parser.add_argument(
        "--ann-ef", type=int, help="Benchmark HNSW against exact search"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if min(args.sizes) < 5 or not 1 <= args.dimensions <= 2000 or args.probes < 2:
        parser.error("Choose at least 5 rows, 1–2000 dimensions and at least 2 probes.")
    if args.ann_ef is not None and not 20 <= args.ann_ef <= 1000:
        parser.error("Choose ef_search between 20 and 1000.")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error(
            "Set DATABASE_URL to an isolated PostgreSQL instance with pgvector."
        )
    try:
        result = run(
            database_url,
            sorted(set(args.sizes)),
            args.dimensions,
            args.probes,
            args.target_ms,
            args.ann_ef,
        )
    except Exception as exc:
        parser.exit(1, f"Vector benchmark failed ({type(exc).__name__}).\n")
    report = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
