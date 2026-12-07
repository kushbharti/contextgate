import json
from uuid import UUID

from contextgate.chunking.chunker import chunk_pages
from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.embeddings.jina import embed_documents
from contextgate.indexing import store
from contextgate.services.ingestion_service import parsed_key
from contextgate.storage.local import get_storage


def index_one(tenant_id, version_id):
    """Chunk and embed one document version. Safe to run again."""
    tenant_id = UUID(str(tenant_id))
    version_id = UUID(str(version_id))

    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)

        version = store.get_version(session, version_id)
        if version is None:
            raise ValueError("Version not found: " + str(version_id))
        document_id, storage_key = version

        # read the .parsed.json file made in Phase 2
        parsed = json.loads(get_storage().read(parsed_key(storage_key)))
        chunks = chunk_pages(parsed["pages"])
        if not chunks:
            return 0

        # embed first: if Google fails, the old chunks stay untouched
        vectors = embed_documents([chunk.text for chunk in chunks])

        store.delete_chunks(session, version_id)
        store.insert_chunks(session, tenant_id, document_id, version_id, chunks, vectors)
        session.commit()
        return len(chunks)