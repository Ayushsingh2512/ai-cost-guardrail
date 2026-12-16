"""Add the optional RAG cosine search index after benchmark acceptance."""

from alembic import context, op

revision = "f0b786da1922"
down_revision = "e5cb3cb04088"
INDEX = "ix_document_chunks_embedding_hnsw"


def upgrade():
    options = context.get_x_argument(as_dictionary=True)
    m = int(options.get("hnsw_m", "16"))
    candidates = int(options.get("hnsw_ef_construction", "64"))
    if not 2 <= m <= 100 or not 2 * m <= candidates <= 1000:
        raise ValueError("Invalid HNSW index build parameters")
    op.create_index(
        INDEX,
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
        postgresql_with={"m": m, "ef_construction": candidates},
    )


def downgrade():
    op.drop_index(INDEX, table_name="document_chunks")
