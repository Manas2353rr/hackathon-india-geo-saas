"""
MCP (Model Context Protocol) server module for the India Geo SaaS Platform.

This module provides a PostgreSQL MCP server that exposes village data
query tools for AI agents. The server wraps the VillageRepository methods
as MCP tools with input validation and read-only database access.
"""

from src.mcp.postgres_server import create_mcp_server

__all__ = ["create_mcp_server"]
