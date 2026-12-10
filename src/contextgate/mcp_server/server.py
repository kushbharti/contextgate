"""The MCP server. Run:  uv run python -m contextgate.mcp_server.server"""

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

from contextgate.mcp_server import tools
from contextgate.mcp_server.token_verifier import (
    MCP_URL,
    ContextGateTokenVerifier,
    load_principal_from_token,
)

API_URL = "http://127.0.0.1:8001"  # where /auth/login lives (only shown to clients as information)

mcp = MCPServer(
    "ContextGate",
    token_verifier=ContextGateTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl(API_URL),
        resource_server_url=AnyHttpUrl(MCP_URL),
        validate_token_resource=False,
    ),
)


def current_principal():
    """Who is calling? Read from the token the AI app sent."""
    access_token = get_access_token()
    if access_token is None:
        raise RuntimeError("Not logged in")
    return load_principal_from_token(access_token.token)


@mcp.tool()
def search_documents(query: str) -> str:
    """Search the company documents you may read. Returns the best matching passages."""
    return tools.search_documents(current_principal(), query)


@mcp.tool()
def ask_question(question: str) -> str:
    """Ask a question about the company documents. Returns a short answer with its sources."""
    return tools.ask_question(current_principal(), question)


@mcp.tool()
def list_documents() -> str:
    """List the titles of the documents you may read."""
    return tools.list_documents(current_principal())


if __name__ == "__main__":
    mcp.run(transport="streamable-http")