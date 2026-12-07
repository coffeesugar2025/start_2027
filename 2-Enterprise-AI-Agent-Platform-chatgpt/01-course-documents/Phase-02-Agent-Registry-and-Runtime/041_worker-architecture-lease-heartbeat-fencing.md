
# 041 Worker Architecture：Task Claiming、Lease、Heartbeat 与 Fencing Token

## 1. 学习目标

本节建立企业级 Agent Worker 执行架构。

完成后应能够：

- 设计 Worker 生命周期；
- 实现 Task Execution Claim；
- 理解 Worker Lease；
- 实现 Heartbeat；
- 使用 Fencing Token 防止旧 Worker 写入；
- 理解消息 Pending 与业务执行权的区别；
- 处理 Worker 失联和恢复。

本节对应原 Scheduler 课程：

- 2.9.5 Worker Architecture
- 2.9.6 Task Claiming
- 2.9.7 Worker Lease
- 2.9.8 Heartbeat
- 2.9.9 Fencing Token

## 2. Worker 的职责

Worker 是实际执行 Agent 的运行进程。

它不应该负责整个系统的调度决策。

Worker 主要负责：

1. 消费 Job Message；
2. 读取业务状态；
3. Claim Execution；
4. 获取执行 Lease；
5. 创建 TaskAttempt；
6. 构建 RuntimeContext；
7. 调用 ExecutionEngine；
8. 定期发送 Heartbeat；
9. 保存执行结果；
10. ACK 消息。

建议架构：

```text id="4l9hkc"
Worker Process
├── WorkerBootstrap
├── JobConsumer
├── ExecutionClaimer
├── LeaseManager
├── HeartbeatService
├── RuntimeContextBuilder
├── ExecutionEngine
├── ResultPersister
├── JobAcknowledger
└── GracefulShutdownHandler
```

各组件通过接口协作，避免 Worker 主循环直接依赖所有基础设施实现。

## 3. Worker 主流程

```text id="70y04e"
Receive Job
    |
Load Execution
    |
Validate Business State
    |
Claim Execution
    |
Acquire Lease
    |
Create Attempt
    |
Build RuntimeContext
    |
Execute Agent Graph
    |
Persist Result
    |
Commit Transaction
    |
ACK Message
```

消息到达不代表执行权已经获得。

Redis 只提供消息，PostgreSQL 才是业务状态权威来源。

## 4. Task Claiming

多个 Worker 可能同时收到同一个 Execution 的消息。

必须保证只有一个 Worker 成功获得执行权。

不能采用：

```python id="g4v20k"
execution = await repository.get(execution_id)

if execution.status == "PENDING":
    execution.status = "RUNNING"
```

这是典型的 Read-Then-Write Race Condition。

两个 Worker 可能同时读取 PENDING，然后同时执行。

### 4.1 条件更新

可以使用数据库原子更新：

```sql id="x6g89b"
UPDATE task_executions
SET
    status = 'RUNNING',
    worker_id = :worker_id,
    started_at = NOW(),
    updated_at = NOW()
WHERE id = :execution_id
  AND tenant_id = :tenant_id
  AND status = 'PENDING'
RETURNING id;
```

只有成功返回记录的 Worker 才能继续。

但完整实现还必须创建 Lease、分配 Attempt 和 fencing_token，并保证这些操作处于同一个合理的数据库事务中。

### 4.2 Claim 事务

推荐：

```text id="e8z7c5"
BEGIN
    |
SELECT Execution FOR UPDATE
    |
检查 Task 状态
    |
检查 Execution 状态
    |
检查取消状态
    |
检查 Deadline
    |
检查可重试条件
    |
分配新的 fencing_token
    |
创建 TaskAttempt
    |
创建或更新 Worker Lease
    |
更新 Execution 状态
    |
COMMIT
```

数据库锁顺序延续之前的工程约束：

```text id="z1rtgd"
AgentTask
    ->
TaskExecution
    ->
TaskAttempt
```

不能在不同服务中随意改变锁顺序，否则容易引入死锁。

## 5. Worker Lease

Lease 是执行所有权的租约。

它表示：

某个 Worker 在一定时间范围内拥有当前 Execution 的执行权。

建议字段：

```sql id="x38gqw"
CREATE TABLE worker_leases (
    id UUID PRIMARY KEY,

    tenant_id UUID NOT NULL,
    execution_id UUID NOT NULL UNIQUE,
    attempt_id UUID NOT NULL,

    worker_id VARCHAR(128) NOT NULL,

    fencing_token BIGINT NOT NULL,

    acquired_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    last_heartbeat_at TIMESTAMPTZ NOT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

生产项目中还需要：

- 外键；
- CHECK 约束；
- 租户索引；
- 执行状态约束；
- Lease 清理策略；
- 迁移脚本。

Lease 不能简单等同于 Worker 进程是否存在。

Worker 可能仍在运行，但网络隔离导致无法更新 Lease。

## 6. Heartbeat

Worker 必须定期证明自己仍然拥有执行权。

例如：

```python id="f5u2vn"
async def heartbeat_loop(
    lease_manager,
    execution_id,
    worker_id,
    fencing_token,
    interval_seconds,
    stop_event,
):
    while not stop_event.is_set():
        await lease_manager.renew(
            execution_id=execution_id,
            worker_id=worker_id,
            fencing_token=fencing_token,
        )

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=interval_seconds,
            )
        except TimeoutError:
            pass
```

Heartbeat 失败时不能继续假定执行权有效。

应进入 Lease Lost 处理流程。

建议：

- Heartbeat 间隔显著小于 Lease TTL；
- 网络超时小于 Lease TTL；
- 对短暂网络错误设置有限重试；
- Lease 无法确认时停止提交业务结果。

## 7. 原子续租

续租必须检查当前 Worker 和 fencing_token。

```sql id="n3ps7b"
UPDATE worker_leases
SET
    expires_at = NOW()
        + (:lease_seconds * INTERVAL '1 second'),
    last_heartbeat_at = NOW(),
    updated_at = NOW()
WHERE execution_id = :execution_id
  AND worker_id = :worker_id
  AND fencing_token = :fencing_token
  AND expires_at > NOW()
RETURNING execution_id;
```

如果没有返回记录，说明续租失败。

不能允许已经过期的 Lease 被旧 Worker 无条件续回。

是否允许原 Worker 恢复执行，应由 Recovery 和重新 Claim 流程决定。

## 8. Fencing Token

仅使用 Lease 仍然可能遇到旧 Worker 问题。

例如：

```text id="gj7v0c"
Worker A 获得 Token 10
    |
A 网络隔离
    |
Lease 过期
    |
Worker B 获得 Token 11
    |
B 执行成功
    |
A 恢复
```

如果 A 仍然能够写入结果，就可能覆盖 B 的结果。

Fencing Token 解决这个问题。

每次新的执行所有权都获得严格递增的 Token。

旧 Token 永远不能覆盖新 Token。

### 8.1 结果提交

示意：

```sql id="kp4q8v"
UPDATE task_executions
SET
    status = :new_status,
    result = :result,
    updated_at = NOW()
WHERE id = :execution_id
  AND worker_id = :worker_id
  AND fencing_token = :fencing_token
  AND status = 'RUNNING';
```

这类条件更新应与 Attempt 状态更新、Task 状态推进放在一致的事务中。

不能只在内存中比较 Token。

### 8.2 Token 单调递增

Token 应由数据库权威分配。

例如：

```sql id="m4h2wc"
UPDATE task_executions
SET
    fencing_token = fencing_token + 1
WHERE id = :execution_id
RETURNING fencing_token;
```

更复杂的 Claim 流程可以在 `SELECT FOR UPDATE` 后分配 Token。

关键要求是：Token 必须由并发安全的数据库事务产生。

### 8.3 外部副作用

Fencing Token 保护本平台数据库写入。

如果工具调用直接修改外部系统，外部系统也需要支持：

- 幂等键；
- 版本条件；
- 请求去重；
- 操作状态查询；
- 或外部资源侧的 fencing 检查。

否则旧 Worker 仍可能对外部系统产生副作用。

## 9. Lease Lost 处理

当 Worker 无法续租时：

1. 设置本地执行停止信号；
2. 停止发起新的工具调用；
3. 尽可能取消可取消的外部请求；
4. 停止提交业务结果；
5. 释放本地资源；
6. 不主动覆盖其他 Worker 的状态；
7. 让 Recovery 流程决定后续处理。

旧 Worker 不能因为恢复网络就自动恢复执行权。

## 10. Worker 消息 ACK

Worker 处理消息时需要区分：

- Execution 已经完成；
- Execution 正在由其他 Worker 执行；
- 当前 Worker 成功 Claim；
- 消息无效；
- 业务数据库暂时不可用。

对于 Execution 已完成的重复消息，可以在确认业务状态后安全 ACK。

对于数据库不可用，不能提前 ACK。

对于当前 Worker 没有获得执行权的情况，需根据业务状态判断是安全 ACK、延迟处理还是保留消息，不能统一采取一种做法。

## 11. 测试设计

- 两个 Worker 并发 Claim 同一 Execution。
- 只有一个 Claim 成功。
- Worker Lease 到期后无法续租。
- Heartbeat 成功时续租时间更新。
- 错误 fencing_token 无法写入结果。
- 新 Token 能阻止旧 Worker 覆盖状态。
- Lease Lost 后 Worker 停止提交。
- 重复消息不会重复创建 Attempt。
- 外部副作用具有幂等保障。

## 12. 验收标准

- Task Claim 由数据库原子机制保证。
- Worker Lease 具有过期时间。
- Heartbeat 校验 Worker ID 和 Token。
- Fencing Token 严格递增。
- 结果提交校验 Token。
- Lease Lost 后禁止旧 Worker 提交。
- 消息 ACK 与业务状态保持正确顺序。

## 13. 本节总结

Worker Lease 解决执行权的时间边界问题。

Heartbeat 证明 Worker 仍在续租。

Fencing Token 解决旧 Worker 恢复后继续写入的问题。

三者必须共同使用。
