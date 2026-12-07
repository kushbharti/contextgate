"""The SQL for finding chunks."""

import re

from sqlalchemy import text

CANDIDATES = 20  # how many results each search returns


def make_tsquery(question):
    """'How many days?' becomes 'how | many | days' (any word may match)."""
    words = []
    for word in re.findall(r"[a-z0-9]+", question.lower()):
        if word not in words:
            words.append(word)
    return " | ".join(words)


def get_current_version_ids(session, document_ids):
    """For each document, the id of its newest version that is ready."""
    if not document_ids:
        return []
    rows = session.execute(
        text("""
            SELECT DISTINCT ON (document_id) id
            FROM document_versions
            WHERE document_id = ANY(:ids) AND status = 'ready'
            ORDER BY document_id, created_at DESC
        """),
        {"ids": document_ids},
    )
    return [row[0] for row in rows]


def vector_search(session, vector_text, version_ids, limit=CANDIDATES):
    """Find chunks with the closest meaning."""
    # needed so a filtered HNSW search still returns enough rows
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    rows = session.execute(
        text("""
            SELECT c.id, c.document_id, c.version_id, c.heading, c.content,
                   c.page_number, d.title,
                   c.embedding <=> CAST(:vec AS vector) AS distance
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.version_id = ANY(:version_ids)
            ORDER BY c.embedding <=> CAST(:vec AS vector)
            LIMIT :limit
        """),
        {"vec": vector_text, "version_ids": version_ids, "limit": limit},
    ).mappings().all()
    rows = [dict(row) for row in rows]
    rows.sort(key=lambda row: row["distance"])  # smaller distance = closer
    return rows


def keyword_search(session, question, version_ids, limit=CANDIDATES):
    """Find chunks that contain the words of the question."""
    tsquery = make_tsquery(question)
    if tsquery == "":
        return []
    rows = session.execute(
        text("""
            SELECT c.id, c.document_id, c.version_id, c.heading, c.content,
                   c.page_number, d.title,
                   ts_rank_cd(c.search_vector, to_tsquery('english', :tsq)) AS rank
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.version_id = ANY(:version_ids)
              AND c.search_vector @@ to_tsquery('english', :tsq)
            ORDER BY rank DESC
            LIMIT :limit
        """),
        {"tsq": tsquery, "version_ids": version_ids, "limit": limit},
    ).mappings().all()
    return [dict(row) for row in rows]