
# 037 Scheduler Architecture：调度器总体架构

## 1. 学习目标

本节建立企业级 Agent Scheduler 的总体架构。

完成本节后，应能够：

- 区分 TaskService、Scheduler、Worker 和 ExecutionEngine。
- 理解 Scheduler 的核心职责。
- 设计任务从创建到执行的完整流转。
- 设计多 Scheduler 实例的并发调度。
- 理解 PostgreSQL 与 Redis 的职责边界。
- 设计任务优先级、并发配额和延迟重试。

## 2. Scheduler 是什么

Scheduler 是任务调度协调中心。

它决定：

- 哪些任务可以被调度；
- 哪些任务优先执行；
- 哪些任务需要延迟执行；
- 哪些租户可以获得执行配额；
- 哪些失联执行需要恢复；
- 哪些失败任务可以重新调度。

Scheduler 不直接执行 Agent Graph。

真正执行 Agent 的是 Worker。

ExecutionEngine 则运行在 Worker 内部。

## 3. 总体架构

```text
                 API Layer
                     |
                 TaskService
                     |
             PostgreSQL Database
                     |
             Transactional Outbox
                     |
              Outbox Dispatcher
                     |
               Redis Streams
                     |
              Scheduler / Worker
                     |
          ExecutionApplicationService
                     |
               ExecutionEngine
                     |
                LangGraph
                     |
        Tool Gateway / Model Gateway
```

建议把系统划分为六层：

| 层 | 主要职责 |
|---|---|
| API Layer | 接收用户请求 |
| Application Layer | 创建任务和执行用例 |
| Persistence Layer | 保存任务和执行状态 |
| Messaging Layer | 可靠传递 Job Message |
| Scheduling Layer | 配额、优先级、重试、恢复 |
| Execution Layer | 真正运行 Agent |

## 4. 组件职责

### 4.1 TaskService

负责：

- 创建 Task；
- 固定 AgentVersion；
- 创建 TaskExecution；
- 创建 OutboxEvent；
- 执行业务事务。

### 4.2 Outbox Dispatcher

负责：

- 查询待发布事件；
- 原子领取 OutboxEvent；
- 将事件发布到 Redis Streams；
- 更新发布状态；
- 处理失败和过期租约。

### 4.3 Scheduler

负责：

- 调度决策；
- 优先级管理；
- 并发配额；
- 延迟重试；
- 恢复协调；
- 调度状态监控。

### 4.4 Worker

负责：

- 接收 Job Message；
- Claim Execution；
- 获取 Worker Lease；
- 创建 Attempt；
- 构建 RuntimeContext；
- 调用 ExecutionEngine；
- 持久化结果；
- ACK 消息。

### 4.5 ExecutionEngine

负责：

- 创建或恢复 Graph；
- 执行 Agent；
- 管理节点运行；
- 调用 Tool Gateway；
- 收集事件；
- 返回执行结果。

## 5. 数据库与消息队列的权威边界

本项目采用：

**PostgreSQL 保存业务权威状态，Redis Streams 负责消息传递。**

不能将 Redis Stream 中存在消息视为任务一定待执行。

也不能将消息 ACK 视为业务任务成功。

例如：

```text
Redis Stream：收到 job-001
PostgreSQL：Execution 已经 COMPLETED
```

此时 Worker 必须检查数据库状态，不应该再次执行。

数据库状态才是最终判断依据。

## 6. 任务流转

```text
Task Created
    |
Execution Created
    |
OutboxEvent Created
    |
Outbox Dispatcher Claims Event
    |
Redis XADD
    |
Worker XREADGROUP
    |
Worker Claims Execution
    |
Acquire Lease
    |
Create Attempt
    |
ExecutionEngine
    |
Persist Result
    |
Database Commit
    |
Redis XACK
```

这里有一个重要原则：

**数据库业务结果提交成功之后，才能 ACK 消息。**

如果数据库提交失败，消息应保持可恢复状态。

## 7. 多 Scheduler 实例

生产环境通常运行多个 Scheduler：

```text
Scheduler-01
Scheduler-02
Scheduler-03
```

它们可能同时看到相同的待调度任务。

因此不能采用：

```python
jobs = await repository.list_pending()

for job in jobs:
    await execute(job)
```

这种先查询、后处理的方式存在竞争窗口。

应该采用数据库原子 Claim、条件更新或带行锁的领取机制。

例如：

```sql
SELECT id
FROM task_executions
WHERE status = 'PENDING'
ORDER BY priority DESC, created_at ASC
FOR UPDATE SKIP LOCKED
LIMIT 10;
```

实际领取必须在事务内完成，并更新状态或创建对应执行所有权记录。

`SKIP LOCKED` 可以减少多个 Scheduler 对同一批记录的竞争，但仍需要完整的状态机和唯一约束。

## 8. 优先级与公平调度

建议任务优先级至少包含：

- tenant priority；
- task priority；
- created_at；
- retry availability。

不能只使用简单的 FIFO。

否则某个大租户可能长期占用 Worker，导致小租户任务无法执行。

可以采用：

- Tenant Quota；
- Weighted Fair Scheduling；
- Per-Tenant Concurrency Limit；
- Global Concurrency Limit；
- Priority Aging。

Priority Aging 用于防止低优先级任务长期饥饿。

## 9. 并发配额

需要区分：

- 全局最大并发数；
- 单租户最大并发数；
- 单 Agent 最大并发数；
- 单 Worker 最大并发数；
- 单工具最大并发数。

配额不能只放在单个 Scheduler 进程的内存中。

多实例环境需要共享的、具有原子性的配额管理方案。

数据库条件更新、租约记录或专门的分布式协调机制都可以作为实现方式。

## 10. 延迟重试

失败任务不应立即无限重试。

Scheduler 应根据：

- retryable；
- attempts；
- max_attempts；
- available_at；
- deadline；
- cancellation；
- 幂等性；

决定是否重新调度。

延迟重试应由持久化时间字段驱动，不能仅依赖进程内 asyncio.sleep。

## 11. 恢复协调

Scheduler 或专门 Recovery Worker 应扫描：

- Lease 已过期的 Execution；
- 长时间没有 Heartbeat 的 Attempt；
- 状态不一致的 Execution；
- 未完成但消息已丢失的任务；
- 超过 Deadline 的任务。

发现异常后不能直接盲目重新执行。

需要先判断旧 Worker 是否仍可能拥有执行权，并通过 Fencing Token 保证新旧 Worker 的写入隔离。

## 12. 测试设计

- 多 Scheduler 同时 Claim。
- 同一 Execution 不被重复 Claim。
- 不同租户配额隔离。
- 高优先级任务能够优先执行。
- 低优先级任务不会永久饥饿。
- 延迟任务不会提前执行。
- 过期 Lease 能够进入恢复流程。
- 数据库状态与消息状态不一致时，以业务状态为准。

## 13. 验收标准

- Scheduler 不直接运行 Agent Graph。
- Worker 不依赖单进程内存保存唯一任务状态。
- PostgreSQL 是业务状态权威来源。
- Redis 仅承担消息传递职责。
- 多 Scheduler Claim 具有原子性。
- 延迟重试和恢复具有持久化状态。

## 14. 本节总结

Scheduler 是调度协调层，不是 Agent 执行引擎。

通过数据库权威状态、可靠消息传递、执行租约和 Worker 恢复机制，可以构建可扩展的分布式 Agent 执行平台。
