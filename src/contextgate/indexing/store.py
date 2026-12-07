from sqlalchemy import text


def vector_to_text(vector):
    """pgvector reads vectors written like [0.1,0.2,0.3]."""
    return "[" + ",".join(str(x) for x in vector) + "]"


def get_version(session, version_id):
    """Returns (document_id, storage_key) of a version, or None."""
    row = session.execute(
        text("SELECT document_id, storage_key FROM document_versions WHERE id = :v"),
        {"v": version_id},
    ).first()
    return row


def delete_chunks(session, version_id):
    session.execute(text("DELETE FROM document_chunks WHERE version_id = :v"), {"v": version_id})


def insert_chunks(session, tenant_id, document_id, version_id, chunks, vectors):
    rows = []
    for chunk, vector in zip(chunks, vectors):
        rows.append(
            {
                "tenant_id": tenant_id,
                "document_id": document_id,
                "version_id": version_id,
                "chunk_index": chunk.index,
                "content": chunk.text,
                "heading": chunk.heading,
                "page_number": chunk.page_number,
                "embedding": vector_to_text(vector),
            }
        )
    session.execute(
        text("""
            INSERT INTO document_chunks
                (tenant_id, document_id, version_id, chunk_index,
                 content, heading, page_number, embedding)
            VALUES
                (:tenant_id, :document_id, :version_id, :chunk_index,
                 :content, :heading, :page_number, CAST(:embedding AS vector))
        """),
        rows,
    )


def find_versions_without_chunks(admin_session):
    """Use the ADMIN session: it can see all tenants."""
    result = admin_session.execute(
        text("""
            SELECT v.id, v.tenant_id FROM document_versions v
            WHERE NOT EXISTS (SELECT 1 FROM document_chunks c WHERE c.version_id = v.id)
        """)
    )
    return [(row[0], row[1]) for row in result]