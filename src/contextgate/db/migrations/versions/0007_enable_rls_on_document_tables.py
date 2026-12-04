"""Enable Row-Level Security on the document tables.

Written by hand: Alembic cannot autogenerate policies or grants.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

from contextgate.db.rls import disable_tenant_rls, enable_tenant_rls

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DOCUMENT_TABLES = ["documents", "document_versions", "document_acl_entries"]


def upgrade() -> None:
    for table in DOCUMENT_TABLES:
        enable_tenant_rls(table)


def downgrade() -> None:
    for table in reversed(DOCUMENT_TABLES):
        disable_tenant_rls(table)