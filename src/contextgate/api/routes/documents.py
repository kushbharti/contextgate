"""Document routes."""

import uuid
from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from contextgate.api.dependencies import SessionDep, require_scope
from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.core.config import Settings, get_settings
from contextgate.db.models import DocumentVisibility
from contextgate.services import document_manage_service, document_query_service, document_service
from contextgate.storage.local import LocalFileStorage, get_storage
from contextgate.worker.tasks import enqueue_processing

router = APIRouter(prefix="/documents", tags=["documents"])

ReaderDep = Annotated[Principal, Depends(require_scope(Scope.DOCUMENTS_READ))]
WriterDep = Annotated[Principal, Depends(require_scope(Scope.DOCUMENTS_WRITE))]
DeleterDep = Annotated[Principal, Depends(require_scope(Scope.DOCUMENTS_DELETE))]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StorageDep = Annotated[LocalFileStorage, Depends(get_storage)]
FileDep = Annotated[UploadFile, File(description="PDF, DOCX, TXT or MD file")]


# ---- response and request models ---------------------------------------------------


class VersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    filename: str
    content_type: str
    size_bytes: int
    content_hash: str
    status: str


class DocumentUploadResponse(BaseModel):
    id: uuid.UUID
    title: str
    visibility: str
    created_by: uuid.UUID
    version: VersionResponse


class VersionUploadResponse(BaseModel):
    document_id: uuid.UUID
    version: VersionResponse


class LatestVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version_number: int
    filename: str
    content_type: str
    size_bytes: int
    status: str


class VersionDetailResponse(VersionResponse):
    error_message: str | None
    created_at: datetime
    processed_at: datetime | None


class DocumentSummaryResponse(BaseModel):
    id: uuid.UUID
    title: str
    visibility: str
    created_by: uuid.UUID
    is_owner: bool
    created_at: datetime
    latest_version: LatestVersionResponse | None


class DocumentDetailResponse(DocumentSummaryResponse):
    versions: list[VersionDetailResponse]


class DocumentUpdateRequest(BaseModel):
    # Unknown fields (for example created_by) are rejected, not ignored.
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    visibility: DocumentVisibility | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be empty.")
        return value

    @model_validator(mode="after")
    def need_one_field(self) -> Self:
        if self.title is None and self.visibility is None:
            raise ValueError("Send at least one of: title, visibility.")
        return self


class AclCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str | None = Field(default=None, min_length=1, max_length=100)
    user_email: str | None = Field(default=None, min_length=3, max_length=320)

    @field_validator("role")
    @classmethod
    def clean_role(cls, value: str | None) -> str | None:
        return value.strip() if value else value

    @field_validator("user_email")
    @classmethod
    def clean_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else value

    @model_validator(mode="after")
    def exactly_one_target(self) -> Self:
        if (self.role is None) == (self.user_email is None):
            raise ValueError("Send exactly one of: role, user_email.")
        return self


class AclEntryResponse(BaseModel):
    id: uuid.UUID
    kind: str
    role: str | None
    user_email: str | None


# ---- helpers -----------------------------------------------------------------------


def _summary(view: document_query_service.DocumentSummaryView) -> DocumentSummaryResponse:
    document = view.document
    latest = view.latest_version
    return DocumentSummaryResponse(
        id=document.id,
        title=document.title,
        visibility=document.visibility,
        created_by=document.created_by,
        is_owner=view.is_owner,
        created_at=document.created_at,
        latest_version=LatestVersionResponse.model_validate(latest) if latest else None,
    )


def _detail(view: document_query_service.DocumentDetailView) -> DocumentDetailResponse:
    versions = []
    for version in view.versions:
        item = VersionDetailResponse.model_validate(version, from_attributes=True)
        if not view.summary.is_owner:
            item = item.model_copy(update={"error_message": None})  # owners only
        versions.append(item)
    return DocumentDetailResponse(**_summary(view.summary).model_dump(), versions=versions)


def _acl_response(view: document_manage_service.AclView) -> AclEntryResponse:
    return AclEntryResponse(
        id=view.id, kind=view.kind, role=view.role, user_email=view.user_email
    )


# ---- upload ------------------------------------------------------------------------


@router.post("", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    principal: WriterDep,
    session: SessionDep,
    settings: SettingsDep,
    storage: StorageDep,
    file: FileDep,
    title: Annotated[str | None, Form(max_length=300)] = None,
    visibility: Annotated[DocumentVisibility, Form()] = DocumentVisibility.RESTRICTED,
) -> DocumentUploadResponse:
    """Upload a new document. Requires the documents:write scope."""
    result = document_service.upload_document(
        session,
        principal,
        storage,
        stream=file.file,
        filename=file.filename,
        title=title,
        visibility=visibility.value,
        max_bytes=settings.max_upload_bytes,
    )
    enqueue_processing(principal.tenant_id, result.version.id)
    return DocumentUploadResponse(
        id=result.document.id,
        title=result.document.title,
        visibility=result.document.visibility,
        created_by=result.document.created_by,
        version=VersionResponse.model_validate(result.version),
    )


@router.post(
    "/{document_id}/versions",
    response_model=VersionUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_version(
    document_id: uuid.UUID,
    principal: WriterDep,
    session: SessionDep,
    settings: SettingsDep,
    storage: StorageDep,
    file: FileDep,
) -> VersionUploadResponse:
    """Add a new version to a document you own. Requires the documents:write scope."""
    result = document_service.add_version(
        session,
        principal,
        storage,
        document_id=document_id,
        stream=file.file,
        filename=file.filename,
        max_bytes=settings.max_upload_bytes,
    )
    enqueue_processing(principal.tenant_id, result.version.id)
    return VersionUploadResponse(
        document_id=result.document.id,
        version=VersionResponse.model_validate(result.version),
    )


# ---- read --------------------------------------------------------------------------


@router.get("", response_model=list[DocumentSummaryResponse])
def list_documents(
    principal: ReaderDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentSummaryResponse]:
    """List the documents you may read. Requires the documents:read scope."""
    views = document_query_service.list_documents(session, principal, limit=limit, offset=offset)
    return [_summary(view) for view in views]


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def read_document(
    document_id: uuid.UUID, principal: ReaderDep, session: SessionDep
) -> DocumentDetailResponse:
    """One document with its versions. Hidden documents return 404."""
    return _detail(document_query_service.get_document(session, principal, document_id))


# ---- manage (owner only) -----------------------------------------------------------


@router.patch("/{document_id}", response_model=DocumentDetailResponse)
def update_document(
    document_id: uuid.UUID,
    body: DocumentUpdateRequest,
    principal: WriterDep,
    session: SessionDep,
) -> DocumentDetailResponse:
    """Change the title or visibility of a document you own."""
    document_manage_service.update_document(
        session,
        principal,
        document_id,
        title=body.title,
        visibility=body.visibility.value if body.visibility else None,
    )
    return _detail(document_query_service.get_document(session, principal, document_id))


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID, principal: DeleterDep, session: SessionDep, storage: StorageDep
) -> Response:
    """Delete a document you own, with its versions, shares and stored files."""
    document_manage_service.delete_document(session, principal, storage, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{document_id}/acl", response_model=list[AclEntryResponse])
def list_acl(
    document_id: uuid.UUID, principal: WriterDep, session: SessionDep
) -> list[AclEntryResponse]:
    """Who the document is shared with. Owner only."""
    return [_acl_response(view) for view in document_manage_service.list_acl(session, principal, document_id)]


@router.post(
    "/{document_id}/acl", response_model=AclEntryResponse, status_code=status.HTTP_201_CREATED
)
def add_acl_entry(
    document_id: uuid.UUID,
    body: AclCreateRequest,
    principal: WriterDep,
    session: SessionDep,
) -> AclEntryResponse:
    """Share the document with one role or one user. Owner only."""
    view = document_manage_service.add_acl_entry(
        session, principal, document_id, role_name=body.role, user_email=body.user_email
    )
    return _acl_response(view)


@router.delete("/{document_id}/acl/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_acl_entry(
    document_id: uuid.UUID, entry_id: uuid.UUID, principal: WriterDep, session: SessionDep
) -> Response:
    """Stop sharing. Owner only."""
    document_manage_service.remove_acl_entry(session, principal, document_id, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)