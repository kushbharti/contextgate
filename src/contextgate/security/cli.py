"""How to use:
  uv run python -m contextgate.security.cli acme-hospital doctor@acme.test "your question"
"""

import sys

from contextgate.core.errors import AppError
from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.security.service import load_principal, secure_ask

if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)

    principal = load_principal(sys.argv[1], sys.argv[2])
    print("scopes:", sorted(principal.scopes))
    with get_session_factory()() as session:
        set_tenant_context(session, principal.tenant_id)
        try:
            answer = secure_ask(session, principal, sys.argv[3])
            print("ANSWER:", answer.text)
        except AppError as error:
            print("REFUSED:", type(error).__name__)