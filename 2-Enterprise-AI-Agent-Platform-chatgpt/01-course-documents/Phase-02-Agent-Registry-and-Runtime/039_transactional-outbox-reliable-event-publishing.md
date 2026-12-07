
# 039 Transactional Outbox：可靠事件发布

## 1. 学习目标

本节建立 Transactional Outbox 模式。

完成本节后，应能够：

- 理解 Dual Write Problem；
- 设计 OutboxEvent 表；
- 在同一数据库事务中保存业务数据和待发布事件；
- 使用 SKIP LOCKED 并发领取事件；
- 理解至少一次投递；
- 设计重复发布与消费幂等。

## 2. Dual Write Problem

假设创建 Task 时需要完成两件事：

1. 向 PostgreSQL 插入 Task 和 Execution；
2. 向 Redis Stream 发布 Job Message。

直接写：

```python
await task_repository.create(task)
await redis.xadd("agent:jobs", message)
```

会出现两个独立系统之间的事务问题。

### 情况 A

PostgreSQL 成功，Redis 失败。

结果：

```text
Task 已创建
Execution 已创建
Job Message 没有发布
```

任务可能永久停留在 PENDING。

### 情况 B

Redis 发布成功，PostgreSQL 失败。

结果：

```text
Job Message 已发布
Task 创建失败
```

Worker 可能收到一条没有对应业务记录的消息。

这就是 Dual Write Problem。

## 3. Outbox 模式

核心思想：

**业务数据与待发布事件在同一个数据库事务中提交。**

```text
BEGIN
   |
INSERT Task
   |
INSERT TaskExecution
   |
INSERT OutboxEvent
   |
COMMIT
```

之后由独立 Dispatcher 读取 OutboxEvent 并发布到 Redis。

这样至少可以保证：

- Task 创建成功时，OutboxEvent 同时存在；
- Task 创建失败时，OutboxEvent 不会单独存在。

## 4. Outbox 状态机

建议：

```text
PENDING
   |
   | Claim
   v
PROCESSING
   |
   ├── 发布成功 -> PUBLISHED
   |
   ├── 临时失败 -> PENDING
   |
   └── 超过最大次数 -> FAILED
```

状态定义：

| 状态 | 含义 |
|---|---|
| PENDING | 等待发布 |
| PROCESSING | 已被 Dispatcher 领取 |
| PUBLISHED | 已成功发布 |
| FAILED | 超过重试限制 |

过期 PROCESSING 记录需要支持重新领取。

## 5. 表结构设计

```sql
CREATE TABLE outbox_events (
    id UUID PRIMARY KEY,

    tenant_id UUID NOT NULL,

    event_key VARCHAR(255) NOT NULL,
    event_type VARCHAR(128) NOT NULL,
    schema_version INTEGER NOT NULL DEFAULT 1,

    aggregate_type VARCHAR(128) NOT NULL,
    aggregate_id UUID NOT NULL,
    execution_id UUID,

    payload JSONB NOT NULL,

    status VARCHAR(32) NOT NULL DEFAULT 'PENDING',

    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 10,

    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    locked_by VARCHAR(128),
    locked_until TIMESTAMPTZ,

    claim_generation BIGINT NOT NULL DEFAULT 0,

    published_at TIMESTAMPTZ,
    last_error TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_outbox_tenant_event
        UNIQUE (tenant_id, event_key),

    CONSTRAINT ck_outbox_status
        CHECK (
            status IN (
                'PENDING',
                'PROCESSING',
                'PUBLISHED',
                'FAILED'
            )
        ),

    CONSTRAINT ck_outbox_attempts
        CHECK (
            attempts >= 0
            AND max_attempts > 0
        ),

    CONSTRAINT ck_outbox_lock_consistency
        CHECK (
            (
                status = 'PROCESSING'
                AND locked_by IS NOT NULL
                AND locked_until IS NOT NULL
            )
            OR
            (
                status <> 'PROCESSING'
                AND locked_by IS NULL
                AND locked_until IS NULL
            )
        )
);
```

索引：

```sql
CREATE INDEX ix_outbox_pending_available
ON outbox_events (available_at, created_at)
WHERE status = 'PENDING';

CREATE INDEX ix_outbox_processing_expiry
ON outbox_events (locked_until)
WHERE status = 'PROCESSING';

CREATE INDEX ix_outbox_aggregate
ON outbox_events (aggregate_type, aggregate_id);
```

生产项目应通过 Alembic 管理表结构，不要在应用启动时随意执行建表 SQL。

## 6. 为什么需要 claim_generation

仅使用 locked_by 可能不足以避免旧 Dispatcher 覆盖新 Dispatcher 的状态。

假设：

```text
Dispatcher A Claim Event
    |
A 暂停
    |
Lease 过期
    |
Dispatcher B 重新 Claim
    |
B 发布成功
    |
A 恢复并更新状态
```

A 不应该覆盖 B 的结果。

claim_generation 可以作为递增的领取代数。

每次 Claim 时递增。

更新状态时必须校验：

- event_id；
- locked_by；
- claim_generation；
- 当前状态；
- Lease 是否仍然有效。

这是一种针对 Dispatcher 所有权的 fencing 机制。

它与 Worker Execution Lease 不是同一套租约。

## 7. Application Service 事务边界

Repository 负责数据访问，不应该擅自提交事务。

建议：

```python
async with session.begin():

    task = await task_repository.create(
        session=session,
        task=task
    )

    execution = await execution_repository.create(
        session=session,
        execution=execution
    )

    event = await outbox_repository.create(
        session=session,
        event=event
    )
```

事务提交由 Application Service 管理。

三个 Repository 操作必须使用同一个 Session 和同一个事务。

不能让每个 Repository 自己 commit。

## 8. Outbox Repository

接口建议：

```python
from typing import Protocol


class OutboxRepository(Protocol):

    async def create(
        self,
        session,
        event,
    ):
        ...

    async def claim_batch(
        self,
        session,
        dispatcher_id: str,
        batch_size: int,
        lease_seconds: int,
    ):
        ...

    async def mark_published(
        self,
        session,
        event_id,
        dispatcher_id: str,
        generation: int,
    ):
        ...

    async def schedule_retry(
        self,
        session,
        event_id,
        dispatcher_id: str,
        generation: int,
        available_at,
        error: str,
    ):
        ...
```

以上是 Repository 契约。

完整实现需要在后续 Dispatcher 部分落地，不能把接口定义误认为功能已经完成。

## 9. 原子领取

多个 Dispatcher 可以并行工作。

建议使用：

```sql
WITH candidates AS (
    SELECT id
    FROM outbox_events
    WHERE status = 'PENDING'
      AND available_at <= NOW()
    ORDER BY available_at, created_at
    FOR UPDATE SKIP LOCKED
    LIMIT :batch_size
)
UPDATE outbox_events AS e
SET
    status = 'PROCESSING',
    locked_by = :dispatcher_id,
    locked_until = NOW()
        + (:lease_seconds * INTERVAL '1 second'),
    attempts = attempts + 1,
    claim_generation = claim_generation + 1,
    updated_at = NOW()
FROM candidates
WHERE e.id = candidates.id
RETURNING e.*;
```

这里的 UPDATE 和 SELECT 在同一条 SQL 中完成。

外层必须处于数据库事务内。

领取后应尽快提交事务。

不要在持有数据库行锁时调用 Redis。

## 10. 为什么不承诺 Exactly Once

假设：

1. Dispatcher 成功执行 Redis XADD；
2. Redis 已经收到消息；
3. Dispatcher 在更新 PostgreSQL 前崩溃。

数据库仍然认为事件未发布。

恢复后 Dispatcher 可能再次 XADD。

因此可能产生重复消息。

Transactional Outbox 的典型语义是：

**至少一次投递，而不是跨 PostgreSQL 和 Redis 的 exactly-once。**

可靠性需要：

- 稳定 event_id；
- 重复消息识别；
- 消费幂等；
- Execution Claim；
- 业务状态校验。

## 11. 事件契约版本

OutboxEvent 必须保存：

- event_type；
- schema_version；
- payload。

消费者根据 event_type 和 schema_version 解析消息。

不要将数据库 ORM 对象直接序列化成消息。

消息 Schema 应独立于 ORM 模型。

旧消息可能在队列中停留很久，因此事件 Schema 需要有兼容策略。

## 12. 测试设计

- Task、Execution、Outbox 同事务提交。
- Task 创建失败时 Outbox 不存在。
- 两个 Dispatcher 不重复领取同一事件。
- 领取后能够更新状态。
- 旧 claim_generation 不能覆盖新领取结果。
- Redis 发布成功但 DB 更新失败时允许重复投递。
- 重复消息不会重复执行业务操作。
- 超过 max_attempts 进入 FAILED。

## 13. 验收标准

- 业务记录和 OutboxEvent 同事务提交。
- Repository 不自行提交事务。
- 多 Dispatcher 领取具有原子性。
- 领取使用 Lease 和 claim_generation。
- 发布语义明确为至少一次。
- 消费端具备幂等能力。

## 14. 本节总结

Transactional Outbox 解决的是业务数据库与消息系统之间的可靠事件发布问题。

它不提供跨系统 exactly-once，但能让任务创建和消息发布之间建立可恢复的可靠边界。
