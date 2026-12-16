"""Opt-in live Gemini and pgvector RAG smoke check on an isolated database."""

import os
import secrets
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4


def run() -> None:
    from fastapi.testclient import TestClient
    from google import genai
    from sqlalchemy.orm import Session

    from app.api.dependencies import get_genai_client
    from app.core.security import create_access_token
    from app.main import app
    from app.rag.embeddings import GeminiEmbedder
    from app.services.database import engine, get_db
    from app.services.models import Tenant, UsageRecord, User
    from evals.evaluate_rag import ingest_evaluation_corpus

    gemini = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"], http_options={"timeout": 30_000}
    )
    fault = None

    def provider():
        if fault is None:
            return gemini

        async def fail(**kwargs):
            if fault == "timeout":
                raise TimeoutError
            if fault == "error":
                raise ConnectionError
            return SimpleNamespace(
                candidates=[SimpleNamespace(finish_reason="SAFETY")],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=1, candidates_token_count=0
                ),
            )

        models = SimpleNamespace(
            count_tokens=gemini.aio.models.count_tokens,
            generate_content=fail,
        )
        return SimpleNamespace(aio=SimpleNamespace(models=models), models=gemini.models)

    try:
        with engine.connect() as connection:
            outer = connection.begin()
            try:
                with Session(
                    bind=connection, join_transaction_mode="create_savepoint"
                ) as db:
                    tenant = Tenant(name=f"smoke-{uuid4()}", monthly_budget=Decimal(1))
                    db.add(tenant)
                    db.flush()
                    user = User(tenant_id=tenant.id, email=f"{uuid4()}@example.com")
                    db.add(user)
                    db.commit()
                    tenant_id = tenant.id
                    token = create_access_token(str(tenant_id), str(user.id))
                    app.dependency_overrides[get_db] = lambda: db
                    app.dependency_overrides[get_genai_client] = provider
                    payload = {
                        "query": "What colour is the emergency beacon?",
                        "top_k": 1,
                    }
                    with TestClient(
                        app, headers={"Authorization": "Bearer " + token}
                    ) as api:

                        def query():
                            return api.post("/api/v1/rag/query", json=payload)

                        empty = query()
                        assert (
                            empty.status_code == 200
                            and empty.json()["status"] == "no_context"
                        ), "live empty context"
                        references = ingest_evaluation_corpus(
                            db,
                            tenant_id,
                            GeminiEmbedder(client=gemini),
                            {
                                "beacon-fixture": [
                                    "The emergency beacon is cobalt blue."
                                ]
                            },
                        )
                        live = query()
                        assert live.status_code == 200, "live query returned an error"
                        result = live.json()
                        assert (
                            result["status"] == "answered"
                            and "blue" in result["answer"].lower()
                        ), "live fixture answer"
                        assert result["citations"] and all(
                            ref["ref"][0] in references for ref in result["citations"]
                        ), "live citations"
                        assert set(result["timings_ms"]) == {
                            "embed",
                            "retrieve",
                            "generate",
                        }
                        assert min(result["timings_ms"].values()) >= 0
                        assert result["embedding_tokens"] > 0
                        records = (
                            db.query(UsageRecord)
                            .filter_by(
                                tenant_id=tenant_id, request_id=result["request_id"]
                            )
                            .all()
                        )
                        assert {row.operation for row in records} == {
                            "embed",
                            "generate",
                        }
                        assert all(
                            row.status == "completed" and row.total_tokens > 0
                            for row in records
                        )
                        assert (
                            sum(row.actual_cost for row in records)
                            == Decimal(result["total_cost"])
                            > 0
                        )
                        fault = "blocked"
                        blocked = query()
                        assert (
                            blocked.status_code == 200
                            and blocked.json()["status"] == "blocked"
                        ), "stub safety outcome"
                        for fault, expected in (("timeout", 504), ("error", 502)):
                            assert query().status_code == expected, (
                                "stub generation error mapping"
                            )
                        db.refresh(tenant)
                        rows = (
                            db.query(UsageRecord).filter_by(tenant_id=tenant_id).all()
                        )
                        assert all(row.status != "reserved" for row in rows), (
                            "stuck reservation"
                        )
                        assert tenant.current_spend == sum(
                            row.actual_cost for row in rows
                        )
                        tenant.monthly_budget = tenant.current_spend
                        db.commit()
                        assert query().status_code == 400, "budget rejection"
            finally:
                app.dependency_overrides.clear()
                outer.rollback()
    finally:
        gemini.close()


def main() -> int:
    required = ("GEMINI_API_KEY", "DATABASE_URL", "REDIS_URL")
    missing = [field for field in required if not os.environ.get(field)]
    if missing:
        print("Missing environment variables: " + ", ".join(missing))
        return 2
    os.environ.update(ENVIRONMENT="test", JWT_SECRET=secrets.token_urlsafe(48))
    try:
        run()
    except Exception as exc:
        print(
            f"Smoke failed ({type(exc).__name__}). Inspect private service telemetry."
        )
        return 1
    print(
        "Passed live answered and no-context checks, stubbed safety and errors, and budget reconciliation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
