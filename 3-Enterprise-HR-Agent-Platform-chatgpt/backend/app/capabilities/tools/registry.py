from dataclasses import dataclass
from typing import Callable, Any

@dataclass
class ToolSpec:
    name: str
    description: str
    handler: Callable[..., Any]
    requires_approval: bool = False
    allowed_roles: tuple[str, ...] = ("employee", "manager", "hr", "hr_admin")

class ToolRegistry:
    def __init__(self): self._tools: dict[str, ToolSpec] = {}
    def register(self, spec: ToolSpec):
        if spec.name in self._tools: raise ValueError(f"duplicate tool: {spec.name}")
        self._tools[spec.name] = spec
    def get(self, name): return self._tools.get(name)
    def list(self): return list(self._tools.values())
    def execute(self, name, principal_role="employee", **kwargs):
        spec = self.get(name)
        if not spec: raise KeyError(f"unknown tool: {name}")
        if principal_role not in spec.allowed_roles: raise PermissionError("role not allowed")
        if spec.requires_approval: return {"status":"approval_required","tool":name,"arguments":kwargs}
        return spec.handler(**kwargs)
registry = ToolRegistry()
