
# 042 Scheduler 完整性、审计服务与集成验收

## 1. 学习目标

本节完成 Scheduler 的剩余能力，并建立 Phase 2 的集成验收标准。

覆盖原 Scheduler 课程：

- 2.9.10 Retry Scheduling
- 2.9.11 Dead Letter Queue
- 2.9.12 Worker Recovery
- 2.9.13 Concurrency Control
- 2.9.14 Graceful Shutdown
- 2.9.15 Scheduler Integration

同时介绍 Audit Service 的基础设计。

## 2. Retry Scheduling

Retry Scheduler 负责决定失败任务是否以及何时重新执行。

不能将所有异常都视为可重试。

需要结合：

- error_code；
- retryable；
- attempt_count；
- max_attempts；
- available_at；
- deadline；
- cancellation status；
- 副作用幂等性。

### 2.1 Retry 状态机

```text id="u38ex2"
RUNNING
   |
Execution Failed
   |
Classify Error
   |
Retry Allowed?
   |
   ├── No -> FAILED
   |
   └── Yes
         |
      Max Attempts?
         |
         ├── Yes -> DEAD
         |
         └── No
               |
           Calculate Delay
               |
           PENDING_RETRY
               |
           available_at
               |
           Scheduler Claim
```

### 2.2 指数退避

建议：

\[
delay = \min(maxDelay,\ base \times 2^{attempt-1}) + jitter
\]

例如：

```python id="v7w6tb"
import random


def calculate_retry_delay(
    attempt: int,
    base: float = 2.0,
    maximum: float = 300.0,
    jitter: float = 1.0,
) -> float:

    exponential = min(
        maximum,
        base * (2 ** max(0, attempt - 1))
    )

    return exponential + random.uniform(
        0,
        jitter,
    )
```

生产实现应使用可测试的随机数注入或确定性测试替代随机行为。

## 3. Retry 数据模型

建议在 TaskExecution 或专门 Retry Schedule 表中保存：

```text id="h8up0u"
attempt_count
max_attempts
available_at
last_error_code
last_error_message
retry_policy
deadline_at
```

如果使用独立 Retry Schedule 表，应建立：

- execution_id 唯一或适当复合约束；
- tenant_id；
- available_at；
- status；
- 创建和更新时间；
- 查询索引。

调度时间必须持久化。

不能依赖 Worker 内存中的 `asyncio.sleep()`。

## 4. Dead Letter Queue

DLQ 用于保存无法继续自动处理的消息或任务。

进入 DLQ 的情况可能包括：

- 达到最大重试次数；
- 消息 Schema 不兼容；
- 消息无法解析；
- 不可恢复的业务错误；
- 人工策略要求停止自动重试。

需要区分：

**Redis 消息 DLQ 与业务 Execution 的 DEAD 状态不是一回事。**

消息格式损坏可能进入消息 DLQ。

业务任务失败则应该由 Execution 状态机记录。

建议建立业务级失败记录：

```sql id="l98h4f"
CREATE TABLE dead_letter_executions (
    id UUID PRIMARY KEY,

    tenant_id UUID NOT NULL,
    execution_id UUID NOT NULL UNIQUE,

    reason_code VARCHAR(128) NOT NULL,
    reason_message TEXT,

    attempts INTEGER NOT NULL,
    failed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    replay_count INTEGER NOT NULL DEFAULT 0,
    last_replayed_at TIMESTAMPTZ
);
```

生产环境应补充权限、保留期限和审计字段。

## 5. DLQ Replay

不能把 DLQ 消息直接重新塞入 Redis 就认为完成恢复。

Replay 必须经过：

1. 管理员身份认证；
2. 租户范围校验；
3. 查看失败原因；
4. 检查 AgentVersion；
5. 检查当前工具权限；
6. 检查是否存在外部副作用；
7. 创建新的执行尝试或恢复记录；
8. 记录 Replay 审计事件。

重放不应悄悄修改原始执行历史。

原始失败记录应保留。

## 6. Worker Recovery

Recovery Worker 负责协调失联执行的恢复。

需要扫描：

- Lease 过期的 Execution；
- Heartbeat 长时间缺失的 Attempt；
- RUNNING 状态但 Worker 已失联的任务；
- 已超时的 Execution；
- 状态不一致的任务；
- 超过 Deadline 的任务。

恢复流程：

```text id="tw34gz"
Find Expired Lease
    |
Lock Execution
    |
Verify Current State
    |
Check Attempt Status
    |
Check Cancellation / Deadline
    |
Invalidate Old Ownership
    |
Increment Fencing Token
    |
Mark Old Attempt Abandoned
    |
Determine Retry Eligibility
    |
Create Retry Schedule
```

Recovery 不能仅凭 Redis Pending 时间判断 Worker 死亡。

必须结合数据库 Lease 和业务状态。

## 7. Concurrency Control

企业级 Agent 平台至少有四层并发限制：

| 级别 | 控制对象 |
|---|---|
| Global | 整个平台 |
| Tenant | 单租户 |
| Agent | 单个 Agent |
| Tool | 单个外部工具 |

还可以控制：

- 单 Worker 最大执行数；
- 单模型 Provider 并发数；
- 单用户任务数；
- 单知识库查询并发数。

### 7.1 不要使用单进程 Semaphore 代替全局配额

```python id="80y2jg"
semaphore = asyncio.Semaphore(10)
```

它只能限制当前进程。

如果有 5 个 Worker 实例，每个实例限制 10 个任务，平台实际可能运行 50 个任务。

全局和租户级配额必须使用共享、并发安全的协调机制。

### 7.2 数据库配额

可以设计：

```sql id="tw9p7s"
CREATE TABLE tenant_execution_quotas (
    tenant_id UUID PRIMARY KEY,

    max_concurrency INTEGER NOT NULL,
    running_count INTEGER NOT NULL DEFAULT 0,

    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_quota_positive
        CHECK (max_concurrency > 0),

    CONSTRAINT ck_running_nonnegative
        CHECK (running_count >= 0)
);
```

配额获取必须原子完成。

不能先 SELECT 再在应用内增加 running_count。

可以使用带条件的 UPDATE，并在同一事务中创建执行所有权记录。

释放配额也必须幂等，防止同一个 Execution 重复减少计数。

## 8. Graceful Shutdown

Worker 不能在收到 SIGTERM 后直接退出。

建议流程：

```text id="a8n4vg"
Receive SIGTERM
    |
Stop Reading New Jobs
    |
Stop New Claims
    |
Keep Heartbeat For Active Jobs
    |
Wait For Active Jobs
    |
Deadline Reached?
    |
    ├── No -> Finish Normally
    |
    └── Yes
          |
      Cooperative Cancellation
          |
      Persist Safe State
          |
      Release / Expire Lease
          |
      Close Resources
          |
      Exit
```

关键原则：

- 不再接收新消息；
- 不再 Claim 新 Execution；
- 正在执行的任务继续保持 Heartbeat；
- 尽可能完成已有工作；
- 达到关闭期限后进入安全停止；
- 不 ACK 尚未可靠处理的消息；
- 清理 HTTP Client、数据库连接和其他资源。

不要在 Shutdown 时主动释放仍然执行中的 Lease，却又允许原 Graph 继续运行。

否则其他 Worker 可能立即接管，形成双执行。

## 9. Scheduler Integration

现在将各组件连接起来。

```text id="t9i5h4"
TaskService
    |
PostgreSQL Transaction
    |
Task + Execution + OutboxEvent
    |
Outbox Dispatcher
    |
Redis Streams
    |
Worker Consumer
    |
Execution Claimer
    |
Worker Lease / Heartbeat
    |
RuntimeContextBuilder
    |
ExecutionEngine
    |
LangGraph
    |
Tool Gateway
    |
Result Persistence
    |
Audit Event
    |
Redis ACK
```

### 9.1 关键不变量

必须保持以下不变量：

1. 一个 Execution 同一时刻最多拥有一个有效执行所有权。
2. 每次新的执行所有权获得更大的 Fencing Token。
3. 旧 Token 无法提交执行结果。
4. Task 创建和 OutboxEvent 创建处于同一事务。
5. 数据库结果提交成功后才能 ACK。
6. 重试不能改变 Task 创建时固定的 AgentVersion。
7. 已取消任务不能被普通 Retry Scheduler 重新调度。
8. 每个 Attempt 独立构建 RuntimeContext。
9. Checkpoint 不保存 Secret 和客户端对象。
10. Tool Gateway 必须在调用边界执行授权。
11. Lease、Heartbeat 和 Recovery 共同保护执行所有权。
12. 所有业务状态变化都应可追踪。

## 10. Audit Service 基础设计

Audit Service 用于记录重要业务操作和安全决策。

建议事件类型：

- task.created；
- execution.claimed；
- execution.started；
- execution.completed；
- execution.failed；
- execution.cancelled；
- execution.retried；
- worker.lease_lost；
- tool.authorization_denied；
- tool.executed；
- execution.replayed。

审计记录建议字段：

```python id="v4u1nd"
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class AuditEvent:
    event_id: str
    tenant_id: str

    actor_type: str
    actor_id: str

    action: str
    resource_type: str
    resource_id: str

    execution_id: str | None
    correlation_id: str

    outcome: str
    occurred_at: datetime

    metadata: dict[str, Any]
```

审计与普通应用日志不同：

- 日志主要用于运行排障；
- 审计用于证明谁在何时对什么资源执行了什么操作，以及结果如何。

## 11. 审计可靠性

重要业务操作的审计事件应与业务状态更新建立可靠关联。

可以采用：

- 同事务写入 Audit Event；
- Transactional Outbox；
- 独立审计存储；
- 追加式写入；
- 访问控制和保留策略。

如果审计必须与业务事务严格一致，应在同一个数据库事务中保存审计记录或 Outbox 记录。

不能先提交业务状态，再假设后续日志一定会写成功。

## 12. 集成测试场景

### 场景 A：正常执行

- 创建 Task；
- 创建 Execution；
- 写入 Outbox；
- Dispatcher 发布；
- Worker Claim；
- 执行 Agent；
- 保存结果；
- ACK；
- 生成审计记录。

### 场景 B：Worker 崩溃

- Worker 获得 Lease；
- 创建 Attempt；
- 执行过程中崩溃；
- Lease 过期；
- Recovery 发现失联；
- 新 Worker 获得更大 Token；
- 恢复或重试；
- 旧 Worker 无法覆盖结果。

### 场景 C：重复消息

- 同一 event_id 发布两次；
- 两个 Worker 同时消费；
- 只有一个成功 Claim；
- 另一个安全处理重复消息。

### 场景 D：取消与重试竞争

- 用户取消任务；
- Retry Scheduler 同时扫描；
- 数据库状态条件阻止重新调度；
- 最终任务保持 CANCELLED。

### 场景 E：配额竞争

- 多个 Worker 同时申请同一租户配额；
- running_count 不超过 max_concurrency；
- 完成后配额只释放一次。

## 13. Phase 2 验收清单

- [ ] ExecutionEngine 与 Scheduler 职责分离。
- [ ] LangGraph State 与 RuntimeContext 分离。
- [ ] Tool Gateway 执行期授权。
- [ ] Execution Event 契约稳定。
- [ ] Streaming Adapter 不暴露框架内部对象。
- [ ] Timeout 和 Cancellation 正常工作。
- [ ] Checkpoint 支持持久化和恢复。
- [ ] 多 Scheduler 并发 Claim 安全。
- [ ] Redis Streams 使用 Consumer Group。
- [ ] Outbox 与业务数据同事务。
- [ ] Dispatcher 支持 Lease 和重试。
- [ ] Worker Claim 具有原子性。
- [ ] Heartbeat 和 Fencing Token 生效。
- [ ] Retry 和 DLQ 状态明确。
- [ ] Recovery 不会造成双执行。
- [ ] Concurrency Quota 具有原子性。
- [ ] Graceful Shutdown 不丢失执行状态。
- [ ] Audit Event 可追踪。

## 14. 本节总结

Scheduler 不只是一个定时扫描器。

它是协调消息、执行权、重试、恢复、配额和 Worker 生命周期的分布式调度系统。

Phase 2 的完成标准不是每个组件都能单独运行，而是整个执行链路在重复消息、进程崩溃、网络故障和并发竞争下仍然保持正确。
