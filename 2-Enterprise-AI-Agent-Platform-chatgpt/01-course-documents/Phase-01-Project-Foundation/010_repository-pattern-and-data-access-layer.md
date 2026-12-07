# 010｜Repository Pattern 与数据访问层

## 1. 学习目标

理解 Repository 的价值和边界：封装持久化查询，让应用服务依赖稳定的数据访问契约，而不是到处拼接 SQLAlchemy 查询。

Repository 不应变成承载所有业务规则的“万能类”。

## 2. 接口与实现

文件：`app/tenants/repository.py`

```python
from typing import Protocol
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.tenant import Tenant


class TenantRepository(Protocol):
    async def get_by_id(self, tenant_id: uuid.UUID) -> Tenant | None: ...
    async def get_by_slug(self, slug: str) -> Tenant | None: ...
    async def add(self, tenant: Tenant) -> None: ...


class SqlAlchemyTenantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, tenant_id: uuid.UUID) -> Tenant | None:
        result = await self.session.execute(
            select(Tenant).where(Tenant.id == tenant_id)
        )
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Tenant | None:
        result = await self.session.execute(
            select(Tenant).where(Tenant.slug == slug)
        )
        return result.scalar_one_or_none()

    async def add(self, tenant: Tenant) -> None:
        self.session.add(tenant)
        await self.session.flush()
```

示例展示基础接口。实际多租户 Repository 应把授权后的 tenant scope 纳入查询契约，不能因为示例简化就允许任意跨租户读取。

## 3. Repository 的职责

适合放在 Repository：

- 按主键或业务键查询。
- 按明确过滤条件分页。
- 创建、更新、删除持久化实体。
- 执行需要封装的复杂 SQL。
- 返回 ORM 实体或专门定义的持久化结果。

不适合放在 Repository：

- 调用 LLM。
- 决定是否允许某个用户执行修复。
- 编排多个业务服务。
- 发送邮件或调用外部 API。
- 自行提交跨多个 Repository 的业务事务。

## 4. flush 与 commit

`add()` 后可 `flush()`，让数据库执行 INSERT 并检查约束；事务提交由 Application Service 控制。

这样多个 Repository 操作可以处于同一个事务中：

```python
async with session.begin():
    await tenant_repo.add(tenant)
    await audit_repo.add(event)
```

## 5. 分页与查询边界

生产查询需要明确：

- 排序字段及稳定的次级排序。
- 页大小上限。
- 租户过滤条件。
- 是否需要游标分页。
- 是否允许返回软删除数据。

避免无上限 `SELECT *`，也不要在 Repository 中隐式加载庞大关系图。

## 6. 测试策略

单元测试可以使用 Fake Repository 测应用服务规则；Repository 集成测试应使用真实 PostgreSQL，验证 SQL、约束、事务和并发语义。SQLite 不完全等价于 PostgreSQL，尤其在 UUID、JSONB、锁和部分索引方面。

## 7. 验收标准

- [ ] Repository 接口表达业务查询意图。
- [ ] SQLAlchemy 细节集中在实现层。
- [ ] Repository 不擅自 commit。
- [ ] 查询有分页、排序和租户过滤策略。
- [ ] 复杂数据库行为使用 PostgreSQL 集成测试验证。

## 8. 下一节

下一节在 Repository 之上建立 Application Service，定义业务用例和事务边界。
