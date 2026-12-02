"""ContextGate: a multi-tenant, permission-aware RAG platform exposed through MCP."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("contextgate")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]