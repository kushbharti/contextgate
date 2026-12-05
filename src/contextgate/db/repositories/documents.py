"""Database access for documents and their versions."""

import uuid

from sqlalchemy.orm import Session

from contextgate.db.models import Document, DocumentVersion, VersionStatus


def create_document(
    session: Session,
    *,
    document_id: uuid.UUID,
    tenant_id: uuid.UUID,
    title: str,
    visibility: str,
    created_by: uuid.UUID,
) -> Document:
    document = Document(
        id=document_id,
        tenant_id=tenant_id,
        title=title,
        visibility=visibility,
        created_by=created_by,
    )
    session.add(document)
    session.flush()  # the version row needs this document to exist first
    return document


def create_version(
    session: Session,
    *,
    version_id: uuid.UUID,
    document_id: uuid.UUID,
    tenant_id: uuid.UUID,
    version_number: int,
    filename: str,
    content_type: str,
    size_bytes: int,
    content_hash: str,
    storage_key: str,
    created_by: uuid.UUID,
) -> DocumentVersion:
    version = DocumentVersion(
        id=version_id,
        tenant_id=tenant_id,
        document_id=document_id,
        version_number=version_number,
        filename=filename,
        content_type=content_type,
        size_bytes=size_bytes,
        content_hash=content_hash,
        storage_key=storage_key,
        status=VersionStatus.UPLOADED.value,
        created_by=created_by,
    )
    session.add(version)
    session.flush()
    return version