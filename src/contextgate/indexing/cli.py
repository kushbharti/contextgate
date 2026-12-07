"""How to use:
  uv run python -m contextgate.indexing.cli index-pending
  uv run python -m contextgate.indexing.cli status
"""

import sys

from sqlalchemy import text

from contextgate.db.session import get_admin_session_factory
from contextgate.indexing.indexer import index_one
from contextgate.indexing.store import find_versions_without_chunks


def index_pending():
    with get_admin_session_factory()() as admin:
        pending = find_versions_without_chunks(admin)
    print(len(pending), "version(s) to index")
    for version_id, tenant_id in pending:
        try:
            count = index_one(tenant_id, version_id)
            print("  OK  ", version_id, count, "chunks")
        except Exception as error:  # keep going with the next version
            print("  FAIL", version_id, error)


def status():
    with get_admin_session_factory()() as admin:
        chunks = admin.execute(text("SELECT count(*) FROM document_chunks")).scalar()
        versions = admin.execute(text("SELECT count(DISTINCT version_id) FROM document_chunks")).scalar()
    print("chunks =", chunks, " indexed_versions =", versions)


command = sys.argv[1] if len(sys.argv) > 1 else ""
if command == "index-pending":
    index_pending()
elif command == "status":
    status()
else:
    print(__doc__)