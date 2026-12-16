from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.rag.generation import ContextPassage
from app.services.models import Document, DocumentChunkRecord


class Retriever:
    """Tenant-scoped cosine search with optional approximate indexing."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def search(
        self,
        *,
        tenant_id: int,
        vector: Sequence[float],
        k: int = 5,
        fingerprint: str,
        max_distance: float | None = None,
    ) -> list[ContextPassage]:
        if k <= 0:
            raise ValueError("k must be greater than zero")

        if not vector:
            raise ValueError("vector must not be empty")

        if not fingerprint:
            raise ValueError("fingerprint must not be empty")

        if max_distance is not None and max_distance < 0:
            raise ValueError("max_distance must not be negative")

        distance = DocumentChunkRecord.embedding.cosine_distance(list(vector))

        statement = (
            select(DocumentChunkRecord)
            .join(
                Document,
                Document.id == DocumentChunkRecord.document_id,
            )
            .where(
                Document.tenant_id == tenant_id,
                DocumentChunkRecord.tenant_id == tenant_id,
                DocumentChunkRecord.fingerprint == fingerprint,
            )
        )

        if max_distance is not None:
            statement = statement.where(distance <= max_distance)

        if settings.rag_vector_search == "hnsw":
            self._db.execute(
                text("SELECT set_config('hnsw.ef_search', :candidates, true)"),
                {"candidates": str(settings.rag_hnsw_ef_search)},
            )
            self._db.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
            chunks = self._db.scalars(statement.order_by(distance).limit(k)).all()
        else:
            chunks = []
        if len(chunks) < k:
            # Sorting the expression explicitly bypasses ANN when exact mode
            # is configured or a filtered ANN search finds too few passages.
            chunks = self._db.scalars(statement.order_by(distance + 0).limit(k)).all()

        passages: list[ContextPassage] = []

        for chunk in chunks:
            metadata = chunk.metadata_ or {}

            passages.append(
                ContextPassage(
                    ref=(str(chunk.document_id), chunk.chunk_index),
                    text=chunk.text,
                    source=metadata.get("source"),
                    page=chunk.page,
                )
            )

        return passages
