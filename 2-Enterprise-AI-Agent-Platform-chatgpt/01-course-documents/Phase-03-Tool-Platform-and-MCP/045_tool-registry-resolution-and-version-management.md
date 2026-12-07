
# 045 Tool Registry：注册、发现与版本管理

## 1. 学习目标

本节建立 Tool Registry。

完成后应能够：

- 注册 Tool Definition；
- 按租户和作用域发现工具；
- 解析具体工具版本；
- 管理工具状态；
- 避免平台工具与租户工具冲突；
- 为 MCP 工具注册建立基础。

## 2. Registry 的职责

Tool Registry 是工具元数据的管理和解析中心。

负责：

- 工具注册；
- 工具更新；
- 工具版本管理；
- 工具查询；
- 工具发现；
- 工具启用和禁用；
- 工具作用域隔离；
- 工具版本解析。

它不应该直接执行工具。

实际执行由 Tool Gateway 和 Tool Runtime 负责。

## 3. Registry 架构

```text id="p7b9z1"
Tool Management API
       |
ToolRegistryService
       |
ToolRepository
       |
PostgreSQL
```

执行路径：

```text id="m4kz8c"
Agent
  |
Tool Gateway
  |
ToolRegistryResolver
  |
Tool Definition
  |
Authorization
  |
Tool Adapter
```

管理路径与执行路径可以共用 Repository，但应用服务职责应分离。

## 4. 注册工具

注册流程：

1. 校验 Tool ID；
2. 校验版本格式；
3. 校验 Input Schema；
4. 校验 Output Schema；
5. 校验实现类型；
6. 校验权限声明；
7. 校验作用域；
8. 检查重复版本；
9. 保存 Definition；
10. 记录审计事件。

不能允许未经验证的 Tool Definition 直接变成 ACTIVE。

## 5. 作用域解析

建议支持：

- PLATFORM：平台级工具；
- TENANT：租户级工具；
- AGENT：特定 Agent 可使用的工具。

解析时必须明确优先级。

建议：

1. 根据调用者 tenant_id 获取租户上下文；
2. 获取当前 AgentVersion 固定的工具引用；
3. 优先解析明确指定的 Definition ID 和版本；
4. 仅对允许使用默认版本的工具执行显式默认版本解析；
5. 检查状态；
6. 检查作用域；
7. 返回不可变 Definition Snapshot。

不能简单地用同名租户工具覆盖平台工具。

如果允许工具别名，必须明确记录解析结果和来源。

## 6. Registry Resolver

接口：

```python id="m5n4ak"
from typing import Protocol


class ToolRegistryResolver(Protocol):

    async def resolve(
        self,
        tenant_id: str,
        tool_key: str,
        version: str,
    ) -> ToolDefinition:
        ...

    async def list_available(
        self,
        tenant_id: str,
        agent_version_id: str,
    ) -> list[ToolDefinition]:
        ...
```

如果 AgentVersion 已固定具体工具版本，应优先按固定引用解析。

不要在重试时自动切换到新版本。

## 7. 工具状态

建议：

```text id="f3x1yc"
DRAFT
  |
VALIDATING
  |
REGISTERED
  |
ACTIVE
  |
DEPRECATED
  |
DISABLED
```

状态变更必须受权限控制。

状态语义：

- DRAFT：草稿；
- VALIDATING：验证中；
- REGISTERED：已注册但未激活；
- ACTIVE：允许新执行解析；
- DEPRECATED：不建议新绑定；
- DISABLED：禁止新调用。

是否允许已启动 Execution 继续使用旧 Definition，需要制定明确策略。

不能只依赖工具当前状态判断历史 Execution。

## 8. 版本解析

建议区分：

- Exact Version；
- Default Version；
- Version Range。

企业级第一版优先使用 Exact Version。

例如：

```python id="6q4x0j"
tool_reference = {
    "tool_key": "incident.query",
    "version": "1.2.0",
}
```

AgentVersion 中应保存明确版本引用。

如果需要版本范围，应在 AgentVersion 发布时完成解析，并保存最终锁定结果。

不能让每次运行都重新解释版本范围。

## 9. Registry Cache

工具元数据可以缓存，但需要考虑失效机制。

建议缓存键包含：

```text id="4z1qkm"
tenant_id
tool_key
version
```

还需要考虑：

- Definition 更新；
- 工具禁用；
- 权限策略变化；
- Secret 轮换；
- 租户配置变化。

不要将权限决策长期缓存成永久授权。

即使 Definition 来自缓存，执行期授权仍然需要重新验证。

## 10. MCP 注册

MCP 工具可以通过 Adapter 注册为平台 Tool Definition。

推荐：

```text id="p8h4y2"
MCP Server Discovery
    |
MCP Client
    |
MCP Tool Metadata
    |
Platform Schema Mapping
    |
Tool Definition Validation
    |
Tool Registry
```

需要保存 MCP 来源信息：

- server_id；
- server_name；
- transport；
- endpoint 或本地启动配置引用；
- tool_name；
- discovered_schema；
- last_discovered_at；
- trust_level。

不要直接信任 MCP Server 返回的所有元数据。

应验证 Schema、来源、网络访问范围和工具权限。

MCP Server 凭证通过 SecretResolver 获取，不能写入 Tool Definition。

## 11. 数据访问接口

Repository 建议：

```python id="r8q4t2"
from typing import Protocol


class ToolRepository(Protocol):

    async def create(
        self,
        definition: ToolDefinition,
    ):
        ...

    async def get_by_id(
        self,
        definition_id: str,
    ):
        ...

    async def find_exact_version(
        self,
        tenant_id: str,
        tool_key: str,
        version: str,
    ):
        ...

    async def list_active(
        self,
        tenant_id: str,
    ):
        ...

    async def update_status(
        self,
        definition_id: str,
        expected_status: str,
        new_status: str,
    ):
        ...
```

`update_status` 应采用条件更新，避免并发状态修改覆盖彼此。

Repository 不负责执行授权策略和复杂业务流程。

## 12. API 设计

建议管理 API：

```text id="k9z1q2"
POST   /api/v1/tools
GET    /api/v1/tools
GET    /api/v1/tools/{tool_id}
POST   /api/v1/tools/{tool_id}/versions
POST   /api/v1/tools/{tool_id}/activate
POST   /api/v1/tools/{tool_id}/disable
GET    /api/v1/tools/{tool_id}/versions
```

执行期解析不应直接暴露成允许任意用户访问的公开接口。

它应该通过受控的 Application Service 和 Tool Gateway 使用。

## 13. 关键安全要求

- 平台工具与租户工具明确隔离。
- 租户无法修改平台级工具。
- Definition 修改需要权限。
- ACTIVE 状态变更需要审计。
- AgentVersion 固定工具版本。
- Registry 缓存不能绕过授权。
- MCP 来源经过验证。
- Secret 只通过 SecretResolver 获取。
- 禁用工具不能被新执行解析。
- 历史执行保留其版本引用。

## 14. 测试设计

- 注册合法 Tool Definition。
- 拒绝非法 Schema。
- 拒绝重复版本。
- 租户无法读取其他租户工具。
- 平台级工具不能被租户覆盖。
- Exact Version 能正确解析。
- AgentVersion 固定引用不会漂移。
- 禁用工具不能被新 Execution 解析。
- 缓存失效后重新加载 Definition。
- MCP 元数据经过校验。
- 并发状态更新不会互相覆盖。

## 15. 验收标准

- Registry 与 Tool Gateway 分离。
- Definition 可以独立版本化。
- 工具发现具有租户作用域。
- AgentVersion 固定工具版本。
- 状态变化具有审计。
- 缓存不绕过执行期授权。
- MCP 工具通过 Adapter 纳入平台统一管理。

## 16. 本节总结

Tool Registry 解决工具定义的注册、发现和版本解析问题。

它是 Tool Platform 的元数据中心，但不是工具执行器。

通过不可变版本、作用域隔离和明确的解析规则，可以为后续 MCP Gateway、Tool Runtime 和企业级工具治理打下基础。
