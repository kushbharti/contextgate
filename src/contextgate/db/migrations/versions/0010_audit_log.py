"""add audit_log table (append only)"""

from alembic import op

revision = "0010"
down_revision = "0009"  # change this if the grep line shows a different value
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE audit_log (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL,
            user_id uuid NOT NULL,
            action text NOT NULL,
            question text NOT NULL DEFAULT '',
            found boolean,
            document_ids uuid[] NOT NULL DEFAULT '{}',
            note text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_audit_log_tenant_created ON audit_log (tenant_id, created_at DESC)")

    # each tenant can only see its own log
    op.execute("ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON audit_log
        USING (tenant_id = app_current_tenant())
        WITH CHECK (tenant_id = app_current_tenant())
    """)

    # append only: the app can add and read rows, but never change or delete them
    op.execute("GRANT SELECT, INSERT ON audit_log TO contextgate_app")


def downgrade() -> None:
    op.execute("DROP TABLE audit_log")