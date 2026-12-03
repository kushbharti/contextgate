"""Role-to-scope mapping."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from contextgate.db.base import Base


class RoleScope(Base):
    """A scope granted to a role. The role must belong to the same tenant."""

    __tablename__ = "role_scopes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["roles.tenant_id", "roles.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("scope ~ '^[a-z_]+:[a-z_]+$'", name="scope_format"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column()
