# 011｜Service Layer 与业务逻辑组织

## 1. 学习目标

本节建立 Application Service，用于组织一个完整业务用例。Service 负责协调领域规则、Repository 和外部端口，并明确事务边界。

## 2. Application Service 的职责

例如“创建租户”用例：

1. 接收已验证的输入。
2. 检查业务规则，例如 slug 是否可用。
3. 构造 Tenant 实体。
4. 调用 Repository 持久化。
5. 创建必要的审计事件。
6. 提交事务。
7. 返回结果 DTO。

Service 不应直接依赖 FastAPI Request，也不应把 HTTP 状态码当作领域结果。

## 3. 示例实现

文件：`app/tenants/service.py`

```python
from sqlalchemy.exc import IntegrityError

from app.database.models.tenant import Tenant
from app.tenants.repository import TenantRepository
from app.tenants.schemas import TenantCreate


class TenantSlugAlreadyExists(Exception):
    pass


class TenantService:
    def __init__(self, repository: TenantRepository) -> None:
        self.repository = repository

    async def create(self, data: TenantCreate) -> Tenant:
        existing = await self.repository.get_by_slug(data.slug)
        if existing is not None:
            raise TenantSlugAlreadyExists(data.slug)

        tenant = Tenant(name=data.name, slug=data.slug)
        try:
            await self.repository.add(tenant)
        except IntegrityError as exc:
            # 并发请求仍可能同时通过前置查询，唯一约束才是最终保障。
            raise TenantSlugAlreadyExists(data.slug) from exc

        return tenant
```

注意：上面的异常转换需要由事务层处理回滚；捕获 IntegrityError 后，当前 Session 事务可能已处于失败状态，不能继续在同一事务里执行普通查询。真实实现应由事务边界统一 rollback，再映射错误。

## 4. 事务由谁控制

推荐两种清晰模式，选择一种并全项目保持一致：

- **Service-owned Unit of Work**：Service 使用注入的 Unit of Work 控制事务。
- **Request/Application boundary**：外层依赖或用例执行器开启事务，Service 只执行操作。

不要 Repository、Service、Router 三层都各自 commit。

## 5. 领域异常与 HTTP 异常分离

领域层定义 `TenantSlugAlreadyExists`；API 层把它映射为 HTTP 409。这样同一个用例未来可被 REST API、消息消费者或 CLI 调用。

## 6. 外部副作用

如果用例同时写数据库并调用外部服务，不要假设二者处于同一事务。对于可靠事件发布，后续使用 Transactional Outbox；对于外部副作用，使用幂等键、状态机和结果核查。

## 7. 验收标准

- [ ] Service 表达一个完整用例。
- [ ] Service 不依赖 FastAPI Request/Response。
- [ ] 领域异常与 HTTP 状态码分离。
- [ ] 事务控制只有一个清晰边界。
- [ ] 并发唯一性由数据库约束兜底。
- [ ] 外部副作用不伪装成数据库原子事务。

## 8. 下一节

下一节通过 FastAPI Router、Dependency 和统一异常处理，将应用服务暴露为 HTTP API。
