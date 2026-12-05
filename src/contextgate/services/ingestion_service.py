"""Parse an uploaded version and record the result."""

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from contextgate.core.errors import NotFoundError
from contextgate.db.models import DocumentVersion, VersionStatus
from contextgate.db.repositories import documents
from contextgate.ingestion.parsers import ParsedDocument, ParsingError, parse_document
from contextgate.storage.local import LocalFileStorage

logger = logging.getLogger(__name__)

PARSED_SUFFIX = ".parsed.json"


def parsed_key(storage_key: str) -> str:
    return storage_key + PARSED_SUFFIX


def _to_json(parsed: ParsedDocument) -> bytes:
    payload = {
        "version": 1,
        "char_count": parsed.char_count,
        "pages": [{"number": page.number, "text": page.text} for page in parsed.pages],
    }
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _mark_failed(session: Session, version_id: uuid.UUID, message: str) -> DocumentVersion:
    session.rollback()  # forget any half-finished work before recording the failure
    version = documents.get_version(session, version_id)
    version.status = VersionStatus.FAILED.value
    version.error_message = message
    version.processed_at = datetime.now(UTC)
    session.commit()
    return version


def process_version(
    session: Session,
    storage: LocalFileStorage,
    *,
    version_id: uuid.UUID,
    include_processing: bool = False,
) -> DocumentVersion:
    """Parse one version. Safe to call again: finished or running versions are left alone.

    The session must already be scoped to the version's tenant (or be an admin session).
    """
    version = documents.get_version(session, version_id)
    if version is None:
        raise NotFoundError("Version not found.")
    
    runnable = {VersionStatus.UPLOADED.value, VersionStatus.FAILED.value}
    if include_processing:
        # The worker may be re-running a job whose earlier worker crashed mid-way.
        runnable.add(VersionStatus.PROCESSING.value)
    if version.status not in runnable:
        return version

    version.status = VersionStatus.PROCESSING.value
    version.error_message = None
    session.commit()

    try:
        data = storage.read(version.storage_key)
        if hashlib.sha256(data).hexdigest() != version.content_hash:
            return _mark_failed(session, version_id, "The stored file does not match its hash.")

        parsed = parse_document(version.content_type, data)
        storage.save(parsed_key(version.storage_key), _to_json(parsed))

        version.status = VersionStatus.READY.value
        version.processed_at = datetime.now(UTC)
        session.commit()
    except ParsingError as exc:
        return _mark_failed(session, version_id, exc.message)
    except Exception:
        logger.exception("version_processing_failed", extra={"version_id": str(version_id)})
        return _mark_failed(session, version_id, "Processing failed. Please try again later.")

    logger.info(
        "version_processed",
        extra={"version_id": str(version_id), "pages": len(parsed.pages)},
    )
    return version