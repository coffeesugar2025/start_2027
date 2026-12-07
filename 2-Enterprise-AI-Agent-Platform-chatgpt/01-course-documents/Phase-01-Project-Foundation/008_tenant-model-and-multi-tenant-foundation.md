# 008｜Tenant 数据模型与多租户基础

## 1. 学习目标

建立平台的租户根实体，并理解多租户隔离不只是给表加一个 `tenant_id`。租户上下文必须来自可信身份系统，查询、缓存、对象存储和异步消息都要遵循租户边界。

## 2. Tenant 表设计

建议字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| name | VARCHAR(200) | 展示名称 |
| slug | VARCHAR(100) | 唯一短标识 |
| is_active | BOOLEAN | 是否启用 |
| created_at | TIMESTAMPTZ | 创建时间 |
| updated_at | TIMESTAMPTZ | 更新时间 |

PostgreSQL DDL：

```sql
CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_tenants_slug UNIQUE (slug),
    CONSTRAINT ck_tenants_slug_format
        CHECK (slug ~ '^[a-z0-9-]+$')
);
```

`gen_random_uuid()` 在现代 PostgreSQL 中可用。数据库迁移应在目标 PostgreSQL 版本上实际执行验证。

## 3. SQLAlchemy ORM

文件：`app/database/models/tenant.py`

```python
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
```

模型约束应与 DDL / Alembic Migration 保持一致。复杂 CHECK 约束可在 `__table_args__` 中声明，避免只存在于手写 SQL 中。

## 4. 租户上下文的可信来源

不要把客户端传来的 `X-Tenant-ID` 直接当作已授权租户。生产环境应由认证授权层验证用户身份及其租户成员关系，再生成可信的 `IdentityContext`。

HTTP Header 可以作为请求选择租户的提示，但必须经过服务端授权检查。

## 5. 租户隔离策略

- 所有租户拥有的数据行都要明确归属。
- Repository 查询应强制携带 tenant scope。
- 唯一约束通常要考虑是否需要包含 `tenant_id`。
- Redis Key、缓存、对象存储路径、向量索引也要有租户隔离设计。
- 后台任务消息应携带 tenant_id，但消费者仍需验证数据库记录归属。
- 管理员跨租户访问必须是显式授权行为并留下审计记录。

## 6. 软删除与停用

`is_active=false` 表示租户停用，不等于删除所有租户数据。停用时需要定义：是否允许登录、是否允许新任务、已有任务是否继续、数据保留多久。

不要把停用租户的历史记录直接级联删除。

## 7. 验收标准

- [ ] Tenant 主键使用 UUID。
- [ ] slug 唯一且格式受约束。
- [ ] 时间字段使用带时区时间类型。
- [ ] 租户身份来源经过服务端验证。
- [ ] Repository 设计能防止无意跨租户查询。
- [ ] 明确租户停用与数据删除的区别。

## 8. 下一节

下一节定义 Pydantic Request/Response Schema，让 API 边界的数据契约独立于 ORM。
