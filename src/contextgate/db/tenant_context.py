"""Transaction-local tenant context for PostgreSQL Row-Level Security.

Policies compare each row's tenant to the ``app.current_tenant`` setting. The setting is
applied with ``set_config(..., is_local => true)``, so it ends with the transaction. The
tenant id is remembered on the session and re-applied whenever a new transaction begins,
so a commit in the middle of a request cannot silently drop the context.
"""

import uuid

from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, SessionTransaction

_SET_TENANT = text("SELECT set_config('app.current_tenant', :tenant_id, true)")


def set_tenant_context(session: Session, tenant_id: uuid.UUID) -> None:
    """Scope this session to one tenant. Only call with an id from a verified source."""
    session.info["tenant_id"] = str(tenant_id)
    session.execute(_SET_TENANT, {"tenant_id": str(tenant_id)})


@event.listens_for(Session, "after_begin")
def _apply_tenant_context(
    session: Session, transaction: SessionTransaction, connection: Connection
) -> None:
    tenant_id = session.info.get("tenant_id")
    if tenant_id is not None:
        connection.execute(_SET_TENANT, {"tenant_id": tenant_id})
