"""Phase 3 tests. Run:  uv run python -m contextgate.indexing.test_phase3"""

from uuid import uuid4

from sqlalchemy import text

from contextgate.chunking.chunker import MAX_CHARS, chunk_pages
from contextgate.db.session import get_admin_session_factory, get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.embeddings.jina import embed_documents, embed_query, settings
from contextgate.indexing.store import vector_to_text

results = []


def run_test(name, test_function):
    try:
        test_function()
        results.append(True)
        print("PASS  " + name)
    except Exception as error:
        results.append(False)
        print("FAIL  " + name + "  ->  " + repr(error))


# ---------- chunker ----------

def test_heading_path():
    chunks = chunk_pages([{"number": 1, "text": "# Leave\n## Annual\nYou get 21 days."}])
    assert len(chunks) == 1
    assert chunks[0].heading == "Leave > Annual"
    assert chunks[0].text.startswith("Leave > Annual")


def test_long_text_is_cut():
    chunks = chunk_pages([{"number": 1, "text": "Word number one. " * 200}])
    assert len(chunks) > 1
    assert all(len(c.text) <= MAX_CHARS for c in chunks)


def test_empty_page():
    assert chunk_pages([{"number": 1, "text": "   \n  "}]) == []


def test_overlap_between_parts():
    text = " ".join("Sentence number " + str(i) + " is here." for i in range(80))
    chunks = chunk_pages([{"number": 1, "text": text}])
    assert len(chunks) >= 2
    assert all(len(c.text) <= MAX_CHARS for c in chunks)
    # the last sentence of chunk 0 must also appear at the start of chunk 1
    last_sentence = chunks[0].text.split(". ")[-1][:20]
    assert last_sentence in chunks[1].text[:150], "no overlap found"


def test_page_numbers_and_indexes():
    pages = [{"number": 1, "text": "First page."}, {"number": 2, "text": "Second page."}]
    chunks = chunk_pages(pages)
    assert [c.index for c in chunks] == [0, 1]
    assert [c.page_number for c in chunks] == [1, 2]


# ---------- embeddings (calls Jina) ----------

def test_embedding_size():
    vectors = embed_documents(["Annual leave is 21 days", "The IT desk number"])
    assert len(vectors) == 2
    assert len(vectors[0]) == settings.embedding_dim


def test_similar_text_is_closer():
    def score(a, b):
        return sum(x * y for x, y in zip(a, b))

    question = embed_query("How many vacation days do I get?")
    leave, price = embed_documents(
        ["Employees receive 21 days of annual leave.", "Aspirin costs four dollars."]
    )
    assert score(question, leave) > score(question, price)


# ---------- database ----------

def test_table_and_columns():
    with get_admin_session_factory()() as session:
        rows = session.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'document_chunks'")).all()
    columns = {row[0] for row in rows}
    for name in ["tenant_id", "version_id", "chunk_index", "content", "heading",
                 "page_number", "embedding", "search_vector"]:
        assert name in columns, "missing column " + name


def test_indexes_exist():
    with get_admin_session_factory()() as session:
        rows = session.execute(text(
            "SELECT indexdef FROM pg_indexes WHERE tablename = 'document_chunks'")).all()
    text_of_indexes = " ".join(row[0] for row in rows)
    assert "USING hnsw" in text_of_indexes
    assert "USING gin" in text_of_indexes


def test_rls_is_on():
    with get_admin_session_factory()() as session:
        on = session.execute(text(
            "SELECT relrowsecurity FROM pg_class WHERE relname = 'document_chunks'")).scalar()
        policy = session.execute(text(
            "SELECT count(*) FROM pg_policies WHERE tablename = 'document_chunks'")).scalar()
    assert on is True
    assert policy == 1


def test_wrong_tenant_insert_is_blocked():
    with get_admin_session_factory()() as admin:
        version = admin.execute(text(
            "SELECT id, document_id, tenant_id FROM document_versions LIMIT 1")).first()
    assert version is not None, "no document versions found, upload a file first"
    version_id, document_id, tenant_id = version

    vector = vector_to_text([0.0] * settings.embedding_dim)
    blocked = False
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        try:
            session.execute(text(
                "INSERT INTO document_chunks (tenant_id, document_id, version_id, chunk_index, "
                "content, page_number, embedding) VALUES (:t, :d, :v, 9999, 'x', 1, "
                "CAST(:e AS vector))"),
                {"t": uuid4(), "d": document_id, "v": version_id, "e": vector})
        except Exception:
            blocked = True
        session.rollback()
    assert blocked, "a row for ANOTHER tenant was accepted!"


def test_unknown_tenant_sees_nothing():
    with get_session_factory()() as session:
        set_tenant_context(session, uuid4())
        count = session.execute(text("SELECT count(*) FROM document_chunks")).scalar()
    assert count == 0


run_test("chunker: heading path in chunk", test_heading_path)
run_test("chunker: long text is cut", test_long_text_is_cut)
run_test("chunker: empty page gives no chunks", test_empty_page)
run_test("chunker: overlap between parts", test_overlap_between_parts)
run_test("chunker: page numbers and indexes", test_page_numbers_and_indexes)
run_test("embeddings: vector size is right", test_embedding_size)
run_test("embeddings: similar text is closer", test_similar_text_is_closer)
run_test("database: table and columns", test_table_and_columns)
run_test("database: HNSW and GIN indexes", test_indexes_exist)
run_test("database: row level security is on", test_rls_is_on)
run_test("database: wrong-tenant insert is blocked", test_wrong_tenant_insert_is_blocked)
run_test("database: unknown tenant sees nothing", test_unknown_tenant_sees_nothing)

print()
print(str(sum(results)) + " of " + str(len(results)) + " passed")