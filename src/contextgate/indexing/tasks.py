import logging

from celery.signals import task_postrun

from contextgate.indexing.indexer import index_one
from contextgate.worker.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="documents.index_version", acks_late=True)
def index_version_task(tenant_id, version_id):
    count = index_one(tenant_id, version_id)
    log.info("indexed version %s: %s chunks", version_id, count)
    return count


@task_postrun.connect
def start_indexing_after_parsing(sender=None, args=None, state=None, **kwargs):
    """When parsing finishes OK, start indexing the same version."""
    if sender is not None and sender.name == "documents.process_version" and state == "SUCCESS":
        index_version_task.delay(*args)