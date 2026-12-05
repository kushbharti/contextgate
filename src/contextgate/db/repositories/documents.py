"""Database access for documents and their versions."""

import uuid

from sqlalchemy import func, select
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


def get_version(session: Session, version_id: uuid.UUID) -> DocumentVersion | None:
    return session.get(DocumentVersion, version_id)


def get_document_for_update(
    session: Session, *, tenant_id: uuid.UUID, document_id: uuid.UUID
) -> Document | None:
    """Load a document and lock its row, so two uploads cannot take the same version number."""
    statement = (
        select(Document)
        .where(Document.id == document_id, Document.tenant_id == tenant_id)
        .with_for_update()
    )
    return session.execute(statement).scalar_one_or_none()


def get_latest_version_number(session: Session, *, document_id: uuid.UUID) -> int:
    statement = select(func.max(DocumentVersion.version_number)).where(
        DocumentVersion.document_id == document_id
    )
    return session.execute(statement).scalar_one() or 0


def find_owned_version_by_hash(
    session: Session, *, tenant_id: uuid.UUID, user_id: uuid.UUID, content_hash: str
) -> DocumentVersion | None:
    """Find a version with the same content that this user uploaded before."""
    statement = select(DocumentVersion).where(
        DocumentVersion.tenant_id == tenant_id,
        DocumentVersion.created_by == user_id,
        DocumentVersion.content_hash == content_hash,
    )
    return session.execute(statement).scalars().first()