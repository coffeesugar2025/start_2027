from app.domain.models import InventoryItem, SalesOrder, IntegrationOutbox
from app.services.business_integration import create_order, InsufficientInventory
from app.core.database import SessionLocal


def test_order_reservation_is_idempotent_and_outboxed(client, user_headers):
    headers = {**user_headers, "X-Dev-Roles": "business:inventory:write,business:inventory:read,business:order:create,business:order:read,business:integration:read"}
    stock = client.put("/api/v1/business/inventory", headers=headers,
        json={"sku":"SKU-1", "name":"Widget", "available_quantity":10})
    assert stock.status_code == 200, stock.text
    body = {"customer_ref":"C-100", "sku":"SKU-1", "quantity":3}
    first = client.post("/api/v1/business/orders", headers={**headers,"Idempotency-Key":"order-1"}, json=body)
    assert first.status_code == 201, first.text
    second = client.post("/api/v1/business/orders", headers={**headers,"Idempotency-Key":"order-1"}, json=body)
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    stock_after = client.get("/api/v1/business/inventory", headers=headers).json()[0]
    assert stock_after["available_quantity"] == 7
    assert stock_after["reserved_quantity"] == 3
    events = client.get("/api/v1/business/outbox", headers=headers)
    assert events.status_code == 200 and len(events.json()) == 1
    assert events.json()[0]["event_type"] == "sales_order.created"


def test_order_rejects_oversell_and_idempotency_payload_conflict(client, user_headers):
    headers = {**user_headers, "X-Dev-Roles": "business:inventory:write,business:order:create"}
    client.put("/api/v1/business/inventory", headers=headers,
        json={"sku":"SKU-2", "name":"Limited", "available_quantity":2})
    order_headers = {**headers,"Idempotency-Key":"order-2"}
    too_many = client.post("/api/v1/business/orders", headers=order_headers,
        json={"customer_ref":"C-1", "sku":"SKU-2", "quantity":3})
    assert too_many.status_code == 409
    ok = client.post("/api/v1/business/orders", headers=order_headers,
        json={"customer_ref":"C-1", "sku":"SKU-2", "quantity":1})
    assert ok.status_code == 201
    conflict = client.post("/api/v1/business/orders", headers=order_headers,
        json={"customer_ref":"C-2", "sku":"SKU-2", "quantity":1})
    assert conflict.status_code == 409


def test_business_endpoints_enforce_permissions(client, user_headers):
    response = client.get("/api/v1/business/orders", headers={**user_headers,"X-Dev-Roles":"incident:read"})
    assert response.status_code == 403


def test_business_mcp_tools_are_tenant_scoped(client, user_headers):
    from app.services.mcp_gateway import MCPToolGateway, ToolContext, ToolAccessDenied
    headers = {**user_headers, "X-Dev-Roles": "business:inventory:write"}
    client.put("/api/v1/business/inventory", headers=headers,
        json={"sku":"SKU-TENANT", "name":"Tenant Widget", "available_quantity":5})
    gateway = MCPToolGateway()
    same_tenant = gateway.invoke_mcp_tool(tool_name="read_inventory_item",
        context=ToolContext(tenant_id="tenant-a", actor_id="agent", service_name="order-service"),
        arguments={"sku":"SKU-TENANT"})
    other_tenant = gateway.invoke_mcp_tool(tool_name="read_inventory_item",
        context=ToolContext(tenant_id="tenant-b", actor_id="agent", service_name="order-service"),
        arguments={"sku":"SKU-TENANT"})
    assert same_tenant["found"] is True
    assert other_tenant["found"] is False
    try:
        gateway.invoke(agent="log", tool_name="read_inventory_item",
            context=ToolContext(tenant_id="tenant-a", actor_id="x", service_name="x"), arguments={"sku":"SKU-TENANT"})
    except ToolAccessDenied:
        pass
    else:
        raise AssertionError("non-business agent must not access business inventory tool")
