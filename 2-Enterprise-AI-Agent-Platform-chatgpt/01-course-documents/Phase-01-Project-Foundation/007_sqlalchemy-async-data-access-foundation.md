# 007｜SQLAlchemy 2.x Async 数据访问基础

## 1. 学习目标

掌握 SQLAlchemy 2.x 异步数据访问的基础对象：`AsyncEngine`、`async_sessionmaker` 和 `AsyncSession`。明确 Session 的生命周期与事务边界，避免跨请求共享 Session。

## 2. 数据访问组件

- **Engine**：管理数据库连接池。
- **Session**：一个工作单元，维护 ORM 状态并执行事务操作。
- **sessionmaker**：创建 Session 的工厂。
- **Declarative Base**：ORM 模型的声明基础。
- **Transaction**：一组需要原子提交或回滚的数据库操作。

Engine 通常是应用级共享资源；Session 通常按请求或用例创建，不应作为全局共享对象。

## 3. Base 与 Engine

文件：`app/database/base.py`

```python
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
```

文件：`app/database/session.py`

```python
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url.get_secret_value(),
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
```

实际项目可将 Engine 创建延后到应用 lifespan，便于测试替换和资源关闭。本节代码用于说明核心配置。

## 4. Session Dependency

```python
from collections.abc import AsyncIterator

from app.database.session import AsyncSessionLocal


async def get_session() -> AsyncIterator:
    async with AsyncSessionLocal() as session:
        yield session
```

FastAPI Router 可以通过 `Depends(get_session)` 获取 Session。不要在一个请求中随意创建多个互不相关的 Session，否则业务事务可能被拆开。

## 5. 事务边界

```python
async with AsyncSessionLocal() as session:
    async with session.begin():
        # 在这里执行属于同一事务的数据库写操作
        ...
```

- 成功退出 `begin()`：提交事务。
- 发生异常：回滚事务。
- Repository 通常执行 `add()`、`execute()`、`flush()`，不擅自提交整个用例事务。
- Application Service 决定一个业务用例何时提交。

`flush()` 会把变更发送给数据库并获取数据库生成值，但不会提交事务。

## 6. Async ORM 注意事项

- 避免在异步代码中触发不可控的隐式 IO。
- 查询需要的关系时显式使用 eager loading。
- 不要把 AsyncSession 传给后台任务或另一个并发 asyncio Task 共享。
- 一个 AsyncSession 不应被多个并发协程同时操作。
- 长时间模型调用期间不要一直持有数据库事务。

## 7. 关闭 Engine

```python
await engine.dispose()
```

应用关闭时释放连接池。后续会把它纳入 FastAPI lifespan。

## 8. 验收标准

- [ ] 能解释 Engine 与 Session 的区别。
- [ ] 每个用例/请求使用独立 Session。
- [ ] 事务提交和回滚行为明确。
- [ ] Repository 不擅自 commit。
- [ ] 应用关闭时释放 Engine。
- [ ] 不跨并发协程共享 AsyncSession。

## 9. 下一节

下一节建立 Tenant ORM 模型，加入 UUID、唯一约束、检查约束和时间戳字段。
