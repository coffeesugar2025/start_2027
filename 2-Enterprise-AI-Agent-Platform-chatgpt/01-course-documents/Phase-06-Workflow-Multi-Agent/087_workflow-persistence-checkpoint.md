# 087 Workflow Persistence 与 Checkpoint

## 1. 学习目标

本节建立 Workflow 状态持久化和恢复机制。

完成后应能够：

- 理解 Checkpoint；
- 区分业务状态与 Graph 状态；
- 设计 Thread 与 Execution 的关系；
- 实现中断恢复；
- 处理版本兼容；
- 设计 Checkpoint 安全策略。

## 2. 为什么需要 Checkpoint

企业级 Workflow 可能运行数分钟、数小时甚至更久。

期间可能出现：

- Worker 重启；
- 服务部署；
- 网络异常；
- 用户暂停；
- 人工审批；
- 模型调用失败；
- 任务取消。

没有持久化机制，系统就无法可靠恢复。

## 3. Checkpoint 的职责

Checkpoint 保存 Graph 执行所需的状态快照。

它不等于：

- Task；
- TaskExecution；
- TaskAttempt；
- Memory；
- RuntimeContext；
- AgentVersion。

这些对象有各自的生命周期和存储职责。

## 4. 业务数据层级

```text
AgentTask
   |
   +---- TaskExecution
             |
             +---- TaskAttempt
             |
             +---- TaskAttempt
             |
             +---- Checkpoint
```

一个 Task 可以有多个 Execution。

一个 Execution 可以有多个 Attempt。

Checkpoint 属于特定 Graph 执行上下文，不能替代业务执行记录。

## 5. Thread ID

Thread ID 用于定位 Graph 会话。

不要将 Thread ID 直接当作：

- tenant_id；
- task_id；
- execution_id；
- user_id。

建议通过映射关系关联业务实体。

## 6. Checkpointer

LangGraph 支持 Checkpointer 接口。

示意：

```python
from langgraph.checkpoint.memory import MemorySaver


def build_graph():

    builder = StateGraph(WorkflowState)

    builder.add_node(
        "analyze",
        analyze_node,
    )

    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", END)

    checkpointer = MemorySaver()

    return builder.compile(
        checkpointer=checkpointer,
    )
```

MemorySaver 适合开发和测试。

生产环境应根据 LangGraph 版本和部署架构选择持久化 Checkpointer。

## 7. 恢复执行

恢复流程：

```text
Load Task
    |
    v
Load TaskExecution
    |
    v
Validate Execution Status
    |
    v
Load Checkpoint
    |
    v
Rebuild RuntimeContext
    |
    v
Recheck Authorization
    |
    v
Resume Graph
```

恢复时必须重新构建 RuntimeContext。

不能将旧 Attempt 的 Model Client、HTTP Client 或 AsyncSession 从 Checkpoint 中恢复。

## 8. AgentVersion 固定

创建 Task 时应固定 agent_version_id。

Execution 和 Attempt 必须沿用固定版本。

重试不能漂移到新的默认 AgentVersion。

同理，Workflow Definition 也应固定版本。

## 9. 并发恢复

两个 Worker 不能同时恢复并操作同一 Execution。

建议使用：

- Worker Lease；
- Heartbeat；
- Fencing Token；
- 状态行锁；
- Attempt 唯一约束。

数据库锁顺序应固定。

建议：

```text
AgentTask
   ->
TaskExecution
   ->
TaskAttempt
```

不要在数据库事务中执行模型调用或长时间 Graph 运行。

## 10. Checkpoint 安全

禁止在 Checkpoint 中保存：

- API Keys；
- Passwords；
- Model Client；
- HTTP Client；
- AsyncSession；
- asyncio.Event；
- RuntimeContext；
- 不可序列化资源。

只保存恢复所需的结构化业务数据。

## 11. 测试设计

- Graph 状态能够持久化；
- 中断后可以恢复；
- Checkpoint 与 Execution 正确关联；
- 恢复时重新构建 RuntimeContext；
- 权限撤销后不能继续越权；
- 并发 Worker 不会重复执行；
- AgentVersion 不会漂移；
- 不可序列化对象不会进入 State；
- Checkpoint 版本兼容策略有效。

## 12. 验收标准

- Checkpoint 与业务状态分离；
- Thread 与业务实体分离；
- AgentVersion 固定；
- 恢复时重新授权；
- Worker Lease 和 Fencing Token 生效；
- DB Transaction 不跨模型调用。
