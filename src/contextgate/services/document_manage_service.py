"""Changing documents: update, delete and sharing. Only the owner may do these."""

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from contextgate.db.models import Document
from contextgate.db.repositories import document_access
from contextgate.storage.local import LocalFileStorage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AclView:
    id: uuid.UUID
    kind: str  # "role" or "user"
    role: str | None
    user_email: str | None


def _get_owned_or_404(
    session: Session, principal: Principal, document_id: uuid.UUID, *, lock: bool = False
) -> Document:
    """Missing, in another tenant and "not yours" all give the same 404."""
    document = document_access.get_owned_document(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        document_id=document_id,
        lock=lock,
    )
    if document is None:
        raise NotFoundError()
    return document


def update_document(
    session: Session,
    principal: Principal,
    document_id: uuid.UUID,
    *,
    title: str | None,
    visibility: str | None,
) -> None:
    document = _get_owned_or_404(session, principal, document_id, lock=True)
    if title is not None:
        document.title = title
    if visibility is not None:
        document.visibility = visibility
    session.commit()
    logger.info(
        "document_updated",
        extra={"user_id": str(principal.user_id), "document_id": str(document_id)},
    )


def delete_document(
    session: Session, principal: Principal, storage: LocalFileStorage, document_id: uuid.UUID
) -> None:
    document = _get_owned_or_404(session, principal, document_id, lock=True)
    folder = f"{principal.tenant_id}/{document.id}"

    document_access.delete_document(session, document_id=document.id)
    session.commit()  # the database is the source of truth, so it goes first

    try:
        storage.delete_tree(folder)
    except OSError:
        logger.warning("document_files_not_removed", extra={"document_id": str(document_id)})
    logger.info(
        "document_deleted",
        extra={"user_id": str(principal.user_id), "document_id": str(document_id)},
    )


def list_acl(session: Session, principal: Principal, document_id: uuid.UUID) -> list[AclView]:
    document = _get_owned_or_404(session, principal, document_id)
    rows = document_access.list_acl_entries(session, document_id=document.id)
    return [
        AclView(
            id=entry.id,
            kind="role" if entry.role_id is not None else "user",
            role=role_name,
            user_email=email,
        )
        for entry, role_name, email in rows
    ]


def add_acl_entry(
    session: Session,
    principal: Principal,
    document_id: uuid.UUID,
    *,
    role_name: str | None,
    user_email: str | None,
) -> AclView:
    """Share a document with one role or one user of the same tenant."""
    document = _get_owned_or_404(session, principal, document_id)

    role_id = None
    user_id = None
    if role_name is not None:
        role = document_access.find_role_by_name(
            session, tenant_id=principal.tenant_id, name=role_name
        )
        if role is None:
            raise NotFoundError("Role not found.")
        role_id = role.id
    else:
        # Looking users up by email is only allowed for people who may list users.
        if not principal.has_scope(Scope.USERS_READ):
            raise PermissionDeniedError()
        user = document_access.find_active_user_by_email(
            session, tenant_id=principal.tenant_id, email=user_email or ""
        )
        if user is None:
            raise NotFoundError("User not found.")
        user_id = user.id

    existing = document_access.find_acl_entry(
        session, document_id=document.id, role_id=role_id, user_id=user_id
    )
    if existing is not None:
        raise ConflictError("The document is already shared with that role or user.")

    try:
        entry = document_access.add_acl_entry(
            session,
            tenant_id=principal.tenant_id,
            document_id=document.id,
            role_id=role_id,
            user_id=user_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ConflictError("The document is already shared with that role or user.") from exc

    logger.info(
        "document_shared",
        extra={"user_id": str(principal.user_id), "document_id": str(document_id)},
    )
    return AclView(
        id=entry.id,
        kind="role" if role_id is not None else "user",
        role=role_name,
        user_email=user_email,
    )


def remove_acl_entry(
    session: Session, principal: Principal, document_id: uuid.UUID, entry_id: uuid.UUID
) -> None:
    document = _get_owned_or_404(session, principal, document_id)
    entry = document_access.get_acl_entry(session, document_id=document.id, entry_id=entry_id)
    if entry is None:
        raise NotFoundError()
    session.delete(entry)
    session.commit()
    logger.info(
        "document_unshared",
        extra={"user_id": str(principal.user_id), "document_id": str(document_id)},
    )