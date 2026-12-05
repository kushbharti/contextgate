"""Background tasks and the helper that queues them."""

import logging
import uuid

from contextgate.core.errors import NotFoundError
from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.services import ingestion_service
from contextgate.storage.local import get_storage
from contextgate.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="documents.process_version")
def process_version_task(tenant_id: str, version_id: str) -> str:
    """Parse one uploaded version.

    The worker uses the restricted database role and scopes the session to the tenant
    from the message, so Row-Level Security still applies here. A version that does not
    belong to that tenant simply cannot be seen.
    """
    tenant_uuid = uuid.UUID(tenant_id)
    version_uuid = uuid.UUID(version_id)

    with get_session_factory()() as session:
        set_tenant_context(session, tenant_uuid)
        try:
            version = ingestion_service.process_version(
                session, get_storage(), version_id=version_uuid, include_processing=True
            )
        except NotFoundError:
            logger.warning(
                "process_task_version_not_found",
                extra={"tenant_id": tenant_id, "version_id": version_id},
            )
            return "not_found"
    return version.status


def enqueue_processing(tenant_id: uuid.UUID | str, version_id: uuid.UUID | str) -> bool:
    """Queue a parsing job. Returns False when Redis cannot be reached.

    A failure here must never break the upload: the version stays 'uploaded' and
    can be queued again later with the requeue command.
    """
    try:
        process_version_task.delay(str(tenant_id), str(version_id))
    except Exception as exc:
        logger.warning(
            "enqueue_failed",
            extra={
                "tenant_id": str(tenant_id),
                "version_id": str(version_id),
                "error": type(exc).__name__,
            },
        )
        return False
    return True