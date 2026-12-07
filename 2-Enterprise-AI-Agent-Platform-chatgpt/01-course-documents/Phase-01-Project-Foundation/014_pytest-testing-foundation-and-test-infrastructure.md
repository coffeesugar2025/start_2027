# 014｜pytest 测试体系与测试基础设施

## 1. 学习目标

建立可持续扩展的测试结构。企业级 Agent 平台需要同时测试纯业务逻辑、数据库语义、API 契约和跨模块流程，不能只靠 Mock 让所有测试“绿色”。

## 2. 测试分层

| 类型 | 目标 | 依赖 |
|---|---|---|
| Unit | 纯函数、领域规则、Service 分支 | Fake/Mock |
| Integration | SQL、事务、Redis、外部适配器 | 真实测试服务 |
| API | HTTP Schema、状态码、依赖装配 | ASGI Test Client |
| E2E | 完整业务流程 | 多个真实组件或受控测试替身 |

测试数量不等于质量。关键并发、锁、约束和事务语义必须用目标数据库验证。

## 3. 建议目录

```text
tests/
├── conftest.py
├── unit/
│   ├── tenants/
│   └── core/
├── integration/
│   ├── database/
│   └── api/
├── e2e/
└── fakes/
```

随着 Phase 增加，再按模块扩展，例如 `tests/unit/runtime/`、`tests/integration/scheduler/`。

## 4. pytest 基础配置

`pyproject.toml`：

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
addopts = "-ra"
```

## 5. 单元测试示例

```python
import pytest

from app.tenants.schemas import TenantCreate


def test_tenant_create_rejects_invalid_slug():
    with pytest.raises(ValueError):
        TenantCreate(name="Example", slug="Bad Slug")
```

单元测试应快速、稳定，不依赖真实网络。测试的应是可观察行为，而不是私有实现细节。

## 6. 异步测试与 API 测试

FastAPI 异步 API 测试通常使用 HTTPX `ASGITransport`，并在 fixture 中创建应用、覆盖依赖。数据库集成测试使用独立测试数据库，并确保每个测试的数据隔离。

不要把生产数据库 URL 作为测试默认值。测试启动时应检查环境，避免误连生产数据库。

## 7. 数据库测试策略

- PostgreSQL 负责验证真实 SQL、约束、JSONB、锁与并发。
- 测试数据库最好按测试运行隔离，或使用事务回滚策略。
- 并发测试必须使用独立 Session/连接。
- 测试结束清理数据。
- 迁移测试应验证从空库升级到 head。

SQLite 可以用于部分快速测试，但不能替代 PostgreSQL 集成测试。

## 8. Fake 与 Mock 的选择

- **Fake**：有简单真实行为的替代实现，例如内存 Repository。
- **Mock**：验证某个协作者是否按预期被调用。
- **Stub**：返回预设结果。

不要 Mock 被测对象本身，也不要用 Mock 替代需要验证的数据库约束。

## 9. 验收标准

- [ ] Unit、Integration、API、E2E 目录清晰。
- [ ] 异步测试可运行。
- [ ] 测试不会误连生产数据库。
- [ ] PostgreSQL 集成测试可独立启动和清理。
- [ ] 关键业务规则有正向和负向测试。
- [ ] CI 能运行统一测试命令。

## 10. 下一节

下一节把基础服务容器化，补齐 README、启动说明和 Phase 1 验收，形成后续阶段可复用的工程底座。
