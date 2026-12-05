"""Document, document version and document access-control models."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from contextgate.db.base import Base
from contextgate.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class DocumentVisibility(StrEnum):
    """Who may read a document besides its owner and its ACL entries."""

    RESTRICTED = "restricted"
    TENANT = "tenant"


class VersionStatus(StrEnum):
    """Processing state of an uploaded document version."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A logical document. Its content lives in versions."""

    __tablename__ = "documents"
    __table_args__ = (
        # Target for composite foreign keys that must stay inside one tenant.
        UniqueConstraint("tenant_id", "id", name="uq_documents_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("visibility IN ('restricted', 'tenant')", name="visibility_values"),
        Index("ix_documents_tenant_id_created_at", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(300))
    visibility: Mapped[str] = mapped_column(
        String(20),
        default=DocumentVisibility.RESTRICTED.value,
        server_default=text("'restricted'"),
    )
    created_by: Mapped[uuid.UUID] = mapped_column()


class DocumentVersion(UUIDPrimaryKeyMixin, Base):
    """One uploaded version of a document."""

    __tablename__ = "document_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "document_id", "version_number", name="uq_document_versions_document_id_version_number"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_document_versions_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "created_by",
            "content_hash",
            name="uq_document_versions_tenant_id_created_by_content_hash",
        ),
        CheckConstraint("version_number >= 1", name="version_number_positive"),
        CheckConstraint("size_bytes >= 0", name="size_bytes_nonnegative"),
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'ready', 'failed')", name="status_values"
        ),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="content_hash_format"),
        Index("ix_document_versions_tenant_id_content_hash", "tenant_id", "content_hash"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column()
    document_id: Mapped[uuid.UUID] = mapped_column()
    version_number: Mapped[int] = mapped_column()
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_hash: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(
        String(20),
        default=VersionStatus.UPLOADED.value,
        server_default=text("'uploaded'"),
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentAclEntry(UUIDPrimaryKeyMixin, Base):
    """Grants read access on one document to exactly one role or one user."""

    __tablename__ = "document_acl_entries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            ondelete="CASCADE",
        ),
        # When role_id or user_id is NULL its foreign key is skipped. When it is set, the
        # composite key forces the role or user to belong to the same tenant.
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["roles.tenant_id", "roles.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("(role_id IS NULL) <> (user_id IS NULL)", name="exactly_one_principal"),
        Index(
            "uq_document_acl_entries_document_id_role_id",
            "document_id",
            "role_id",
            unique=True,
            postgresql_where=text("role_id IS NOT NULL"),
        ),
        Index(
            "uq_document_acl_entries_document_id_user_id",
            "document_id",
            "user_id",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column()
    document_id: Mapped[uuid.UUID] = mapped_column()
    role_id: Mapped[uuid.UUID | None] = mapped_column()
    user_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )