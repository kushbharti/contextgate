"""Create the restricted application role and enable Row-Level Security.

Written by hand: Alembic cannot autogenerate roles, functions, grants or policies.

Revision ID: 0005
Revises: 0004
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from contextgate.core.config import get_settings

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = ["users", "roles", "user_roles", "role_scopes", "refresh_tokens"]
POLICY_NAME = "tenant_isolation"


def _app_role_name() -> str:
    name = get_settings().app_db_user
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name):
        raise RuntimeError("APP_DB_USER must use lowercase letters, digits and underscores.")
    return name


def upgrade() -> None:
    role = _app_role_name()
    password = get_settings().app_db_password.get_secret_value()

    # The role name and password reach the server as settings, so they never have to be
    # written into SQL text. format(%I, %L) then quotes them correctly.
    op.execute(
        sa.text(
            "SELECT set_config('migration.app_role', :role, false), "
            "set_config('migration.app_password', :password, false)"
        ).bindparams(role=role, password=password)
    )
    op.execute(
        """
        DO $$
        DECLARE
            role_name text := current_setting('migration.app_role');
            role_password text := current_setting('migration.app_password');
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                EXECUTE format(
                    'ALTER ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE',
                    role_name, role_password);
            ELSE
                EXECUTE format(
                    'CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE',
                    role_name, role_password);
            END IF;
        END
        $$
        """
    )
    op.execute("SELECT set_config('migration.app_password', '', false)")

    # Current tenant of this transaction. NULL (no context) matches no rows: default-deny.
    # NULLIF handles the empty string PostgreSQL leaves behind after a local setting ends.
    op.execute(
        """
        CREATE FUNCTION app_current_tenant() RETURNS uuid
        LANGUAGE sql STABLE
        AS $$ SELECT CAST(NULLIF(pg_catalog.current_setting('app.current_tenant', true), '') AS uuid) $$
        """
    )

    # Login must find a tenant before any context exists. This narrow function bypasses
    # RLS for exactly one lookup: slug -> id of an active tenant.
    op.execute(
        """
        CREATE FUNCTION resolve_active_tenant_id(p_slug text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$ SELECT id FROM public.tenants WHERE slug = p_slug AND is_active $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION resolve_active_tenant_id(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION resolve_active_tenant_id(text) TO {role}")

    policy_targets = [("tenants", "id")] + [(table, "tenant_id") for table in TENANT_TABLES]
    for table, column in policy_targets:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {POLICY_NAME} ON {table} "
            f"USING ({column} = app_current_tenant()) "
            f"WITH CHECK ({column} = app_current_tenant())"
        )

    # Least privilege: tenants are read-only for the application.
    op.execute(f"GRANT SELECT ON tenants TO {role}")
    for table in TENANT_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {role}")


def downgrade() -> None:
    role = _app_role_name()

    for table in reversed(["tenants", *TENANT_TABLES]):
        op.execute(f"DROP POLICY IF EXISTS {POLICY_NAME} ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS resolve_active_tenant_id(text)")
    op.execute("DROP FUNCTION IF EXISTS app_current_tenant()")

    op.execute(
        sa.text("SELECT set_config('migration.app_role', :role, false)").bindparams(role=role)
    )
    op.execute(
        """
        DO $$
        DECLARE
            role_name text := current_setting('migration.app_role');
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                EXECUTE format('DROP OWNED BY %I', role_name);
                EXECUTE format('DROP ROLE %I', role_name);
            END IF;
        END
        $$
        """
    )
