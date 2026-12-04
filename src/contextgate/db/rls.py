"""Helpers for migrations that add tenant-scoped tables.

Every new table that holds tenant data must call enable_tenant_rls in its own migration.
The helper turns on Row-Level Security, adds the tenant_isolation policy and grants the
restricted application role its privileges.
"""

import re

from alembic import op

from contextgate.core.config import get_settings

POLICY_NAME = "tenant_isolation"


def _app_role() -> str:
    name = get_settings().app_db_user
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise RuntimeError("APP_DB_USER must use lowercase letters, digits and underscores.")
    return name


def enable_tenant_rls(
    table: str,
    *,
    tenant_column: str = "tenant_id",
    privileges: str = "SELECT, INSERT, UPDATE, DELETE",
) -> None:
    """Enable and force RLS on a table, add the tenant policy and grant privileges."""
    role = _app_role()
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {POLICY_NAME} ON {table} "
        f"USING ({tenant_column} = app_current_tenant()) "
        f"WITH CHECK ({tenant_column} = app_current_tenant())"
    )
    op.execute(f"GRANT {privileges} ON {table} TO {role}")


def disable_tenant_rls(table: str) -> None:
    """Undo enable_tenant_rls. Privileges disappear when the table is dropped."""
    op.execute(f"DROP POLICY IF EXISTS {POLICY_NAME} ON {table}")
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")