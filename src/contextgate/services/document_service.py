"""Document upload use case."""

import hashlib
import logging
import os
import uuid
from dataclasses import dataclass
from typing import BinaryIO

from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.db.models import Document, DocumentVersion
from contextgate.db.repositories import documents
from contextgate.ingestion.validation import read_limited, sanitize_filename, validate_content
from contextgate.core.errors import InvalidFileError
from contextgate.storage.local import LocalFileStorage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UploadResult:
    document: Document
    version: DocumentVersion


def upload_document(
    session: Session,
    principal: Principal,
    storage: LocalFileStorage,
    *,
    stream: BinaryIO,
    filename: str | None,
    title: str | None,
    visibility: str,
    max_bytes: int,
) -> UploadResult:
    """Validate the file, store it, and create the document with version 1.

    The tenant and the owner come from the verified principal, never from the request.
    """
    data = read_limited(stream, max_bytes)
    if not data:
        raise InvalidFileError("The file is empty.")

    safe_name = sanitize_filename(filename)
    content_type = validate_content(safe_name, data)

    clean_title = (title or "").strip() or os.path.splitext(safe_name)[0]
    content_hash = hashlib.sha256(data).hexdigest()

    document_id = uuid.uuid4()
    version_id = uuid.uuid4()
    # Only IDs in the key. Nothing from the client ends up in the disk path.
    storage_key = f"{principal.tenant_id}/{document_id}/{version_id}"

    storage.save(storage_key, data)
    try:
        document = documents.create_document(
            session,
            document_id=document_id,
            tenant_id=principal.tenant_id,
            title=clean_title,
            visibility=visibility,
            created_by=principal.user_id,
        )
        version = documents.create_version(
            session,
            version_id=version_id,
            document_id=document_id,
            tenant_id=principal.tenant_id,
            version_number=1,
            filename=safe_name,
            content_type=content_type,
            size_bytes=len(data),
            content_hash=content_hash,
            storage_key=storage_key,
            created_by=principal.user_id,
        )
        session.commit()
    except Exception:
        # If the database fails, do not leave an orphan file behind.
        session.rollback()
        storage.delete(storage_key)
        raise

    logger.info(
        "document_uploaded",
        extra={
            "tenant_id": str(principal.tenant_id),
            "user_id": str(principal.user_id),
            "document_id": str(document_id),
            "size_bytes": len(data),
        },
    )
    return UploadResult(document=document, version=version)