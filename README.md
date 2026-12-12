# ContextGate

A multi-tenant, permission-aware Retrieval-Augmented Generation (RAG) platform exposed
through an authenticated Model Context Protocol (MCP) server.

Users can retrieve and receive answers only from documents allowed by their tenant,
identity, roles, document-level ACLs and granted scopes. PostgreSQL Row-Level Security
enforces tenant isolation inside the database itself. All data in this project is
synthetic.