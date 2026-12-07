# 028｜Runtime Context：运行上下文模型

## 1. 学习目标

定义 RuntimeContext：一次 TaskAttempt 运行所需的、经过授权和配置解析的依赖集合。它不是 Graph State，也不是数据库 ORM Model。

## 2. 组成结构

```text
RuntimeContext
├── IdentityContext
├── ExecutionMetadata
├── AgentContext
├── ModelConfig
├── ToolContext
├── KnowledgeContext
├── RuntimeControl
└── RuntimeResources
```

| 子上下文 | 内容 |
|---|---|
| IdentityContext | tenant、subject、roles、scopes、认证来源 |
| ExecutionMetadata | task、execution、attempt、correlation ID |
| AgentContext | Agent Definition/Version 与配置快照 |
| ModelConfig | Provider、模型名、参数、Secret Reference |
| ToolContext | 允许工具、授权上下文、策略版本 |
| KnowledgeContext | 知识库引用、ACL scope、检索配置 |
| RuntimeControl | timeout、cancel signal、budget、trace |
| RuntimeResources | HTTP Client、模型 Client、临时资源的生命周期容器 |

## 3. 数据类示例

```python
from dataclasses import dataclass
from uuid import UUID
from typing import Any


@dataclass(frozen=True)
class ExecutionMetadata:
    tenant_id: UUID
    task_id: UUID
    execution_id: UUID
    attempt_id: UUID
    correlation_id: str


@dataclass(frozen=True)
class AgentContext:
    agent_id: UUID
    agent_version_id: UUID
    config_snapshot: dict[str, Any]


@dataclass(frozen=True)
class RuntimeContext:
    execution: ExecutionMetadata
    agent: AgentContext
    # 其他子上下文通过明确类型继续定义
```

示例只展示结构。生产实现应避免用任意 `dict` 代替所有子上下文，并区分不可变配置与可变运行控制对象。

## 4. 身份与权限

IdentityContext 必须来自可信认证授权层，不可直接从 Task payload 或模型输出构造。ToolContext 中的允许工具列表是上下文构建时的第一道过滤；Tool Gateway 执行每次调用时仍需重新授权。

## 5. RuntimeContext 与 Graph State

RuntimeContext 提供执行依赖；Graph State 保存工作流状态。Graph State 可包含业务输入、分析结论、引用、计划和结构化结果，但不应包含 AsyncSession、HTTP Client、模型 Client、Secret 明文或 asyncio.Event。

## 6. 资源生命周期

RuntimeResources 应由 AsyncExitStack 或等价资源容器管理。每个 Attempt 独立构建、独立关闭，避免跨租户或跨执行复用带状态的客户端。

## 7. 验收标准

- [ ] RuntimeContext 按 Attempt 构建。
- [ ] 子上下文职责明确。
- [ ] Identity 来源可信。
- [ ] Tool 权限执行时二次校验。
- [ ] Graph State 不混入运行时资源对象。
- [ ] 资源有明确创建与关闭边界。

## 8. 下一节

下一节实现 RuntimeContext Builder、Secret Resolver 和资源生命周期管理。
