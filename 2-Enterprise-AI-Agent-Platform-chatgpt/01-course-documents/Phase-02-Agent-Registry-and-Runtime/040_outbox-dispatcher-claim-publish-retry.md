
# 040 Outbox Dispatcher：领取、投递与重试

## 1. 学习目标

本节实现 Outbox Dispatcher 的整体工作流程。

完成后应能够：

- 设计 Dispatcher 生命周期；
- 原子领取 OutboxEvent；
- 使用 JobPublisher 发布消息；
- 更新 Outbox 状态；
- 实现指数退避与随机抖动；
- 恢复过期 Lease；
- 处理 Redis 成功但数据库更新失败的情况。

## 2. Dispatcher 职责

Dispatcher 只负责可靠发布事件。

它不执行 Agent Graph，也不负责创建 Task。

工作流程：

```text
Polling Loop
    |
Claim Batch
    |
Commit Claim Transaction
    |
Build JobMessage
    |
Redis XADD
    |
Mark Published
    |
Next Batch
```

注意：Claim 数据库事务必须在 Redis 网络调用之前提交。

## 3. 配置对象

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class DispatcherConfig:
    batch_size: int = 50
    poll_interval_seconds: float = 1.0

    lease_seconds: int = 30

    max_attempts: int = 10

    retry_base_seconds: float = 2.0
    retry_max_seconds: float = 300.0
    retry_jitter_seconds: float = 1.0
```

这些参数应来自环境配置。

生产环境应通过配置校验限制：

- batch_size 的最大值；
- lease_seconds 的合理范围；
- max_attempts；
- retry_max；
- poll_interval。

不能允许不可信用户直接控制 Dispatcher 的资源配置。

## 4. JobPublisher

抽象 Redis 发布能力：

```python
from typing import Protocol


class JobPublisher(Protocol):

    async def publish(
        self,
        message: JobMessage,
    ) -> str:
        ...
```

返回值可以是 Redis Stream Message ID。

Dispatcher 不应该依赖具体 Redis Client 的实现细节。

Redis Adapter 负责将 JobMessage 转换成 Redis Stream 字段。

## 5. 事件到消息的转换

不要将 Outbox ORM 对象直接传给 Redis。

建议定义独立转换函数：

```python
def build_job_message(event) -> JobMessage:
    return JobMessage(
        event_id=str(event.id),
        event_type=event.event_type,
        schema_version=event.schema_version,
        tenant_id=str(event.tenant_id),
        task_id=str(event.payload["task_id"]),
        execution_id=str(event.execution_id),
        correlation_id=str(
            event.payload["correlation_id"]
        ),
        occurred_at=event.created_at,
        payload=event.payload,
    )
```

上面是示意实现。

正式版本应根据事件类型使用注册表，而不是假设所有事件都有相同 payload 字段。

例如：

```text
agent.execution.requested
agent.execution.retry_requested
agent.execution.resume_requested
```

每种事件都应有独立 Schema 和验证器。

未知事件类型必须进入错误处理流程，不能随意发布。

## 6. Claim 事务

Dispatcher 应调用 OutboxRepository.claim_batch()。

```python
async def claim_batch(
    session_factory,
    repository,
    dispatcher_id: str,
    config: DispatcherConfig,
):
    async with session_factory() as session:
        async with session.begin():
            events = await repository.claim_batch(
                session=session,
                dispatcher_id=dispatcher_id,
                batch_size=config.batch_size,
                lease_seconds=config.lease_seconds,
            )

            return events
```

事务提交之后才能返回给发布逻辑。

不要在 `session.begin()` 里面调用 Redis。

## 7. 发布与状态更新

```python
async def dispatch_one(
    event,
    publisher,
    repository,
    session_factory,
    dispatcher_id: str,
):
    message = build_job_message(event)

    await publisher.publish(message)

    async with session_factory() as session:
        async with session.begin():
            updated = await repository.mark_published(
                session=session,
                event_id=event.id,
                dispatcher_id=dispatcher_id,
                generation=event.claim_generation,
            )

            if not updated:
                raise RuntimeError(
                    "Outbox claim ownership lost"
                )
```

这里的关键是 claim_generation。

即使旧 Dispatcher 恢复，也不能更新已经被新 Dispatcher 重新领取的事件。

## 8. 发布失败与指数退避

建议：

\[
delay = \min(maxDelay,\ base \times 2^{attempt-1}) + jitter
\]

示意：

```python
import random


def calculate_retry_delay(
    attempt: int,
    base_seconds: float,
    max_seconds: float,
    jitter_seconds: float,
) -> float:

    exponential = min(
        max_seconds,
        base_seconds * (2 ** max(0, attempt - 1))
    )

    jitter = random.uniform(
        0,
        jitter_seconds
    )

    return exponential + jitter
```

生产环境还需要考虑：

- attempt 是否已经超过最大值；
- 当前 Lease 是否仍有效；
- 错误是否可重试；
- 是否已经超过事件 Deadline；
- Dispatcher 是否即将关闭。

重试时间应保存到 available_at。

不要只依赖 asyncio.sleep 保存延迟状态。

## 9. Retry 状态更新

示意：

```python
async def handle_publish_failure(
    event,
    error,
    repository,
    session_factory,
    dispatcher_id,
    config,
):
    if event.attempts >= config.max_attempts:
        status = "FAILED"
        available_at = None
    else:
        delay = calculate_retry_delay(
            attempt=event.attempts,
            base_seconds=config.retry_base_seconds,
            max_seconds=config.retry_max_seconds,
            jitter_seconds=config.retry_jitter_seconds,
        )

        status = "PENDING"
        available_at = calculate_available_at(delay)

    async with session_factory() as session:
        async with session.begin():
            await repository.record_failure(
                session=session,
                event_id=event.id,
                dispatcher_id=dispatcher_id,
                generation=event.claim_generation,
                status=status,
                available_at=available_at,
                error=str(error),
            )
```

`calculate_available_at()` 应返回带时区的 UTC datetime。

错误消息必须截断、脱敏，不能把密钥和敏感请求内容写入 last_error。

## 10. 过期 PROCESSING 事件

Dispatcher 可能在领取事件后崩溃。

此时：

```text
status = PROCESSING
locked_until < NOW()
```

事件需要重新领取。

可以设计独立回收任务，也可以将过期 PROCESSING 记录纳入 Claim SQL。

关键是：

- 旧 locked_by 失效；
- claim_generation 递增；
- 新 Dispatcher 获得新的领取权；
- 旧 Dispatcher 不能覆盖新状态。

Outbox Dispatcher Lease 和 Worker Execution Lease 必须分别管理。

## 11. 主循环

```python
import asyncio


class OutboxDispatcher:

    def __init__(
        self,
        config,
        repository,
        publisher,
        session_factory,
        dispatcher_id,
    ):
        self.config = config
        self.repository = repository
        self.publisher = publisher
        self.session_factory = session_factory
        self.dispatcher_id = dispatcher_id

        self._stop_event = asyncio.Event()

    async def stop(self):
        self._stop_event.set()

    async def run(self):
        while not self._stop_event.is_set():

            events = await claim_batch(
                self.session_factory,
                self.repository,
                self.dispatcher_id,
                self.config,
            )

            if not events:
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.config.poll_interval_seconds,
                    )
                except TimeoutError:
                    pass

                continue

            for event in events:
                if self._stop_event.is_set():
                    break

                await self._dispatch(event)
```

这段代码展示生命周期结构。

完整实现还需要：

- `_dispatch()`；
- 发布失败分类；
- 过期 Lease 恢复；
- 单事件异常隔离；
- 指标采集；
- 任务取消处理；
- 关闭时释放未处理事件。

不能把示意代码直接当作生产实现。

## 12. 并发发布

可以使用 Semaphore 限制并发：

```python
import asyncio


async def dispatch_batch(
    events,
    dispatcher,
    concurrency: int = 10,
):
    semaphore = asyncio.Semaphore(concurrency)

    async def run_one(event):
        async with semaphore:
            await dispatcher._dispatch(event)

    await asyncio.gather(
        *(run_one(event) for event in events),
        return_exceptions=True,
    )
```

使用 `return_exceptions=True` 后，必须检查每个结果。

不能因为 gather 没有直接抛出异常，就认为所有事件都发布成功。

并发度需要与 Redis 连接池、网络能力和数据库连接池容量匹配。

## 13. 监控指标

建议至少采集：

| 指标 | 说明 |
|---|---|
| outbox_pending_total | 待发布数量 |
| outbox_processing_total | 正在处理数量 |
| outbox_published_total | 已发布数量 |
| outbox_failed_total | 失败数量 |
| outbox_publish_duration | 发布耗时 |
| outbox_publish_failure_total | 发布失败次数 |
| outbox_oldest_pending_age | 最老待发布事件年龄 |
| outbox_lease_expired_total | Lease 过期次数 |
| outbox_claim_conflict_total | 领取所有权冲突次数 |

尤其需要关注 oldest_pending_age。

即使 Dispatcher 仍然存活，如果最老事件等待时间持续增长，也意味着系统可能存在积压。

## 14. 故障场景

### 场景 A：Redis 不可用

处理：

- 发布失败；
- 记录错误；
- 根据退避策略重试；
- 超过限制进入 FAILED；
- 告警。

### 场景 B：Redis 发布成功，数据库更新失败

处理：

- 不假设发布失败；
- Outbox 可能再次被发布；
- 保留稳定 event_id；
- 消费端幂等；
- 通过 Execution Claim 防止重复执行。

### 场景 C：Dispatcher 崩溃

处理：

- PROCESSING Lease 过期；
- 新 Dispatcher 重新 Claim；
- claim_generation 递增；
- 旧 Dispatcher 失去更新权。

## 15. 测试设计

- 正常 Claim 和 Publish。
- Redis 失败进入重试。
- 达到最大次数进入 FAILED。
- Redis 成功但 DB 更新失败允许重复发布。
- 旧 Dispatcher 无法覆盖新 Dispatcher。
- 过期 Lease 能够重新领取。
- 并发发布受 Semaphore 限制。
- 优雅停止不丢失未完成事件。
- last_error 不包含敏感信息。

## 16. 验收标准

- Claim 与 Redis Publish 分离事务。
- 发布成功后才更新 PUBLISHED。
- 重试采用持久化 available_at。
- 使用 claim_generation 保护领取所有权。
- 支持过期 PROCESSING 恢复。
- 有完整监控指标。
- 故障不会造成静默丢失。

## 17. 本节总结

Outbox Dispatcher 是 PostgreSQL 与 Redis Streams 之间的可靠发布桥梁。

它必须具备原子领取、租约、发布确认、失败重试、重复投递处理和优雅关闭能力。
