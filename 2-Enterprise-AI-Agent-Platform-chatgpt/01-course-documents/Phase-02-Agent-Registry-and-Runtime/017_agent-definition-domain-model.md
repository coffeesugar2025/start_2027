# 017｜Agent Definition：Agent 定义模型

## 1. 学习目标

设计 Agent 的逻辑定义。Definition 描述一个 Agent 的稳定身份、所属租户、用途和生命周期，不直接承载每次运行的临时状态。

## 2. 字段设计

建议核心字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | UUID | 主键 |
| tenant_id | UUID | 所属租户 |
| key | VARCHAR | 租户内稳定标识 |
| name | VARCHAR | 展示名称 |
| description | TEXT | 用途说明 |
| category | VARCHAR | Agent 类型 |
| status | ENUM | DRAFT / ACTIVE / ARCHIVED |
| created_at | TIMESTAMPTZ | 创建时间 |
| updated_at | TIMESTAMPTZ | 更新时间 |

`key` 应作为机器可读标识，例如 `incident_supervisor`，不要用展示名称作为稳定引用。

## 3. ORM 示例

文件：`app/registry/models.py`

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AgentDefinition(Base):
    __tablename__ = "agent_definitions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="DRAFT"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False
    )
```

这是字段示例。生产模型应补齐 Tenant 外键、`UNIQUE(tenant_id, key)`、状态 CHECK 和必要索引。跨租户关联建议进一步使用组合外键，避免引用其他租户的版本。

## 4. Definition 与运行配置分离

Definition 不应直接包含：
- API Key 或密码；
- 活跃模型 Client；
- 当前 asyncio Task；
- 当前运行的 Graph State；
- 某个用户的对话历史；
- 某次 Attempt 的取消事件。

稳定能力声明可以放在 Definition 或其版本中，例如用途标签、输入输出契约、默认执行策略。具体模型参数和工具集合更适合进入 AgentVersion 快照。

## 5. 状态机

建议：
- DRAFT：允许编辑。
- ACTIVE：至少有一个可用发布版本，可被新任务引用。
- ARCHIVED：停止新任务引用，但历史 Task 仍可按固定版本审计或按策略重放。

状态转换应由 Service 控制，不能让客户端任意 PATCH `status`。

## 6. Repository 与业务规则

Repository 负责按 `(tenant_id, key)` 查询和持久化；Service 负责校验 key 唯一性、归档规则、发布前置条件。数据库唯一约束是并发情况下的最终保障。

## 7. 验收标准

- [ ] Definition 拥有稳定 ID 和机器标识 key。
- [ ] key 在租户范围内唯一。
- [ ] 状态转换由应用服务控制。
- [ ] Definition 不保存运行时对象或 Secret。
- [ ] 跨租户访问受到数据库与服务层双重保护。

## 8. 下一节

下一节设计不可变 AgentVersion 快照和发布生命周期。
