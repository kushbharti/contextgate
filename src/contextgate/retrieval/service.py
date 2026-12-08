"""Hybrid search: meaning + keywords, only inside documents the user may read."""

from dataclasses import dataclass

from contextgate.db.repositories.document_access import list_readable_documents
from contextgate.cache.embedding_cache import embed_query_cached as embed_query
from contextgate.indexing.store import vector_to_text
from contextgate.retrieval.fusion import reciprocal_rank_fusion
from contextgate.retrieval.search_queries import (
    get_current_version_ids,
    keyword_search,
    vector_search,
)


@dataclass
class SearchResult:
    chunk_id: object
    document_id: object
    document_title: str
    version_id: object
    heading: str
    content: str
    page_number: int
    score: float


def hybrid_search(session, *, tenant_id, user_id, query, limit=5):
    """The session must already have the tenant set (set_tenant_context)."""
    query = query.strip()
    if query == "":
        return []

    # 1. which documents may this user read? (same rule as the document list)
    documents = list_readable_documents(
        session, tenant_id=tenant_id, user_id=user_id, limit=10000, offset=0
    )
    document_ids = [document.id for document in documents]

    # 2. only the newest version of each document
    version_ids = get_current_version_ids(session, document_ids)
    if not version_ids:
        return []

    # 3. two searches
    vector_text = vector_to_text(embed_query(query))
    by_meaning = vector_search(session, vector_text, version_ids)
    by_words = keyword_search(session, query, version_ids)

    # 4. join the two lists
    rows_by_id = {}
    for row in by_meaning + by_words:
        rows_by_id[row["id"]] = row
    ranking = reciprocal_rank_fusion(
        [[row["id"] for row in by_meaning], [row["id"] for row in by_words]]
    )

    # 5. build the answer list
    results = []
    for chunk_id, score in ranking[:limit]:
        row = rows_by_id[chunk_id]
        results.append(
            SearchResult(
                chunk_id=chunk_id,
                document_id=row["document_id"],
                document_title=row["title"],
                version_id=row["version_id"],
                heading=row["heading"],
                content=row["content"],
                page_number=row["page_number"],
                score=score,
            )
        )
    return results