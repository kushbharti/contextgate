"""Developer command: queue parsing for versions that were never processed.

Usage:
    uv run python -m contextgate.ingestion.requeue            (only 'uploaded' versions)
    uv run python -m contextgate.ingestion.requeue --failed   (also retry 'failed' ones)

It uses the admin connection to find versions across all tenants. Each job still runs
in the worker with the correct tenant.
"""

import sys

from sqlalchemy import select

from contextgate.db.models import DocumentVersion, VersionStatus
from contextgate.db.session import get_admin_session_factory
from contextgate.worker.tasks import enqueue_processing


def main(argv: list[str]) -> int:
    statuses = [VersionStatus.UPLOADED.value]
    if "--failed" in argv:
        statuses.append(VersionStatus.FAILED.value)

    statement = (
        select(DocumentVersion.tenant_id, DocumentVersion.id)
        .where(DocumentVersion.status.in_(statuses))
        .order_by(DocumentVersion.created_at)
    )
    with get_admin_session_factory()() as session:
        rows = session.execute(statement).all()

    queued = sum(1 for tenant_id, version_id in rows if enqueue_processing(tenant_id, version_id))
    print(f"Queued {queued} of {len(rows)} versions.")
    return 0 if queued == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))