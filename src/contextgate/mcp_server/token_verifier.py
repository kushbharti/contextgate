"""Check the login token that an AI app sends to the MCP server."""

import asyncio

from mcp.server.auth.provider import AccessToken, TokenVerifier

from contextgate.core.errors import AppError
from contextgate.db.session import get_session_factory
from contextgate.services import auth_service

MCP_URL = "http://127.0.0.1:8000/mcp"


def load_principal_from_token(token):
    """Same check as the REST API: signature, expiry, tenant, roles and scopes."""
    with get_session_factory()() as session:
        return auth_service.authenticate_access_token(session, token)


class ContextGateTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            # the database code is not async, so run it in a worker thread
            principal = await asyncio.to_thread(load_principal_from_token, token)
        except AppError:
            return None  # bad, expired or tampered token

        return AccessToken(
            token=token,
            client_id=str(principal.user_id),
            scopes=sorted(principal.scopes),
            resource=MCP_URL,
        )