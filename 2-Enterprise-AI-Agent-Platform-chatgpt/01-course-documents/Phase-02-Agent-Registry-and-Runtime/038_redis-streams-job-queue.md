
# 038 Job Queue：Redis Streams 消息队列

## 1. 学习目标

本节使用 Redis Streams 设计 Agent Job Queue。

需要掌握：

- Redis Streams 的基本模型；
- Stream 与 Consumer Group；
- Pending Entries List；
- XREADGROUP、XACK、XAUTOCLAIM；
- 消息 ACK 与业务事务的关系；
- 消费幂等；
- 消息丢失与重复投递处理。

## 2. 为什么选择 Redis Streams

常见 Redis 消息机制包括：

| 机制 | 特点 |
|---|---|
| Pub/Sub | 实时广播，不保存离线消息 |
| List | 简单队列模型 |
| Streams | 持久化消息流、Consumer Group、Pending |

本项目推荐 Redis Streams。

原因：

- 支持 Consumer Group；
- 支持 Pending Entries List；
- 支持 ACK；
- 支持消息恢复；
- 适合多个 Worker 并发消费。

不要把 Redis Pub/Sub 当成可靠任务队列。

## 3. 消息模型

建议定义统一 JobMessage：

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class JobMessage:
    event_id: str
    event_type: str
    schema_version: int

    tenant_id: str
    task_id: str
    execution_id: str

    correlation_id: str
    occurred_at: datetime

    payload: dict[str, Any]
```

消息应保持轻量。

不要将完整 RuntimeContext、模型配置密钥或大型文件内容放进 Redis Stream。

消息只负责告诉 Worker：

- 哪个事件发生；
- 哪个 Execution 需要检查；
- 如何关联业务记录。

Worker 收到消息后，必须从 PostgreSQL 获取权威数据。

## 4. Redis Stream 初始化

假设 Stream 名称为：

```text
agent:jobs
```

Consumer Group：

```text
agent-workers
```

初始化：

```redis
XGROUP CREATE agent:jobs agent-workers 0 MKSTREAM
```

如果 Group 已经存在，应将 BUSYGROUP 作为可预期的初始化情况处理，而不是让服务启动失败。

## 5. Worker 消费

示意：

```redis
XREADGROUP GROUP agent-workers worker-01
COUNT 10
BLOCK 5000
STREAMS agent:jobs >
```

参数含义：

- `agent-workers`：Consumer Group；
- `worker-01`：Consumer 名称；
- `COUNT 10`：最多读取 10 条；
- `BLOCK 5000`：等待消息的时间；
- `>`：读取尚未分配给其他 Consumer 的新消息。

Consumer 名称应能区分实例。

可以使用：

```text
worker-{hostname}-{process_id}-{instance_id}
```

生产环境应为实例生成稳定且唯一的运行标识。

## 6. ACK 语义

处理成功后：

```redis
XACK agent:jobs agent-workers 1710000000000-0
```

ACK 代表消息从 Consumer Group 的 Pending 状态中移除。

它不代表 Stream 中的消息被删除。

消息是否从 Stream 删除，由保留和清理策略决定。

最重要的是：

**只有业务数据库事务提交成功之后，才执行 XACK。**

正确顺序：

```text
读取消息
   |
Claim Execution
   |
执行 Agent
   |
持久化结果
   |
COMMIT
   |
XACK
```

错误顺序：

```text
读取消息
   |
XACK
   |
执行 Agent
   |
Worker 崩溃
```

后一种情况可能造成任务消息已经确认，但业务执行结果没有保存。

## 7. ConsumedJob 抽象

不要让应用服务直接依赖 Redis 原始消息格式。

建议：

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class ConsumedJob:
    redis_message_id: str
    message: JobMessage
```

这里必须区分：

- `event_id`：业务事件唯一 ID；
- `redis_message_id`：Redis Stream 消息 ID。

二者用途不同。

同一个 event_id 可能因为 Outbox 重复发布而对应多个 Redis 消息 ID。

因此消费者必须按照业务 event_id 或 execution_id 实现幂等。

## 8. Consumer Protocol

```python
from typing import Protocol


class JobConsumer(Protocol):

    async def read(
        self,
        consumer_name: str,
        count: int,
        block_ms: int,
    ) -> list[ConsumedJob]:
        ...

    async def ack(
        self,
        redis_message_id: str,
    ) -> None:
        ...
```

生产实现还应处理：

- Redis 连接异常；
- 消息格式错误；
- Schema Version 不兼容；
- Consumer Group 初始化；
- Pending 恢复；
- ACK 失败。

## 9. Pending Entries List

如果 Worker 读取消息后崩溃，该消息可能留在 Pending Entries List。

可以通过：

```redis
XPENDING agent:jobs agent-workers
```

查看 Pending 状态。

不能仅因为 Pending 时间较长就认定 Worker 已经死亡。

需要结合：

- Worker Heartbeat；
- Execution Lease；
- Attempt 状态；
- 当前执行所有权。

否则可能出现两个 Worker 同时运行同一 Execution。

## 10. XAUTOCLAIM

Redis Streams 支持：

```redis
XAUTOCLAIM agent:jobs agent-workers worker-02 60000 0-0 COUNT 10
```

它可以把满足 Idle 时间条件的 Pending 消息转移给另一个 Consumer。

但需要强调：

XAUTOCLAIM 只解决消息所有权转移，不解决业务 Execution 所有权。

新 Worker 拿到消息后仍然必须检查 PostgreSQL。

如果 Execution 已经完成，应直接进入幂等处理流程。

如果旧 Worker 的 Lease 仍有效，不能直接启动第二次执行。

## 11. 消费幂等

消费者应针对重复消息实现幂等。

可使用数据库表：

```sql
CREATE TABLE consumed_events (
    id BIGSERIAL PRIMARY KEY,
    consumer_name VARCHAR(128) NOT NULL,
    event_id UUID NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_consumed_event
        UNIQUE (consumer_name, event_id)
);
```

消费记录应与业务处理放在同一个数据库事务中。

如果业务处理失败，消费记录不能提前提交。

但对于耗时 Agent 执行，不应将整个 Graph 生命周期放进一个数据库事务。

应使用独立的业务状态机和 Claim 机制来实现幂等。

## 12. Stream 保留与清理

不能随意使用 XTRIM 删除历史消息。

尤其要避免删除仍然需要恢复的 Pending 消息。

建议：

- 设置合理保留窗口；
- 监控 Stream 长度；
- 监控 PEL 数量；
- 定期评估消息保留策略；
- 备份关键数据；
- 验证 Redis 故障恢复流程。

Redis 应启用合适的持久化和高可用配置。

AOF、RDB、复制和故障切换需要根据数据丢失容忍度制定策略。

Redis 不应成为业务状态的唯一存储。

## 13. 优先级问题

Redis Stream 没有原生任务优先级调度语义。

第一版建议使用单 Stream。

优先级由 Scheduler 在数据库侧决策。

如果后续拆分高低优先级 Stream，需要额外解决：

- 多 Stream 消费公平性；
- 饥饿问题；
- 配额；
- 消费顺序；
- 故障恢复。

不能简单地认为 Stream 名称不同就能获得完整的优先级调度能力。

## 14. 测试设计

- Consumer Group 正确创建。
- Worker 能够读取消息。
- 正常处理后 ACK。
- 数据库提交失败时不 ACK。
- Worker 崩溃后消息保留在 PEL。
- XAUTOCLAIM 后仍执行业务 Claim 检查。
- 重复 event_id 不重复执行。
- 非法消息进入错误处理流程。
- Stream 清理不影响 Pending 恢复。

## 15. 验收标准

- 使用 Consumer Group。
- 消息处理采用至少一次投递的思路。
- 数据库提交后才 ACK。
- 消费者具备幂等能力。
- Pending 恢复不会绕过 Worker Lease。
- Redis 消息不替代 PostgreSQL 业务状态。

## 16. 本节总结

Redis Streams 是消息传递基础设施，不是 Agent 业务状态机。

可靠消费依赖 ACK、Pending Recovery、数据库 Claim、Fencing Token 和消费幂等共同实现。
