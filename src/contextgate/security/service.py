"""Safe versions of search and ask: permission, rate limit, audit and answer check."""

from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.core.errors import PermissionDeniedError
from contextgate.db.repositories import rbac
from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.generation.answer_service import Answer, ask
from contextgate.generation.prompt import NOT_FOUND_MESSAGE
from contextgate.retrieval.cli import find_user
from contextgate.retrieval.service import hybrid_search
from contextgate.security.audit import write_audit
from contextgate.security.output_guard import find_canary_leaks
from contextgate.security.rate_limit import RateLimitError, check_rate_limit


def load_principal(tenant_slug, email):
    """Build the Principal (who is asking and what they may do) for a user."""
    tenant_id, user_id = find_user(tenant_slug, email)
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        roles, scopes = rbac.get_roles_and_scopes(session, tenant_id=tenant_id, user_id=user_id)
    return Principal(user_id=user_id, tenant_id=tenant_id, email=email, roles=roles, scopes=scopes)


def check_permission(session, principal, scope, question):
    if principal.has_scope(scope.value):
        return
    write_audit(session, principal, "denied", question, note="missing " + scope.value)
    session.commit()
    raise PermissionDeniedError()


def check_limit(session, principal, question):
    try:
        check_rate_limit(principal.tenant_id, principal.user_id)
    except RateLimitError:
        write_audit(session, principal, "rate_limited", question)
        session.commit()
        raise


def secure_search(session, principal, query, limit=5):
    """The session must already have the tenant set (set_tenant_context)."""
    check_permission(session, principal, Scope.SEARCH_QUERY, query)
    check_limit(session, principal, query)

    results = hybrid_search(
        session, tenant_id=principal.tenant_id, user_id=principal.user_id, query=query, limit=limit
    )
    write_audit(
        session, principal, "search", query,
        found=len(results) > 0,
        document_ids=[result.document_id for result in results],
    )
    session.commit()
    return results


def secure_ask(session, principal, question):
    """The session must already have the tenant set (set_tenant_context)."""
    check_permission(session, principal, Scope.ANSWER_ASK, question)
    check_limit(session, principal, question)

    try:
        answer = ask(
            session, tenant_id=principal.tenant_id, user_id=principal.user_id, question=question
        )
    except Exception as error:
        session.rollback()
        write_audit(session, principal, "error", question, note=type(error).__name__)
        session.commit()
        raise

    note = ""
    leaks = find_canary_leaks(answer.text, answer.sources)
    if leaks:
        note = "blocked: " + ", ".join(leaks)
        answer = Answer(NOT_FOUND_MESSAGE, False, [])

    write_audit(
        session, principal, "answer", question,
        found=answer.found,
        document_ids=[source.document_id for source in answer.sources],
        note=note,
    )
    session.commit()
    return answer