# 082 Memory 与 LangGraph Runtime 集成

## 1. 学习目标

本节建立 Memory 与 LangGraph 的集成架构。

完成后应能够：

- 区分 Graph State、Checkpoint 和 Long-term Memory；
- 设计 Memory Adapter；
- 在 Graph Node 中调用 Memory；
- 避免把运行时对象放入 Graph State；
- 处理恢复、授权和幂等写入。

## 2. 三种不同的数据概念

### Graph State

当前 Graph 执行过程中使用的数据，例如分析结果、当前步骤和工具结果。

### Checkpoint

用于保存和恢复 Graph 执行状态，支持中断恢复、续跑和调试。

### Long-term Memory

跨任务和跨会话持续存在的业务记忆，例如用户偏好、项目背景和历史决策。

三者不能混为一个存储模型。

## 3. 推荐架构

```text
Agent Runtime
     |
     v
LangGraph
     |
     +---- Graph State
     |       |
     |       v
     |    Checkpointer
     |
     +---- Memory Node
             |
             v
       Memory Application Service
             |
             +---- Memory Repository
             |
             +---- Memory Retriever
             |
             +---- Memory Store
```

## 4. Thread 与 Owner

Thread ID 不应该直接作为 Memory Owner。

一个用户可以有多个 Thread，一个项目也可能有多个用户参与。

建议分别管理：

- tenant_id；
- user_id；
- project_id；
- thread_id；
- task_id；
- execution_id。

Thread 标识 Graph 会话，Owner 和 Scope 决定 Memory 归属。

## 5. Graph State

```python
from typing import TypedDict


class AgentState(TypedDict, total=False):

    user_input: str

    memory_context: list[dict]

    knowledge_context: list[dict]

    analysis: str

    final_answer: str
```

Graph State 可以保存本次执行需要的结构化结果。

但不应该保存：

- AsyncSession；
- HTTP Client；
- 数据库连接；
- Model 实例；
- Tool 实例；
- RuntimeContext 对象；
- Secret；
- asyncio.Event。

这些对象属于 Runtime Resource 或依赖注入上下文。

## 6. Memory Node

```python
async def load_memory_node(
    state,
    config,
    *,
    memory_service,
    runtime_context,
):

    result = await memory_service.retrieve(
        query=state["user_input"],
        tenant_id=runtime_context.tenant_id,
        owner_id=runtime_context.user_id,
        scope="USER",
    )

    return {
        "memory_context": [
            {
                "memory_id": item.memory_id,
                "content": item.content,
            }
            for item in result
        ]
    }
```

这是依赖关系示意。

实际 Node 依赖注入方式应由 Runtime Adapter 统一实现。

不要在 Node 内直接创建数据库连接。

## 7. Memory Write Node

记忆写入不应在每次 Graph 结束时无条件执行。

建议：

```text
Agent Execution
      |
      v
Task Result
      |
      v
Memory Candidate Extraction
      |
      v
Write Policy
      |
      v
Memory Persistence
```

如果 Memory 写入失败，不一定要让已经成功的 Agent Task 变成失败。

应明确选择同步一致性或异步最终一致性策略。

## 8. Checkpoint 恢复

恢复时：

1. 读取 Checkpoint；
2. 恢复 Graph State；
3. 重新构建 RuntimeContext；
4. 重新检查当前身份；
5. 按需读取 Memory；
6. 继续执行。

不能假设 Checkpoint 中的权限在恢复时仍然有效。

权限可能已经被撤销。

## 9. 幂等写入

Graph 可能因为重试重复执行 Memory Write。

建议使用：

- stable operation_id；
- source_execution_id；
- source_node_id；
- unique constraint；
- idempotency key。

例如：

```text
(tenant_id, owner_id, operation_id)
```

作为唯一业务约束。

数据库唯一约束是最终并发保护，不能只依赖应用层先查后写。

## 10. RuntimeContext 边界

RuntimeContext 是每个 Attempt 构建的运行时依赖集合。

它可以包含 Identity、Agent、Model、Tool、Knowledge、Control 和 Resources。

RuntimeContext 不等于 Graph State。

Graph State 不应该保存 RuntimeContext 的完整对象。

## 11. 测试设计

- Memory Node 能读取记忆；
- Tenant Context 正确传递；
- Graph State 不包含数据库 Session；
- Checkpoint 恢复后重新构建 RuntimeContext；
- 权限撤销后恢复执行不能越权；
- 重试不会重复写入；
- Memory 失败按策略降级；
- Graph State 可以序列化。

## 12. 验收标准

- Checkpoint 和 Memory 存储分离；
- Thread 与 Owner 分离；
- RuntimeContext 与 Graph State 分离；
- Memory 访问始终执行授权；
- 写入操作具备幂等性。
