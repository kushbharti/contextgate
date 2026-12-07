"""add document_chunks table"""

from alembic import op

from contextgate.embeddings.jina import settings

revision = "0009"
down_revision = "0008"  # change this if grep showed a different value
branch_labels = None
depends_on = None


def upgrade() -> None:
    dim = settings.embedding_dim

    op.execute(f"""
        CREATE TABLE document_chunks (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL,
            document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            version_id uuid NOT NULL REFERENCES document_versions(id) ON DELETE CASCADE,
            chunk_index integer NOT NULL,
            content text NOT NULL,
            heading text NOT NULL DEFAULT '',
            page_number integer NOT NULL,
            embedding vector({dim}) NOT NULL,
            search_vector tsvector
                GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_document_chunks_version_id_chunk_index UNIQUE (version_id, chunk_index)
        )
    """)

    op.execute("CREATE INDEX ix_document_chunks_tenant_id ON document_chunks (tenant_id)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding ON document_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        "CREATE INDEX ix_document_chunks_search ON document_chunks USING gin (search_vector)"
    )

    # each tenant can only see its own chunks (same rule as the other tables)
    op.execute("ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON document_chunks
        USING (tenant_id = app_current_tenant())
        WITH CHECK (tenant_id = app_current_tenant())
    """)
    op.execute("GRANT SELECT, INSERT, DELETE ON document_chunks TO contextgate_app")


def downgrade() -> None:
    op.execute("DROP TABLE document_chunks")