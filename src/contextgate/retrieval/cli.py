"""How to use:
  uv run python -m contextgate.retrieval.cli acme-hospital doctor@acme.test "your question"
"""

import sys

from sqlalchemy import text

from contextgate.db.session import get_admin_session_factory, get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.retrieval.service import hybrid_search


def find_user(tenant_slug, email):
    """Returns (tenant_id, user_id) for a user. Uses the admin connection."""
    with get_admin_session_factory()() as admin:
        row = admin.execute(
            text("""
                SELECT u.tenant_id, u.id FROM users u
                JOIN tenants t ON t.id = u.tenant_id
                WHERE t.slug = :slug AND u.email = :email
            """),
            {"slug": tenant_slug, "email": email},
        ).first()
    if row is None:
        raise ValueError("User not found: " + email)
    return row[0], row[1]


def search_as(tenant_id, user_id, question, limit=5):
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        return hybrid_search(
            session, tenant_id=tenant_id, user_id=user_id, query=question, limit=limit
        )


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)
    tenant_id, user_id = find_user(sys.argv[1], sys.argv[2])
    results = search_as(tenant_id, user_id, sys.argv[3])
    print(len(results), "result(s)")
    for number, result in enumerate(results, start=1):
        print(f"{number}. [{result.score:.4f}] {result.document_title} (page {result.page_number})")
        print("   " + result.content[:150].replace("\n", " "))