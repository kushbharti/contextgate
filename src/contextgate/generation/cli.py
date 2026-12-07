"""How to use:
  uv run python -m contextgate.generation.cli acme-hospital doctor@acme.test "your question"
"""

import sys

from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.generation.answer_service import ask
from contextgate.retrieval.cli import find_user


def ask_as(tenant_slug, email, question):
    tenant_id, user_id = find_user(tenant_slug, email)
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        return ask(session, tenant_id=tenant_id, user_id=user_id, question=question)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)
    answer = ask_as(sys.argv[1], sys.argv[2], sys.argv[3])
    print("ANSWER:", answer.text)
    for source in answer.sources:
        print("  source:", source.document_title, "(page " + str(source.page_number) + ")")