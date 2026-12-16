import pytest

from app.core.config import settings
from app.rag.embeddings import EmbeddingConfig
from app.rag.retriever import Retriever
from app.services.models import (
    Document,
    DocumentChunkRecord,
    Tenant,
)

EMBEDDING_DIMS = EmbeddingConfig().dimensions
TEST_FINGERPRINT = "test/gemini-embedding-001/768"


def make_vector(index: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMS
    vector[index] = 1.0
    return vector


def make_chunk(
    *,
    tenant_id: int,
    document_id,
    chunk_index: int,
    text: str,
    embedding: list[float],
    source: str,
    page: int,
) -> DocumentChunkRecord:
    return DocumentChunkRecord(
        tenant_id=tenant_id,
        document_id=document_id,
        chunk_index=chunk_index,
        page=page,
        text=text,
        metadata_={"source": source},
        embedding=embedding,
        fingerprint=TEST_FINGERPRINT,
    )


@pytest.mark.parametrize("search_mode", ["exact", "hnsw"])
def test_retriever_returns_nearest_chunks_in_cosine_order(db, monkeypatch, search_mode):
    monkeypatch.setattr(settings, "rag_vector_search", search_mode)
    tenant = Tenant(
        name="Retriever Tenant",
        monthly_budget=100.0,
        current_spend=0.0,
    )
    db.add(tenant)
    db.flush()

    document = Document(
        tenant_id=tenant.id,
        source="retrieval-test.pdf",
    )
    db.add(document)
    db.flush()

    first_chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=0,
        text="Closest chunk",
        embedding=make_vector(0),
        source="retrieval-test.pdf",
        page=1,
    )

    second_chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=1,
        text="Less similar chunk",
        embedding=make_vector(1),
        source="retrieval-test.pdf",
        page=2,
    )

    db.add_all([first_chunk, second_chunk])
    db.commit()

    retriever = Retriever(db)

    results = retriever.search(
        tenant_id=tenant.id,
        vector=make_vector(0),
        k=2,
        fingerprint=TEST_FINGERPRINT,
    )

    assert len(results) == 2
    assert results[0].text == "Closest chunk"
    assert results[1].text == "Less similar chunk"


@pytest.mark.parametrize("search_mode", ["exact", "hnsw"])
def test_retriever_isolates_tenants(db, monkeypatch, search_mode):
    monkeypatch.setattr(settings, "rag_vector_search", search_mode)
    tenant_a = Tenant(
        name="Retriever Tenant A",
        monthly_budget=100.0,
        current_spend=0.0,
    )
    tenant_b = Tenant(
        name="Retriever Tenant B",
        monthly_budget=100.0,
        current_spend=0.0,
    )

    db.add_all([tenant_a, tenant_b])
    db.flush()

    document_a = Document(
        tenant_id=tenant_a.id,
        source="tenant-a.pdf",
    )
    document_b = Document(
        tenant_id=tenant_b.id,
        source="tenant-b.pdf",
    )

    db.add_all([document_a, document_b])
    db.flush()

    chunk_a = make_chunk(
        tenant_id=tenant_a.id,
        document_id=document_a.id,
        chunk_index=0,
        text="Tenant A secret",
        embedding=make_vector(0),
        source="tenant-a.pdf",
        page=1,
    )

    chunk_b = make_chunk(
        tenant_id=tenant_b.id,
        document_id=document_b.id,
        chunk_index=0,
        text="Tenant B secret",
        embedding=make_vector(0),
        source="tenant-b.pdf",
        page=1,
    )

    db.add_all([chunk_a, chunk_b])
    db.commit()

    retriever = Retriever(db)

    results = retriever.search(
        tenant_id=tenant_a.id,
        vector=make_vector(0),
        k=10,
        fingerprint=TEST_FINGERPRINT,
    )

    assert len(results) == 1
    assert results[0].text == "Tenant A secret"


def test_retriever_preserves_provenance(db):
    tenant = Tenant(
        name="Provenance Tenant",
        monthly_budget=100.0,
        current_spend=0.0,
    )
    db.add(tenant)
    db.flush()

    document = Document(
        tenant_id=tenant.id,
        source="employee-handbook.pdf",
    )
    db.add(document)
    db.flush()

    chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=7,
        text="Leave policy",
        embedding=make_vector(0),
        source="employee-handbook.pdf",
        page=14,
    )

    db.add(chunk)
    db.commit()

    retriever = Retriever(db)

    results = retriever.search(
        tenant_id=tenant.id,
        vector=make_vector(0),
        k=1,
        fingerprint=TEST_FINGERPRINT,
    )

    assert len(results) == 1
    assert results[0].ref == (str(document.id), 7)
    assert results[0].text == "Leave policy"
    assert results[0].source == "employee-handbook.pdf"
    assert results[0].page == 14


def test_retriever_returns_empty_for_tenant_without_documents(db):
    tenant = Tenant(
        name="Empty Retriever Tenant",
        monthly_budget=100.0,
        current_spend=0.0,
    )
    db.add(tenant)
    db.commit()

    retriever = Retriever(db)

    results = retriever.search(
        tenant_id=tenant.id,
        vector=make_vector(0),
        k=5,
        fingerprint=TEST_FINGERPRINT,
    )

    assert results == []


def test_retriever_rejects_invalid_arguments(db):
    retriever = Retriever(db)

    with pytest.raises(ValueError):
        retriever.search(
            tenant_id=1,
            vector=make_vector(0),
            k=0,
            fingerprint=TEST_FINGERPRINT,
        )

    with pytest.raises(ValueError):
        retriever.search(
            tenant_id=1,
            vector=[],
            k=5,
            fingerprint=TEST_FINGERPRINT,
        )

    with pytest.raises(ValueError):
        retriever.search(
            tenant_id=1,
            vector=make_vector(0),
            k=5,
            fingerprint="",
        )

    with pytest.raises(ValueError):
        retriever.search(
            tenant_id=1,
            vector=make_vector(0),
            k=5,
            fingerprint=TEST_FINGERPRINT,
            max_distance=-0.1,
        )


def test_retriever_filters_by_embedding_fingerprint(db):
    tenant = Tenant(
        name="Fingerprint Tenant",
        monthly_budget=100.0,
        current_spend=0.0,
    )
    db.add(tenant)
    db.flush()

    document = Document(
        tenant_id=tenant.id,
        source="fingerprint-test.pdf",
    )
    db.add(document)
    db.flush()

    matching_chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=0,
        text="Matching embedding configuration",
        embedding=make_vector(0),
        source="fingerprint-test.pdf",
        page=1,
    )

    old_config_chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=1,
        text="Old embedding configuration",
        embedding=make_vector(0),
        source="fingerprint-test.pdf",
        page=2,
    )
    old_config_chunk.fingerprint = "old-model/1536"

    db.add_all([matching_chunk, old_config_chunk])
    db.commit()

    retriever = Retriever(db)

    results = retriever.search(
        tenant_id=tenant.id,
        vector=make_vector(0),
        k=10,
        fingerprint=TEST_FINGERPRINT,
    )

    assert len(results) == 1
    assert results[0].text == "Matching embedding configuration"


def test_retriever_can_apply_max_distance(db):
    tenant = Tenant(
        name="Distance Tenant",
        monthly_budget=100.0,
        current_spend=0.0,
    )
    db.add(tenant)
    db.flush()

    document = Document(
        tenant_id=tenant.id,
        source="distance-test.pdf",
    )
    db.add(document)
    db.flush()

    close_chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=0,
        text="Close chunk",
        embedding=make_vector(0),
        source="distance-test.pdf",
        page=1,
    )

    distant_chunk = make_chunk(
        tenant_id=tenant.id,
        document_id=document.id,
        chunk_index=1,
        text="Distant chunk",
        embedding=make_vector(1),
        source="distance-test.pdf",
        page=2,
    )

    db.add_all([close_chunk, distant_chunk])
    db.commit()

    retriever = Retriever(db)

    results = retriever.search(
        tenant_id=tenant.id,
        vector=make_vector(0),
        k=10,
        fingerprint=TEST_FINGERPRINT,
        max_distance=0.1,
    )

    assert len(results) == 1
    assert results[0].text == "Close chunk"
