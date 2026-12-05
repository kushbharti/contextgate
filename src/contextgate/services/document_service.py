"""Document upload and versioning use cases."""

import hashlib
import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import BinaryIO

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.core.errors import DuplicateFileError, InvalidFileError, NotFoundError
from contextgate.db.models import Document, DocumentVersion
from contextgate.db.repositories import documents
from contextgate.ingestion.validation import read_limited, sanitize_filename, validate_content
from contextgate.storage.local import LocalFileStorage

logger = logging.getLogger(__name__)

HASH_CONSTRAINT = "uq_document_versions_tenant_id_created_by_content_hash"


@dataclass(frozen=True)
class UploadResult:
    document: Document
    version: DocumentVersion


@dataclass(frozen=True)
class PreparedFile:
    data: bytes
    filename: str
    content_type: str
    content_hash: str


def _prepare_file(stream: BinaryIO, filename: str | None, max_bytes: int) -> PreparedFile:
    """Read and check the upload. Nothing is stored yet."""
    data = read_limited(stream, max_bytes)
    if not data:
        raise InvalidFileError("The file is empty.")
    safe_name = sanitize_filename(filename)
    content_type = validate_content(safe_name, data)
    return PreparedFile(
        data=data,
        filename=safe_name,
        content_type=content_type,
        content_hash=hashlib.sha256(data).hexdigest(),
    )


def _reject_duplicate(session: Session, principal: Principal, content_hash: str) -> None:
    """Friendly early check. The database constraint is the real guarantee."""
    existing = documents.find_owned_version_by_hash(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        content_hash=content_hash,
    )
    if existing is not None:
        raise DuplicateFileError(
            f"You already uploaded this file as document {existing.document_id}."
        )


def _constraint_name(error: IntegrityError) -> str | None:
    diagnostics = getattr(error.orig, "diag", None)
    return getattr(diagnostics, "constraint_name", None)


def _store_and_commit(
    session: Session,
    storage: LocalFileStorage,
    *,
    storage_key: str,
    data: bytes,
    create_rows: Callable[[], UploadResult],
) -> UploadResult:
    """Save the file, create the rows, commit. On any failure remove the file again."""
    storage.save(storage_key, data)
    try:
        result = create_rows()
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        storage.delete(storage_key)
        if _constraint_name(exc) == HASH_CONSTRAINT:
            # Two identical uploads at the same moment: the database let only one win.
            raise DuplicateFileError() from exc
        raise
    except Exception:
        session.rollback()
        storage.delete(storage_key)
        raise
    return result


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
    """Create a new document with version 1.

    The tenant and the owner come from the verified principal, never from the request.
    """
    prepared = _prepare_file(stream, filename, max_bytes)
    _reject_duplicate(session, principal, prepared.content_hash)

    clean_title = (title or "").strip() or os.path.splitext(prepared.filename)[0]
    document_id = uuid.uuid4()
    version_id = uuid.uuid4()
    # Only IDs in the key. Nothing from the client ends up in the disk path.
    storage_key = f"{principal.tenant_id}/{document_id}/{version_id}"

    def create_rows() -> UploadResult:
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
            filename=prepared.filename,
            content_type=prepared.content_type,
            size_bytes=len(prepared.data),
            content_hash=prepared.content_hash,
            storage_key=storage_key,
            created_by=principal.user_id,
        )
        return UploadResult(document=document, version=version)

    result = _store_and_commit(
        session, storage, storage_key=storage_key, data=prepared.data, create_rows=create_rows
    )
    logger.info(
        "document_uploaded",
        extra={
            "tenant_id": str(principal.tenant_id),
            "user_id": str(principal.user_id),
            "document_id": str(document_id),
            "size_bytes": len(prepared.data),
        },
    )
    return result


def add_version(
    session: Session,
    principal: Principal,
    storage: LocalFileStorage,
    *,
    document_id: uuid.UUID,
    stream: BinaryIO,
    filename: str | None,
    max_bytes: int,
) -> UploadResult:
    """Add a new version to a document the caller owns."""
    prepared = _prepare_file(stream, filename, max_bytes)

    # Lock the document row, so two uploads cannot pick the same version number.
    document = documents.get_document_for_update(
        session, tenant_id=principal.tenant_id, document_id=document_id
    )
    # Missing, in another tenant (hidden by RLS) and "not yours" all look the same.
    if document is None or document.created_by != principal.user_id:
        raise NotFoundError()

    _reject_duplicate(session, principal, prepared.content_hash)

    version_number = documents.get_latest_version_number(session, document_id=document.id) + 1
    version_id = uuid.uuid4()
    storage_key = f"{principal.tenant_id}/{document.id}/{version_id}"

    def create_rows() -> UploadResult:
        version = documents.create_version(
            session,
            version_id=version_id,
            document_id=document.id,
            tenant_id=principal.tenant_id,
            version_number=version_number,
            filename=prepared.filename,
            content_type=prepared.content_type,
            size_bytes=len(prepared.data),
            content_hash=prepared.content_hash,
            storage_key=storage_key,
            created_by=principal.user_id,
        )
        return UploadResult(document=document, version=version)

    result = _store_and_commit(
        session, storage, storage_key=storage_key, data=prepared.data, create_rows=create_rows
    )
    logger.info(
        "document_version_added",
        extra={
            "tenant_id": str(principal.tenant_id),
            "user_id": str(principal.user_id),
            "document_id": str(document.id),
            "version_number": version_number,
        },
    )
    return result