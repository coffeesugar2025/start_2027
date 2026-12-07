# 012｜FastAPI API 基础与依赖注入

## 1. 学习目标

将 HTTP 层作为系统入口，完成请求校验、依赖注入、应用服务调用和响应序列化。Router 不应承担复杂领域逻辑。

## 2. Router 示例

文件：`app/tenants/router.py`

```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.tenants.repository import SqlAlchemyTenantRepository
from app.tenants.schemas import TenantCreate, TenantRead
from app.tenants.service import TenantService, TenantSlugAlreadyExists

router = APIRouter(prefix="/tenants", tags=["tenants"])


def get_tenant_service(
    session: AsyncSession = Depends(get_session),
) -> TenantService:
    repository = SqlAlchemyTenantRepository(session)
    return TenantService(repository)


@router.post(
    "",
    response_model=TenantRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_tenant(
    payload: TenantCreate,
    service: TenantService = Depends(get_tenant_service),
):
    try:
        tenant = await service.create(payload)
        return TenantRead.model_validate(tenant)
    except TenantSlugAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tenant slug already exists",
        ) from exc
```

此处为教学骨架。事务应在明确的外层 Unit of Work 或请求事务依赖中处理；不要让示例中的简单依赖结构掩盖事务管理问题。

## 3. 应用入口

文件：`app/main.py`

```python
from fastapi import FastAPI

from app.tenants.router import router as tenants_router


def create_app() -> FastAPI:
    app = FastAPI(title="Enterprise Agent Platform")
    app.include_router(tenants_router, prefix="/api/v1")
    return app


app = create_app()
```

后续会将 lifespan、配置、数据库和 Redis 资源装配到应用入口。

## 4. 依赖注入原则

- 通过 `Depends` 提供 Session、Service、Identity 等依赖。
- 依赖函数负责组装，不应偷偷执行复杂业务流程。
- 测试可通过 `app.dependency_overrides` 替换依赖。
- 不要把全局可变 Session 或用户身份保存在模块变量中。

## 5. API 设计注意事项

- 使用明确的 Request/Response Schema。
- 为创建、查询、更新、取消等动作定义清晰语义。
- 对分页设置上限。
- 错误码稳定，不暴露内部堆栈。
- 认证与授权要分开：认证确认主体是谁，授权确认能否执行操作。
- 用户提供的 tenant ID 必须经过成员关系和策略验证。

## 6. 长任务 API 的边界

Agent 任务可能运行数秒到数小时。API 应创建 Task 并返回任务标识，执行交给 Scheduler/Worker。不要让 HTTP 请求一直等待 Agent 完成。

典型接口：

```text
POST /api/v1/tasks
GET  /api/v1/tasks/{task_id}
POST /api/v1/tasks/{task_id}/cancel
```

任务状态和结果通过查询、Webhook 或后续 Streaming API 获取。

## 7. 验收标准

- [ ] Router 只负责协议适配和调用 Service。
- [ ] Request/Response Schema 明确。
- [ ] Service 可脱离 HTTP 单独测试。
- [ ] Session 通过依赖注入获取。
- [ ] 错误映射稳定且不泄漏内部信息。
- [ ] 长时间 Agent 执行不会阻塞 API 请求生命周期。

## 8. 下一节

下一节使用 Alembic 管理数据库 Schema 变化，让 ORM 模型和实际数据库保持可追踪的一致性。
