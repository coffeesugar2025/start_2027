
# 032 LangGraph State 与 RuntimeContext 边界

## 1. 学习目标

本节解决一个非常重要的问题：

**LangGraph State 与 RuntimeContext 到底应该分别保存什么？**

如果把两者混为一谈，通常会导致状态膨胀、敏感数据泄露、恢复困难以及资源生命周期混乱。

## 2. 两种不同的上下文

RuntimeContext 描述本次执行所处的运行环境。

LangGraph State 描述 Graph 在执行过程中需要传递和更新的业务状态。

两者生命周期不同：

| 维度 | RuntimeContext | Graph State |
|---|---|---|
| 目的 | 提供运行能力 | 保存流程状态 |
| 生命周期 | 一次 Attempt | 一次 Graph 执行及其恢复 |
| 内容 | 身份、权限、资源、配置 | 输入、步骤结果、业务变量 |
| 是否持久化 | 通常不整体持久化 | 可通过 Checkpointer 持久化 |
| 是否包含客户端 | 可以通过资源容器访问 | 不应直接包含 |
| 是否包含密钥 | 通过 SecretResolver 按需解析 | 不允许 |

## 3. RuntimeContext 结构

建议分为：

```text
RuntimeContext
├── IdentityContext
│   ├── tenant_id
│   ├── user_id
│   └── roles
├── ExecutionMetadata
│   ├── task_id
│   ├── execution_id
│   ├── attempt_id
│   └── fencing_token
├── AgentContext
│   ├── agent_version_id
│   └── agent_configuration
├── ModelContext
│   └── model_configuration
├── ToolContext
│   └── authorized_tool_definitions
├── KnowledgeContext
│   └── knowledge_configuration
├── ControlContext
│   ├── deadline
│   └── cancellation_signal
└── RuntimeResources
    ├── database resources
    ├── HTTP clients
    └── model clients
```

示例：

```python
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ExecutionMetadata:
    task_id: str
    execution_id: str
    attempt_id: str
    fencing_token: int


@dataclass
class RuntimeContext:
    tenant_id: str
    execution: ExecutionMetadata
    agent_config: dict[str, Any]
    tool_permissions: set[str]
    resources: Any
```

实际项目中建议继续拆分 Identity、Model、Tool、Knowledge 和 Control 子对象，避免一个巨型上下文对象承担所有职责。

## 4. Graph State 设计

Graph State 应尽量使用可序列化的数据。

```python
from typing import TypedDict, NotRequired


class IncidentState(TypedDict):
    incident_id: str
    user_question: str
    investigation_plan: list[str]
    observations: list[dict]
    evidence: list[dict]
    final_report: NotRequired[dict]
    current_step: str
```

State 只保存流程推进所需的数据。

不要把以下对象放入 Graph State：

- AsyncSession
- HTTP Client
- LLM Client
- Redis Client
- asyncio.Event
- 文件句柄
- Secret Key
- RuntimeResources
- 完整 RuntimeContext

这些对象通常不可安全序列化，也不应该进入 Checkpoint。

## 5. LangGraph Runtime Context

在 LangGraph 中，State 和运行时 Context 应分别传入。

示意代码：

```python
from typing import TypedDict
from langgraph.graph import StateGraph


class State(TypedDict):
    question: str
    answer: str


async def answer_node(state: State, runtime):
    context = runtime.context

    model = context.resources.model_client

    response = await model.ainvoke(
        state["question"]
    )

    return {"answer": response.content}


def build_graph():
    builder = StateGraph(State)

    builder.add_node("answer", answer_node)

    builder.set_entry_point("answer")
    builder.set_finish_point("answer")

    return builder.compile()
```

具体 Runtime Context 注入参数应以项目锁定的 LangGraph 版本 API 为准，不能把某个版本的调用签名视为永久不变。

## 6. 权限边界

Graph State 不是可信的权限来源。

例如 State 中即使包含：

```python
{
    "tenant_id": "tenant-A",
    "requested_tool": "delete_database"
}
```

也不能因为字段存在就授权执行。

真正的权限必须来自经过认证的 IdentityContext、Tool Authorization Policy 和 Tool Gateway。

## 7. Checkpoint 恢复

恢复 Graph 时：

1. 从 Checkpointer 读取可恢复的 Graph State。
2. 重新验证当前 Task 和 Attempt 状态。
3. 重新构建 RuntimeContext。
4. 重新解析密钥和工具权限。
5. 创建本次 Attempt 所需资源。
6. 在新的执行所有权下恢复 Graph。

不能把历史 Checkpoint 当作永久授权凭证。

权限可能已经撤销，用户角色可能已经变化，Secret 也可能已经轮换。

## 8. 多租户隔离

Checkpoint 的 thread_id 必须使用经过设计的隔离标识。

建议将 tenant_id、execution_id 纳入服务端管理的映射关系。

不能允许客户端任意指定 thread_id 并读取其他租户的 Checkpoint。

所有 Checkpoint 读取和恢复操作都必须验证租户归属。

## 9. 测试设计

测试：

- Graph State 可以序列化。
- RuntimeContext 不进入 State。
- State 中不存在 Secret。
- 恢复时重新创建 RuntimeResources。
- 恢复时重新执行权限检查。
- 不同租户无法访问对方 Checkpoint。
- 旧 Attempt 的恢复请求不能绕过 fencing_token。

## 10. 验收标准

- RuntimeContext 与 Graph State 明确分离。
- State 仅保存可序列化流程数据。
- Checkpoint 不保存客户端和密钥。
- 每次 Attempt 重新构建运行时资源。
- 恢复过程重新验证身份、权限和执行所有权。

## 11. 本节总结

RuntimeContext 负责提供执行环境，Graph State 负责描述工作流状态。

两者分离，是实现安全恢复、跨 Worker 执行和多租户隔离的关键。
