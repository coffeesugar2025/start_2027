
# 044 Tool Definition 与 Tool Schema

## 1. 学习目标

本节设计 Tool Definition 和 Schema Contract。

完成后应能够：

- 设计 Tool Definition 数据模型；
- 设计输入和输出 Schema；
- 管理工具版本；
- 使用 Pydantic 验证工具参数；
- 将平台工具转换成模型可识别的工具描述；
- 避免模型输出直接进入不可信业务代码。

## 2. Tool Definition 的核心字段

建议定义：

```python id="i4y30z"
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    name: str
    description: str

    version: str

    input_schema: dict[str, Any]
    output_schema: dict[str, Any]

    implementation_type: str

    permission: str

    timeout_seconds: int

    enabled: bool
```

这只是基础契约。

生产环境还应包括：

- tenant_scope；
- owner；
- tags；
- idempotency_policy；
- retry_policy；
- rate_limit；
- audit_policy；
- created_at；
- updated_at；
- schema_version。

## 3. Tool ID 设计

建议使用命名空间：

```text id="a6l4cx"
incident.query
incident.create_ticket
monitoring.query_metrics
monitoring.query_logs
cmdb.query_asset
notification.send
```

tool_id 应保持稳定。

不要将显示名称作为唯一标识。

显示名称可能变化，但 tool_id 应尽量保持兼容。

## 4. Input Schema

输入 Schema 描述工具接受的参数。

例如：

```python id="2gk9qx"
from pydantic import BaseModel, Field


class IncidentQueryInput(BaseModel):
    incident_id: str = Field(
        min_length=1,
        max_length=64,
    )

    include_history: bool = False
```

生成 JSON Schema：

```python id="h3r0t1"
schema = IncidentQueryInput.model_json_schema()
```

模型生成参数后，必须使用服务端 Schema 校验。

```python id="2h4h0p"
validated = IncidentQueryInput.model_validate(
    model_arguments
)
```

不要因为模型返回 JSON 就默认其可信。

## 5. Output Schema

输出也应具有明确契约。

```python id="0b0xq7"
class IncidentQueryOutput(BaseModel):
    incident_id: str

    severity: str

    status: str

    summary: str

    affected_services: list[str]
```

输出 Schema 有助于：

- 后续 Graph Node 稳定消费；
- API 输出规范化；
- 事件序列化；
- 版本兼容；
- 测试。

如果工具返回的第三方数据不符合 Schema，应产生明确的 ToolOutputValidationError。

## 6. Tool Definition 版本

Tool Definition 应采用不可变版本。

例如：

```text id="w8l1td"
incident.query
    |
    +-- 1.0.0
    +-- 1.1.0
    +-- 2.0.0
```

AgentVersion 固定引用工具版本时，应保存明确的版本关系。

不能因为 Registry 默认版本升级，就自动改变历史 AgentVersion 的执行行为。

## 7. 语义化版本

可以采用：

- MAJOR：不兼容变化；
- MINOR：向后兼容的新能力；
- PATCH：兼容性修复。

但版本号本身不能证明兼容。

需要通过 Schema Diff、契约测试和兼容性测试验证。

## 8. Schema 安全

Schema 应限制：

- 字符串长度；
- 数组长度；
- 数值范围；
- 嵌套深度；
- 对象属性数量；
- 不必要的自由字段。

对于关键参数，建议使用 `extra="forbid"`。

```python id="4s2qbr"
from pydantic import BaseModel, ConfigDict


class SafeToolInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    ticket_id: str
```

避免模型偷偷附加未定义字段。

对于资源权限相关参数，不能只依赖 Schema。

还需要由 Tool Gateway 执行授权。

## 9. 工具描述设计

给模型的 description 应明确：

- 工具用途；
- 适用场景；
- 不适用场景；
- 必填参数；
- 结果含义；
- 副作用；
- 使用限制。

不要把敏感内部策略或密钥信息写进描述。

## 10. Tool Definition 数据库

建议基础表：

```sql id="x9q1az"
CREATE TABLE tool_definitions (
    id UUID PRIMARY KEY,

    tenant_id UUID,

    tool_key VARCHAR(128) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,

    version VARCHAR(32) NOT NULL,

    implementation_type VARCHAR(32) NOT NULL,

    input_schema JSONB NOT NULL,
    output_schema JSONB NOT NULL,

    permission VARCHAR(255) NOT NULL,

    timeout_seconds INTEGER NOT NULL,

    status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_tool_scope_version
        UNIQUE (tenant_id, tool_key, version),

    CONSTRAINT ck_tool_timeout
        CHECK (timeout_seconds > 0)
);
```

注意：PostgreSQL UNIQUE 对 NULL 的默认处理意味着多个平台级记录可能无法按预期去重。

生产环境应根据 PostgreSQL 版本使用 NULLS NOT DISTINCT，或建立平台级与租户级的部分唯一索引。

还需要增加状态、版本格式、实现类型等 CHECK 约束。

## 11. Model Tool Adapter

模型供应商可能使用不同工具调用格式。

平台应将 Tool Definition 转换成内部统一格式，再转换成具体模型接口。

```text id="qg9c80"
Tool Definition
    |
Platform Tool Contract
    |
Model Provider Adapter
    |
OpenAI / Anthropic / Other Provider
```

不要让 Tool Definition 直接依赖某个模型供应商的私有 Schema。

## 12. 工具幂等策略

工具需要声明副作用类型：

| 类型 | 示例 |
|---|---|
| READ_ONLY | 查询监控 |
| IDEMPOTENT_WRITE | 设置工单状态 |
| NON_IDEMPOTENT_WRITE | 发送通知 |
| DESTRUCTIVE | 删除资源 |

对于写操作，应该定义：

- 幂等键；
- 重试策略；
- 结果确认；
- 审批要求；
- 审计要求。

## 13. 测试设计

- Tool Definition 必填字段校验。
- Input Schema 能验证合法输入。
- 非法字段被拒绝。
- Output Schema 能验证工具输出。
- 不兼容 Schema 升级被识别。
- AgentVersion 固定工具版本。
- 平台级与租户级工具不会冲突。
- 写操作具有幂等策略。

## 14. 验收标准

- Tool Definition 是稳定、可版本化的契约。
- Input 和 Output Schema 独立。
- 参数在服务端校验。
- 版本变更可追踪。
- 模型 Provider Adapter 与工具定义解耦。
- 副作用类型和幂等策略明确。

## 15. 本节总结

Tool Definition 决定工具是什么、接受什么参数、返回什么结果，以及受到什么治理规则约束。

只有契约稳定，工具平台才具备可维护和可扩展的基础。
