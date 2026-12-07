# 020｜Agent Registry API 与应用服务

## 1. 学习目标

将 Registry 用例暴露为管理 API。区分创建 Agent、创建版本、校验版本、发布版本和设置默认版本等操作，避免用一个通用 PATCH 接口绕过状态机。

## 2. API 草案

```text
POST   /api/v1/agents
GET    /api/v1/agents
GET    /api/v1/agents/{agent_id}
POST   /api/v1/agents/{agent_id}/versions
GET    /api/v1/agents/{agent_id}/versions
POST   /api/v1/agents/{agent_id}/versions/{version_id}/validate
POST   /api/v1/agents/{agent_id}/versions/{version_id}/publish
POST   /api/v1/agents/{agent_id}/default-version
```

路由中的 tenant 不能仅依赖客户端 Header。由认证授权依赖解析可信 Identity，再将授权后的 tenant_id 传给 Service。

## 3. Schema 示例

```python
from pydantic import BaseModel, ConfigDict, Field


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=2, max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    category: str = Field(min_length=1, max_length=50)


class AgentVersionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_snapshot: dict
    schema_version: int = Field(ge=1)
```

生产环境不要长期使用无约束的 `dict`。应为每种 Agent 配置定义严格、版本化的 Pydantic Schema。

## 4. 权限模型

建议将操作分开授权：
- `agent:read`
- `agent:create`
- `agent:update`
- `agent:version:create`
- `agent:version:publish`
- `agent:version:revoke`
- `agent:default:set`

发布权限通常高于创建草稿权限。生产环境可要求双人审批或变更审批流程。

## 5. Service 与事务

Router 负责：
- 解析请求 Schema；
- 注入 Identity 和 Service；
- 调用应用用例；
- 映射响应和错误。

Service 负责：
- 租户归属验证；
- 状态机校验；
- 发布前验证；
- 版本与默认指针事务更新；
- 写入 AuditEvent。

Repository 负责查询和持久化，不负责决定谁有权发布。

## 6. 幂等与并发

创建 Agent 可支持 `Idempotency-Key`，避免客户端重试重复创建。发布操作应使用版本状态条件更新或行锁，避免并发重复发布。默认版本变更可使用乐观版本号或 `SELECT FOR UPDATE`。

## 7. 验收标准

- [ ] API 操作粒度与状态机一致。
- [ ] 请求 Schema 禁止意外额外字段。
- [ ] Identity 由可信认证授权层提供。
- [ ] 发布和默认版本变更具备权限检查与审计。
- [ ] 并发请求不会产生不一致默认版本。
- [ ] 对外错误码稳定。

## 8. 下一节

下一节进入 Task Management，设计用户提交的业务任务与任务状态机。
