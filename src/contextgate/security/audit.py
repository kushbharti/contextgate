"""Write one row to the audit log."""

from sqlalchemy import text


def write_audit(session, principal, action, question, found=None, document_ids=None, note=""):
    """action is one of: search, answer, denied, rate_limited, error."""
    session.execute(
        text("""
            INSERT INTO audit_log
                (tenant_id, user_id, action, question, found, document_ids, note)
            VALUES
                (:tenant_id, :user_id, :action, :question, :found,
                 CAST(:document_ids AS uuid[]), :note)
        """),
        {
            "tenant_id": principal.tenant_id,
            "user_id": principal.user_id,
            "action": action,
            "question": question[:300],  # do not store very long text
            "found": found,
            "document_ids": document_ids or [],
            "note": note,
        },
    )