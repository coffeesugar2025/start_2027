"""Standalone MCP server exposing the platform's allowlisted read-only tools.

Run with: uv run python -m app.mcp_server
The process is deliberately single-tenant scoped using environment configuration.
Do not expose this server publicly without an authenticated transport / reverse proxy.
"""
try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover - depends on optional MCP extra
    raise RuntimeError('Install with `uv sync --extra dev` (langchain[mcp]) to run the MCP server') from exc

from app.core.config import get_settings
from app.services.mcp_gateway import ToolContext, gateway

mcp = FastMCP("Enterprise Agent Tool Gateway")
settings = get_settings()
TENANT_ID = settings.mcp_tenant_id
ALLOWED_SERVICES = {x.strip() for x in settings.mcp_allowed_services.split(",") if x.strip()}
ACTOR_ID = settings.mcp_actor_id


def _context(service_name: str) -> ToolContext:
    if not TENANT_ID:
        raise ValueError("MCP_TENANT_ID must be configured")
    if not ALLOWED_SERVICES or service_name not in ALLOWED_SERVICES:
        raise PermissionError("Service is outside this MCP server's configured allowlist")
    return ToolContext(tenant_id=TENANT_ID, actor_id=ACTOR_ID, service_name=service_name)


@mcp.tool()
def read_service_logs(service_name: str) -> dict:
    """Read a bounded log summary for a service in this server's tenant allowlist."""
    return gateway.invoke_mcp_tool(tool_name="read_service_logs", context=_context(service_name))


@mcp.tool()
def read_database_metrics(service_name: str) -> dict:
    """Read database metrics for a service in this server's tenant allowlist."""
    return gateway.invoke_mcp_tool(tool_name="read_database_metrics", context=_context(service_name))


@mcp.tool()
def read_infrastructure_health(service_name: str) -> dict:
    """Read infrastructure health for a service in this server's tenant allowlist."""
    return gateway.invoke_mcp_tool(tool_name="read_infrastructure_health", context=_context(service_name))


if __name__ == "__main__":
    mcp.run(transport="stdio")
