# 079 Memory Lifecycle 与过期治理

## 1. 学习目标

本节建立 Memory 生命周期管理机制。

完成后应能够：

- 设计 Memory Lifecycle；
- 区分 TTL、Archive 和 Delete；
- 实现生命周期状态机；
- 设计过期清理任务；
- 处理用户删除请求；
- 设计多存储删除传播。

## 2. 生命周期状态

建议定义：

```text
ACTIVE
  |
  +----> ARCHIVED
  |
  +----> EXPIRED
  |
  +----> DELETED
```

含义：

- ACTIVE：正常参与检索；
- ARCHIVED：保留历史，默认不参与普通检索；
- EXPIRED：超过有效期，不再作为当前有效信息；
- DELETED：按照删除策略执行删除。

## 3. TTL 策略

不同 Memory Type 应采用不同生命周期。

| 类型 | 建议策略 |
|---|---|
| Temporary Task | 短期 TTL |
| Project Context | 项目生命周期 |
| User Preference | 长期保留，允许用户修改 |
| Episodic Memory | 按保留策略归档 |
| Generated Summary | 版本更新后重新评估 |

TTL 不是所有记忆的统一过期时间。

## 4. 数据模型

```python
from datetime import datetime
from enum import StrEnum


class MemoryStatus(StrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"
    EXPIRED = "EXPIRED"
    DELETED = "DELETED"


class MemoryLifecycleRecord:

    memory_id: str
    tenant_id: str
    owner_id: str

    status: MemoryStatus

    created_at: datetime
    updated_at: datetime

    expires_at: datetime | None
    archived_at: datetime | None
    deleted_at: datetime | None
```

正式项目应使用 SQLAlchemy ORM，并增加 version、deletion_reason 和 retention_policy_id。

## 5. 数据库索引

```sql
CREATE INDEX ix_memory_active_expires_at
ON memory_records (expires_at)
WHERE status = 'ACTIVE'
  AND expires_at IS NOT NULL;
```

该索引用于提高到期记录扫描效率。

## 6. 生命周期服务

```python
class MemoryLifecycleService:

    def __init__(
        self,
        repository,
        audit_service,
    ):
        self.repository = repository
        self.audit_service = audit_service

    async def archive(
        self,
        memory_id,
        *,
        tenant_id,
        owner_id,
        actor,
    ):

        memory = await self.repository.get(
            memory_id=memory_id,
            tenant_id=tenant_id,
            owner_id=owner_id,
        )

        if memory is None:
            raise ValueError("memory_not_found")

        if memory.status != "ACTIVE":
            raise ValueError("invalid_memory_state")

        await self.repository.archive(
            memory_id=memory_id,
            expected_version=memory.version,
        )

        await self.audit_service.record(
            action="MEMORY_ARCHIVED",
            actor=actor,
            resource_id=memory_id,
        )
```

生产实现必须处理状态竞争和审计一致性。

## 7. 过期清理任务

```text
Expiration Scheduler
        |
        v
Find Expired Records
        |
        v
Claim Batch
        |
        v
Recheck Eligibility
        |
        v
Mark EXPIRED
        |
        v
Write Audit Event
```

不要在每次用户查询时扫描所有记忆并执行清理。

应采用独立 Worker 和批量处理。

## 8. 删除传播

删除需要覆盖：

1. PostgreSQL 主表；
2. Vector Database；
3. Search Index；
4. Cache；
5. 派生摘要；
6. 其他复制数据。

只删除主表不代表整个系统已经完成删除。

建议建立删除任务表，记录各存储清理状态。

## 9. 用户控制能力

建议支持：

- 查看自己的记忆；
- 删除指定记忆；
- 修改错误记忆；
- 关闭某类记忆写入；
- 查看记忆来源；
- 请求清除相关派生摘要。

所有操作必须进行身份验证和 Owner 校验。

## 10. 测试设计

- 未过期记忆保持 ACTIVE；
- 到期记忆转为 EXPIRED；
- ARCHIVED 默认不参与检索；
- 用户只能删除有权访问的记忆；
- 重复删除请求幂等；
- 向量删除失败可以重试；
- 并发清理不会覆盖其他状态；
- 删除操作可以追踪；
- 删除传播失败产生告警。

## 11. 验收标准

- 生命周期状态明确；
- TTL 可配置；
- 清理任务具备并发安全；
- 删除传播覆盖所有存储；
- 用户具备必要控制能力。
