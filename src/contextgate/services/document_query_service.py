"""Reading documents. Every query applies the access rule."""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from contextgate.auth.principal import Principal
from contextgate.core.errors import NotFoundError
from contextgate.db.models import Document, DocumentVersion
from contextgate.db.repositories import document_access


@dataclass(frozen=True)
class DocumentSummaryView:
    document: Document
    latest_version: DocumentVersion | None
    is_owner: bool


@dataclass(frozen=True)
class DocumentDetailView:
    summary: DocumentSummaryView
    versions: list[DocumentVersion]


def list_documents(
    session: Session, principal: Principal, *, limit: int, offset: int
) -> list[DocumentSummaryView]:
    documents = document_access.list_readable_documents(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        limit=limit,
        offset=offset,
    )
    latest = document_access.get_latest_versions(
        session, document_ids=[document.id for document in documents]
    )
    return [
        DocumentSummaryView(
            document=document,
            latest_version=latest.get(document.id),
            is_owner=document.created_by == principal.user_id,
        )
        for document in documents
    ]


def get_document(
    session: Session, principal: Principal, document_id: uuid.UUID
) -> DocumentDetailView:
    document = document_access.get_readable_document(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        document_id=document_id,
    )
    if document is None:
        # Missing and "not allowed to see" look exactly the same.
        raise NotFoundError()
    versions = document_access.list_versions(session, document_id=document.id)
    summary = DocumentSummaryView(
        document=document,
        latest_version=versions[-1] if versions else None,
        is_owner=document.created_by == principal.user_id,
    )
    return DocumentDetailView(summary=summary, versions=versions)