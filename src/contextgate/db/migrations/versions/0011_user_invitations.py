"""add user_invitations table"""

from alembic import op

revision = "0011"
down_revision = "0010"  # change this if the grep line shows a different value
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE user_invitations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL,
            email text NOT NULL,
            full_name text NOT NULL,
            role_id uuid NOT NULL,
            token_hash text NOT NULL UNIQUE,
            invited_by uuid NOT NULL,
            expires_at timestamptz NOT NULL,
            accepted_at timestamptz,
            revoked_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT email_lowercase CHECK (email = lower(email)),
            FOREIGN KEY (tenant_id, role_id) REFERENCES roles (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_user_invitations_tenant_email ON user_invitations (tenant_id, email)")

    # each tenant can only see its own invitations
    op.execute("ALTER TABLE user_invitations ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON user_invitations
        USING (tenant_id = app_current_tenant())
        WITH CHECK (tenant_id = app_current_tenant())
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE ON user_invitations TO contextgate_app")

    # the API itself (not only the admin command) must now create users and give them roles.
    # Row level security still keeps every insert inside the caller's own tenant.
    op.execute("GRANT INSERT, UPDATE ON users TO contextgate_app")
    op.execute("GRANT INSERT ON user_roles TO contextgate_app")


def downgrade() -> None:
    op.execute("DROP TABLE user_invitations")
    op.execute("REVOKE INSERT ON user_roles FROM contextgate_app")
    op.execute("REVOKE INSERT, UPDATE ON users FROM contextgate_app")