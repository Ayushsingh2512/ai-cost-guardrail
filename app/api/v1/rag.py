from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.dependencies import (
    enforce_rag_guardrails,
    get_current_user,
    get_genai_client,
)
from app.rag.accounting import RAGBudget
from app.rag.embeddings import (
    EmbeddingError,
    EmbeddingRateLimitError,
    GeminiEmbedder,
)
from app.rag.generation import (
    GenerationError,
    GenerationProviderError,
    GenerationRateLimitError,
    GenerationService,
    GenerationTimeoutError,
    generation_service,
)
from app.rag.pipeline import RAGService
from app.rag.retriever import Retriever
from app.schemas.rag import RAGCitation, RAGRequest, RAGResponse
from app.services.database import get_db
from app.services.models import Tenant
from app.services.usage import BudgetExceededError

router = APIRouter(
    prefix="/api/v1",
    tags=["RAG"],
)


def get_rag_service(
    client=Depends(get_genai_client),
    db: Session = Depends(get_db),
) -> RAGService:
    embedder = GeminiEmbedder(client=client)
    retriever = Retriever(db=db)

    return RAGService(
        embedder=embedder,
        retriever=retriever,
        generator=GenerationService(generation_service.config, client=client),
    )


@router.post(
    "/rag/query",
    response_model=RAGResponse,
)
async def rag_query(
    http_request: Request,
    request: RAGRequest = Depends(enforce_rag_guardrails),
    current_user: dict = Depends(get_current_user),
    rag_service: RAGService = Depends(get_rag_service),
    db: Session = Depends(get_db),
):
    tenant_id = int(current_user["tenant_id"])
    user_id = int(current_user["user_id"])

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()

    if tenant is None:
        raise HTTPException(
            status_code=404,
            detail=f"Tenant {tenant_id} not found",
        )

    request_id = str(uuid4())
    http_request.state.request_id = request_id
    budget = RAGBudget(
        db=db,
        tenant_id=tenant_id,
        user_id=user_id,
        request_id=request_id,
    )

    try:
        result = await rag_service.answer(
            tenant_id=tenant_id,
            query=request.query,
            top_k=request.top_k,
            budget=budget,
        )

    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
    except (EmbeddingRateLimitError, GenerationRateLimitError) as exc:
        raise HTTPException(
            status_code=429,
            detail="Rate limit reached",
        ) from exc
    except GenerationTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Provider timeout",
        ) from exc
    except GenerationProviderError as exc:
        # Keep actionable accounting errors without echoing arbitrary provider data.
        if budget.is_generation_preserved:
            reason = next(
                (
                    field
                    for field in (
                        "no usage metadata",
                        "prompt_tokens",
                        "completion_tokens",
                        "thinking_tokens",
                        "total_tokens",
                    )
                    if field in str(exc)
                ),
                "invalid token counts",
            )
            raise HTTPException(
                502, f"Incomplete provider accounting ({reason}). Reservation retained."
            ) from exc
        if "count_prompt_tokens" in str(exc):
            raise HTTPException(
                status_code=500,
                detail=(
                    "Server misconfiguration: generation service "
                    "is not configured for budget accounting"
                ),
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="Provider unavailable",
        ) from exc
    except (EmbeddingError, GenerationError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Provider unavailable",
        ) from exc

    http_request.state.cost = str(getattr(result, "total_cost", Decimal(0)))
    return RAGResponse(
        status=result.generation.status,
        answer=result.generation.answer,
        citations=[
            RAGCitation(
                ref=citation.ref,
                source=citation.source,
                page=citation.page,
            )
            for citation in result.generation.citations
        ],
        top_k=request.top_k,
        retrieved_count=len(result.retrieved),
        timings_ms=result.timings_ms,
        embedding_tokens=result.embedding_tokens,
        request_id=getattr(result, "request_id", None) or request_id,
        total_cost=getattr(result, "total_cost", Decimal(0)),
        injection_flags=list(getattr(result, "injection_flags", ())),
        pii_flags=list(getattr(result, "pii_flags", ())),
    )
