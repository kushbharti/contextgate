"""How to use:
  uv run python -m contextgate.mcp_server.make_token acme-hospital doctor@acme.test
Prints an access token that works for 15 minutes.
"""

import getpass
import sys

from contextgate.db.session import get_session_factory
from contextgate.services import auth_service

if len(sys.argv) != 3:
    print(__doc__)
    sys.exit(1)

password = getpass.getpass("Password: ")
with get_session_factory()() as session:
    tokens = auth_service.login(
        session, tenant_slug=sys.argv[1], email=sys.argv[2], password=password
    )
    session.commit()
print(tokens.access_token)