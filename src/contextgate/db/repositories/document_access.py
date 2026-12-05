"""Document queries that apply the access rule (ADR 0006), plus ACL management.

The rule lives in ONE function, _readable_by. Every query that returns documents to a
user must use it, so the database never returns a row the user may not see.
"""

import uuid

from sqlalchemy import and_, delete, exists, or_, select
from sqlalchemy.orm import Session

from contextgate.db.models import (
    Document,
    DocumentAclEntry,
    DocumentVersion,
    DocumentVisibility,
    Role,
    User,
    UserRole,
)


def _readable_by(tenant_id: uuid.UUID, user_id: uuid.UUID):
    """SQL condition: this user may read the document (visibility, owner or ACL)."""
    user_role_ids = select(UserRole.role_id).where(
        UserRole.tenant_id == tenant_id, UserRole.user_id == user_id
    )
    has_acl_entry = exists().where(
        DocumentAclEntry.document_id == Document.id,
        DocumentAclEntry.tenant_id == tenant_id,
        or_(
            DocumentAclEntry.user_id == user_id,
            DocumentAclEntry.role_id.in_(user_role_ids),
        ),
    )
    return or_(
        Document.visibility == DocumentVisibility.TENANT.value,
        Document.created_by == user_id,
        has_acl_entry,
    )


def list_readable_documents(
    session: Session, *, tenant_id: uuid.UUID, user_id: uuid.UUID, limit: int, offset: int
) -> list[Document]:
    statement = (
        select(Document)
        .where(Document.tenant_id == tenant_id, _readable_by(tenant_id, user_id))
        .order_by(Document.created_at.desc(), Document.id)
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(statement))


def get_readable_document(
    session: Session, *, tenant_id: uuid.UUID, user_id: uuid.UUID, document_id: uuid.UUID
) -> Document | None:
    statement = select(Document).where(
        Document.id == document_id,
        Document.tenant_id == tenant_id,
        _readable_by(tenant_id, user_id),
    )
    return session.scalars(statement).first()


def get_owned_document(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    lock: bool = False,
) -> Document | None:
    """Return the document only if this user created it."""
    statement = select(Document).where(
        Document.id == document_id,
        Document.tenant_id == tenant_id,
        Document.created_by == user_id,
    )
    if lock:
        statement = statement.with_for_update()
    return session.scalars(statement).first()


def get_latest_versions(
    session: Session, *, document_ids: list[uuid.UUID]
) -> dict[uuid.UUID, DocumentVersion]:
    """The highest-numbered version of each document, in one query."""
    if not document_ids:
        return {}
    statement = (
        select(DocumentVersion)
        .where(DocumentVersion.document_id.in_(document_ids))
        .distinct(DocumentVersion.document_id)
        .order_by(DocumentVersion.document_id, DocumentVersion.version_number.desc())
    )
    return {version.document_id: version for version in session.scalars(statement)}


def list_versions(session: Session, *, document_id: uuid.UUID) -> list[DocumentVersion]:
    statement = (
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number)
    )
    return list(session.scalars(statement))


def delete_document(session: Session, *, document_id: uuid.UUID) -> None:
    """Delete the row. The database cascades to versions and ACL entries."""
    session.execute(delete(Document).where(Document.id == document_id))


# ---- ACL entries -------------------------------------------------------------------


def find_role_by_name(session: Session, *, tenant_id: uuid.UUID, name: str) -> Role | None:
    statement = select(Role).where(Role.tenant_id == tenant_id, Role.name == name)
    return session.scalars(statement).first()


def find_active_user_by_email(
    session: Session, *, tenant_id: uuid.UUID, email: str
) -> User | None:
    statement = select(User).where(
        User.tenant_id == tenant_id, User.email == email, User.is_active.is_(True)
    )
    return session.scalars(statement).first()


def find_acl_entry(
    session: Session,
    *,
    document_id: uuid.UUID,
    role_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
) -> DocumentAclEntry | None:
    statement = select(DocumentAclEntry).where(DocumentAclEntry.document_id == document_id)
    if role_id is not None:
        statement = statement.where(DocumentAclEntry.role_id == role_id)
    else:
        statement = statement.where(DocumentAclEntry.user_id == user_id)
    return session.scalars(statement).first()


def add_acl_entry(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    role_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
) -> DocumentAclEntry:
    entry = DocumentAclEntry(
        tenant_id=tenant_id, document_id=document_id, role_id=role_id, user_id=user_id
    )
    session.add(entry)
    session.flush()
    return entry


def get_acl_entry(
    session: Session, *, document_id: uuid.UUID, entry_id: uuid.UUID
) -> DocumentAclEntry | None:
    statement = select(DocumentAclEntry).where(
        DocumentAclEntry.id == entry_id, DocumentAclEntry.document_id == document_id
    )
    return session.scalars(statement).first()


def list_acl_entries(
    session: Session, *, document_id: uuid.UUID
) -> list[tuple[DocumentAclEntry, str | None, str | None]]:
    """Each entry with the role name or the user email it points to."""
    statement = (
        select(DocumentAclEntry, Role.name, User.email)
        .outerjoin(
            Role,
            and_(Role.id == DocumentAclEntry.role_id, Role.tenant_id == DocumentAclEntry.tenant_id),
        )
        .outerjoin(
            User,
            and_(User.id == DocumentAclEntry.user_id, User.tenant_id == DocumentAclEntry.tenant_id),
        )
        .where(DocumentAclEntry.document_id == document_id)
        .order_by(DocumentAclEntry.created_at, DocumentAclEntry.id)
    )
    return [(entry, role_name, email) for entry, role_name, email in session.execute(statement)]