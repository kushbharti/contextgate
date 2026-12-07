from uuid import UUID, uuid4

from sqlalchemy import text

from contextgate.db.session import get_admin_session_factory, get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.embeddings.jina import embed_query
from contextgate.indexing.store import vector_to_text

problems = []
admin = get_admin_session_factory()()

total = admin.execute(text("SELECT count(*) FROM document_chunks")).scalar()
print("chunks:", total)
if total == 0:
    problems.append("no chunks found")

without = admin.execute(text(
    "SELECT count(*) FROM document_versions v WHERE NOT EXISTS "
    "(SELECT 1 FROM document_chunks c WHERE c.version_id = v.id)")).scalar()
if without > 0:
    problems.append(str(without) + " version(s) have no chunks")

question = vector_to_text(embed_query("How many days of annual leave do I get?"))
tenants = [row[0] for row in admin.execute(text("SELECT DISTINCT tenant_id FROM document_chunks"))]

for tenant in tenants:
    expected = admin.execute(
        text("SELECT count(*) FROM document_chunks WHERE tenant_id = :t"), {"t": tenant}
    ).scalar()
    with get_session_factory()() as session:
        set_tenant_context(session, UUID(str(tenant)))
        seen = session.execute(text("SELECT count(*) FROM document_chunks")).scalar()
        top = session.execute(
            text("SELECT heading FROM document_chunks "
                 "ORDER BY embedding <=> CAST(:q AS vector) LIMIT 3"),
            {"q": question},
        ).all()
    print("tenant", str(tenant)[:8], "sees", seen, "of", expected, "| top:", [r[0] for r in top])
    if seen != expected:
        problems.append("wrong chunk count for tenant " + str(tenant))

with get_session_factory()() as session:
    set_tenant_context(session, uuid4())
    stranger = session.execute(text("SELECT count(*) FROM document_chunks")).scalar()
print("unknown tenant sees:", stranger)
if stranger != 0:
    problems.append("an unknown tenant can see chunks")

print("PASS" if not problems else "FAIL: " + str(problems))