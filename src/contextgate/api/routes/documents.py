"""Document routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import BaseModel, ConfigDict

from contextgate.worker.tasks import enqueue_processing
from contextgate.api.dependencies import SessionDep, require_scope
from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.core.config import Settings, get_settings
from contextgate.db.models import DocumentVisibility
from contextgate.services import document_service
from contextgate.storage.local import LocalFileStorage, get_storage

router = APIRouter(prefix="/documents", tags=["documents"])

WriterDep = Annotated[Principal, Depends(require_scope(Scope.DOCUMENTS_WRITE))]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StorageDep = Annotated[LocalFileStorage, Depends(get_storage)]
FileDep = Annotated[UploadFile, File(description="PDF, DOCX, TXT or MD file")]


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