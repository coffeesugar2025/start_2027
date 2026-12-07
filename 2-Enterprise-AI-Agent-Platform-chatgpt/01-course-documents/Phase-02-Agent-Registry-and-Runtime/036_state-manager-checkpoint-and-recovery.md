
# 036 State Manager：Checkpoint 与执行恢复

## 1. 学习目标

本节建立企业级 Agent 平台的 State Manager。

完成本节后，应能够：

- 区分业务状态、Graph State 和 Checkpoint。
- 理解 LangGraph Checkpointer 的作用。
- 设计 Checkpoint 的保存、读取和恢复流程。
- 处理 Worker 崩溃后的执行恢复。
- 避免重复执行已经完成的副作用操作。
- 建立多租户 Checkpoint 隔离机制。

## 2. 为什么需要 State Manager

Agent 执行通常不是一次简单的函数调用。

例如 IT Incident Investigation：

```text
接收告警
   |
分析告警信息
   |
查询监控系统
   |
查询日志系统
   |
分析根因
   |
生成处理建议
   |
等待人工审批
   |
执行修复
   |
生成最终报告
```

如果 Worker 在查询日志后突然崩溃，平台需要判断：

- 已完成的步骤是否保存？
- 当前 Graph 能否恢复？
- 是否需要重新调用模型？
- 已经执行的工具是否会重复执行？
- 原来的 Worker 是否还拥有执行权？

仅依赖 Python 进程内存无法解决这些问题。

State Manager 的核心职责是管理可恢复的执行状态。

## 3. 三类状态必须分离

企业级平台至少有三类不同的状态：

| 状态类型 | 存储位置 | 主要用途 |
|---|---|---|
| Task / Execution / Attempt | PostgreSQL | 业务生命周期 |
| Graph State | LangGraph Checkpointer | Graph 节点状态 |
| RuntimeContext | Worker 运行时 | 本次 Attempt 的执行环境 |

它们不能互相替代。

### 3.1 业务状态

PostgreSQL 是任务业务状态的权威来源。

例如：

```text
Task.status = RUNNING
Execution.status = RUNNING
Attempt.status = RUNNING
```

即使 Checkpoint 显示 Graph 已经到达某个节点，也不能直接认为业务 Execution 已经成功。

### 3.2 Graph State

Graph State 描述工作流内部状态。

例如：

```python
{
    "incident_id": "INC-10001",
    "investigation_plan": [
        "query_metrics",
        "query_logs",
        "analyze_root_cause"
    ],
    "completed_steps": [
        "query_metrics"
    ],
    "observations": [
        {"source": "metrics", "status": "high_cpu"}
    ]
}
```

它可以由 LangGraph Checkpointer 保存。

### 3.3 RuntimeContext

RuntimeContext 包含本次执行的身份、权限、配置和运行资源。

它不应被整体序列化到 Checkpoint。

恢复时必须重新构建 RuntimeContext。

## 4. Checkpoint 的职责

Checkpoint 应支持：

- 保存 Graph 执行状态；
- 根据 thread_id 定位执行；
- 查询指定执行的历史状态；
- 在支持的条件下恢复 Graph；
- 管理 Checkpoint 的生命周期；
- 实施租户访问控制。

LangGraph 提供 Checkpointer 抽象和相应的持久化实现。

示意：

```python
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph


def build_graph():
    builder = StateGraph(dict)

    async def node(state):
        return {
            "count": state.get("count", 0) + 1
        }

    builder.add_node("increment", node)
    builder.set_entry_point("increment")
    builder.set_finish_point("increment")

    checkpointer = InMemorySaver()

    return builder.compile(
        checkpointer=checkpointer
    )
```

InMemorySaver 适合本地演示和测试，不适合多 Worker 生产环境。

生产环境应采用与锁定版本兼容的持久化 Checkpointer，并完成数据库迁移和恢复测试。

## 5. thread_id 设计

LangGraph Checkpoint 通常通过 configurable 中的 thread_id 关联一次工作流。

示意：

```python
config = {
    "configurable": {
        "thread_id": checkpoint_thread_id
    }
}
```

不要直接允许外部用户任意指定 thread_id。

建议由服务端生成或映射：

```text
tenant_id
    |
execution_id
    |
checkpoint_thread_id
```

数据库保存可信映射关系。

所有读取和恢复操作都必须校验：

- 当前用户是否属于目标租户；
- execution_id 是否属于该租户；
- Checkpoint 是否属于目标 Execution；
- 当前 Attempt 是否有恢复资格。

## 6. StateManager 接口

建议通过应用接口隔离 LangGraph：

```python
from typing import Any, Protocol


class StateManager(Protocol):

    async def save_metadata(
        self,
        execution_id: str,
        checkpoint_ref: str,
    ) -> None:
        ...

    async def load_latest(
        self,
        execution_id: str,
    ) -> dict[str, Any] | None:
        ...

    async def delete(
        self,
        execution_id: str,
    ) -> None:
        ...
```

注意：这里的接口是平台应用层抽象。

真正的 Graph State 保存和恢复，应由与 LangGraph 版本兼容的 Checkpointer 完成。

不要误以为 `save_metadata()` 就代替了 Checkpointer 的 checkpoint 保存操作。

## 7. 恢复流程

建议采用：

```text
Worker Recovery
    |
检查 Execution 状态
    |
检查 Worker Lease
    |
检查 Attempt 状态
    |
判断是否允许恢复
    |
创建新的执行所有权
    |
获取最新 Checkpoint
    |
重建 RuntimeContext
    |
重新检查权限和资源
    |
恢复 Graph
    |
继续执行
```

恢复之前必须完成执行所有权切换。

旧 Worker 即使重新上线，也不能继续提交结果。

因此必须结合：

- Lease；
- Heartbeat；
- Fencing Token；
- Attempt 状态；
- Checkpoint；
- Task 状态机。

## 8. Checkpoint 与副作用

这是生产环境最容易出问题的部分。

假设 Graph 执行：

```text
Node A：查询工单
Node B：创建维修工单
Node C：生成总结
```

Node B 已经成功调用外部系统，但 Worker 在保存后续 Checkpoint 前崩溃。

恢复时可能再次执行 Node B。

这会造成重复工单。

解决方式包括：

1. 为副作用操作设计业务幂等键；
2. 使用外部系统支持的 Idempotency-Key；
3. 在本平台保存 Tool Invocation 状态；
4. 将副作用操作设计为可查询、可确认的状态机；
5. 在恢复时先检查操作结果，再决定是否重新执行。

Checkpoint 本身不提供外部副作用的 exactly-once 保证。

## 9. Checkpoint 数据安全

禁止在 Graph State 中保存：

- API Key；
- Access Token；
- 数据库连接字符串；
- HTTP Client；
- 模型客户端；
- RuntimeResources；
- 用户密码；
- 未脱敏的敏感信息。

SecretResolver 应在恢复时重新解析所需密钥。

还应设置：

- Checkpoint 保留期限；
- 租户隔离；
- 数据加密；
- 访问审计；
- 删除策略；
- 敏感字段脱敏。

## 10. 测试设计

需要覆盖：

- Checkpoint 正常保存。
- Checkpoint 正常读取。
- Worker 崩溃后能够恢复。
- 恢复时重新构建 RuntimeContext。
- 不同租户无法读取对方 Checkpoint。
- 旧 Fencing Token 无法提交执行结果。
- 副作用工具不会盲目重复执行。
- 已取消任务不能通过 Checkpoint 恢复。
- 不兼容的 Checkpoint Schema 能够被识别。

## 11. 验收标准

- 业务状态与 Graph Checkpoint 分离。
- RuntimeContext 不进入 Checkpoint。
- 生产 Checkpointer 支持跨 Worker 恢复。
- 恢复时重新验证权限和执行所有权。
- 副作用操作具有幂等或结果确认机制。
- Checkpoint 有明确的保留和清理策略。

## 12. 本节总结

Checkpoint 解决的是 Graph 状态恢复问题。

它不能替代 Task 状态机、Worker Lease、Fencing Token 和副作用幂等机制。

只有这些机制协同工作，Agent 才具备真正的生产级恢复能力。
