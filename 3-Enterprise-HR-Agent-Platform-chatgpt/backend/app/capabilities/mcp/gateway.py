from dataclasses import dataclass
from app.capabilities.tools.registry import registry

@dataclass
class MCPServerDescriptor:
    name: str
    transport: str
    status: str
    description: str

class MCPGateway:
    """MCP-style capability gateway; production adapters should implement official MCP transport."""
    def __init__(self):
        self.servers = [MCPServerDescriptor("hr-core","in-process","available","员工与假勤演示工具")]
    def list_servers(self): return [s.__dict__ for s in self.servers]
    def list_tools(self): return [{"name":t.name,"description":t.description,"requires_approval":t.requires_approval} for t in registry.list()]
    def call_tool(self, name, arguments, role="employee"):
        return registry.execute(name, principal_role=role, **arguments)
mcp_gateway = MCPGateway()
