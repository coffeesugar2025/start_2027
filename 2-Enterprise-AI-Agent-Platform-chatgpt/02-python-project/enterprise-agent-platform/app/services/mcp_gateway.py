"""Policy-enforcing tool gateway shared by LangChain tools and the MCP server."""
from dataclasses import dataclass
from typing import Any, Callable

from app.services.tools import (
    get_db_metrics, get_infrastructure_health, search_logs,
)


@dataclass(frozen=True)
class ToolContext:
    tenant_id: str
    actor_id: str
    service_name: str
    request_id: str | None = None


class ToolAccessDenied(PermissionError):
    pass


class MCPToolGateway:
    """Allowlisted, read-only gateway. Tenant/service are trusted server context, not model args."""

    AGENT_CAPABILITIES = {
        "log": frozenset({"read_service_logs"}),
        "database": frozenset({"read_database_metrics"}),
        "infrastructure": frozenset({"read_infrastructure_health"}),
        "business": frozenset({"read_inventory_item", "read_sales_order"}),
    }

    def __init__(self):
        self._handlers: dict[str, Callable[[ToolContext, dict[str, Any]], dict[str, Any]]] = {
            "read_service_logs": lambda ctx, args: search_logs(
                ctx.service_name, str(args.get("incident_context", ""))[:300]
            ),
            "read_database_metrics": lambda ctx, _: get_db_metrics(ctx.service_name),
            "read_infrastructure_health": lambda ctx, _: get_infrastructure_health(ctx.service_name),
            "read_inventory_item": self._read_inventory_item,
            "read_sales_order": self._read_sales_order,
        }

    @staticmethod
    def _read_inventory_item(context: ToolContext, arguments: dict[str, Any]) -> dict[str, Any]:
        sku = str(arguments.get("sku", ""))
        if not sku or len(sku) > 100:
            raise ValueError("A valid SKU is required")
        from app.core.database import SessionLocal
        from app.domain.models import InventoryItem
        db = SessionLocal()
        try:
            item = db.query(InventoryItem).filter_by(tenant_id=context.tenant_id, sku=sku).one_or_none()
            if item is None: return {"found": False, "sku": sku}
            return {"found": True, "sku": item.sku, "name": item.name,
                    "available_quantity": item.available_quantity, "reserved_quantity": item.reserved_quantity}
        finally:
            db.close()

    @staticmethod
    def _read_sales_order(context: ToolContext, arguments: dict[str, Any]) -> dict[str, Any]:
        order_number = str(arguments.get("order_number", ""))
        if not order_number or len(order_number) > 40:
            raise ValueError("A valid order number is required")
        from app.core.database import SessionLocal
        from app.domain.models import SalesOrder
        db = SessionLocal()
        try:
            order = db.query(SalesOrder).filter_by(tenant_id=context.tenant_id, order_number=order_number).one_or_none()
            if order is None: return {"found": False, "order_number": order_number}
            return {"found": True, "order_number": order.order_number, "customer_ref": order.customer_ref,
                    "sku": order.sku, "quantity": order.quantity, "status": order.status}
        finally:
            db.close()

    def invoke(self, *, agent: str, tool_name: str, context: ToolContext,
               arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        allowed = self.AGENT_CAPABILITIES.get(agent, frozenset())
        if tool_name not in allowed or tool_name not in self._handlers:
            raise ToolAccessDenied(f"Agent '{agent}' is not allowed to call '{tool_name}'")
        # Only the fixed handler and trusted ToolContext determine tenant and service scope.
        from app.core.observability import span, METRICS
        try:
            with span("mcp.tool"):
                result = self._handlers[tool_name](context, arguments or {})
            METRICS.inc("agent_tool_calls_total", labels={"operation": tool_name, "outcome": "success"})
            return result
        except Exception:
            METRICS.inc("agent_tool_calls_total", labels={"operation": tool_name, "outcome": "error"})
            raise

    def invoke_mcp_tool(self, *, tool_name: str, context: ToolContext,
                        arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        owner = next((agent for agent, tools in self.AGENT_CAPABILITIES.items()
                      if tool_name in tools), None)
        if owner is None:
            raise ToolAccessDenied(f"Unknown or non-read-only MCP tool: {tool_name}")
        return self.invoke(agent=owner, tool_name=tool_name, context=context, arguments=arguments)


gateway = MCPToolGateway()
