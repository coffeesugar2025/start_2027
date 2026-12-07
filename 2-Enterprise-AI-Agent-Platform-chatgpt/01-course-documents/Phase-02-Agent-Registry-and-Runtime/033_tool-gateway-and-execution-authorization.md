
# 033 Tool Gateway 与执行期授权

## 1. 学习目标

本节建立 Tool Gateway 的安全执行边界。

需要理解：

- Tool Definition 不等于 Tool Permission。
- Agent 配置声明可使用工具，不代表用户拥有执行权限。
- Tool Gateway 必须在调用边界进行授权。
- 参数校验、租户隔离和审计应在统一入口完成。

## 2. 为什么需要 Tool Gateway

如果每个 Agent Node 都直接调用工具实现，会出现：

- 授权逻辑重复。
- 参数校验规则不一致。
- 审计记录分散。
- 超时与异常处理不统一。
- 工具调用无法集中限流。
- 多租户数据隔离难以保证。

因此，所有外部工具调用都应通过统一 Gateway。

```text
Agent Node
    |
Tool Gateway
    |
Authentication
    |
Authorization
    |
Schema Validation
    |
Rate Limiting
    |
Audit
    |
Tool Adapter
    |
External System
```

## 3. 授权模型

至少区分四个维度：

1. Tenant：工具调用属于哪个租户。
2. Principal：代表哪个用户或服务身份。
3. Agent：哪个 Agent 发起调用。
4. Tool：具体调用哪个工具及其操作。

授权不能只检查工具名称。

例如 `ticket.update` 可能允许查询工单，但不允许修改其他租户的工单。

建议权限策略同时检查：

- tool_id
- action
- tenant_id
- principal
- resource scope
- AgentVersion 中声明的能力
- 当前运行环境的策略

## 4. 核心接口

```python
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolCallRequest:
    tenant_id: str
    principal_id: str
    agent_version_id: str
    execution_id: str
    tool_id: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str | None = None


class ToolAuthorizer(Protocol):
    async def authorize(
        self,
        request: ToolCallRequest,
    ) -> AuthorizationDecision:
        ...


class ToolExecutor(Protocol):
    async def execute(
        self,
        request: ToolCallRequest,
    ) -> dict[str, Any]:
        ...
```

## 5. 执行步骤

一次工具调用必须经过：

1. 解析 tool_id。
2. 从 Registry 获取当前允许使用的 Tool Definition。
3. 检查租户和主体身份。
4. 检查 AgentVersion 声明的工具范围。
5. 检查当前执行期授权策略。
6. 使用 JSON Schema 或 Pydantic 校验参数。
7. 检查资源级权限。
8. 执行限流和超时控制。
9. 调用 Tool Adapter。
10. 记录审计事件。
11. 返回经过脱敏处理的结果。

Context Builder 可以在执行前过滤可见工具，但不能代替 Gateway 的最终授权。

工具调用边界必须再次校验。

## 6. 参数验证

工具参数应由 Tool Definition 的 Schema 决定。

不要允许模型生成的任意 JSON 直接进入业务函数。

示意：

```python
from pydantic import BaseModel, Field


class TicketQuery(BaseModel):
    ticket_id: str = Field(min_length=1, max_length=64)


async def query_ticket(arguments: dict):
    validated = TicketQuery.model_validate(arguments)

    return await ticket_service.get_ticket(
        ticket_id=validated.ticket_id
    )
```

真正的租户过滤应由服务端身份上下文决定，不能信任模型传入的 tenant_id。

## 7. 防止越权

假设 Agent 生成：

```json
{
  "ticket_id": "T-100",
  "tenant_id": "tenant-B"
}
```

当前身份属于 tenant-A。

Gateway 不能直接使用模型传入的 tenant_id。

应从可信 IdentityContext 获取 tenant-A，并在 Repository 查询中强制附加租户条件。

## 8. 超时与资源限制

工具执行应配置：

- connect timeout
- read timeout
- total timeout
- maximum response size
- concurrency limit
- rate limit
- retry policy

不应对所有工具统一重试。

查询类工具可能适合重试，创建工单、发送通知等副作用操作则必须先设计幂等机制。

## 9. 审计

建议记录：

- tenant_id
- principal_id
- agent_version_id
- execution_id
- attempt_id
- tool_id
- action
- arguments_hash
- authorization_decision
- started_at
- completed_at
- duration_ms
- result_status
- error_code

默认不要把 Secret、完整访问令牌或敏感个人信息写入日志。

## 10. 测试设计

- 无权限工具调用被拒绝。
- 跨租户资源访问被拒绝。
- 非法参数无法进入 Adapter。
- 未注册工具无法执行。
- 工具超时能够正确分类。
- 副作用工具支持幂等键。
- 审计记录包含必要关联 ID。
- 异常信息不泄漏密钥。

## 11. 验收标准

所有工具执行必须经过 Gateway。

Gateway 负责执行期最终授权，不能只依赖 Agent 创建时的静态工具列表。

## 12. 本节总结

Tool Gateway 是 Agent 与外部世界之间的安全边界。

任何能够访问业务数据、执行操作或产生外部副作用的工具，都必须接受统一治理。
