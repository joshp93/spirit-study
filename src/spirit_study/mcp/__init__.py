"""MCP server exposing corpus and blackboard tools."""

from spirit_study.mcp.server import McpService, handle_request

__all__ = ["McpService", "handle_request"]
