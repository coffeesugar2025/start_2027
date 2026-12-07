# 013｜Alembic 数据库迁移管理

## 1. 学习目标

使用 Alembic 对数据库 Schema 进行版本化管理。迁移脚本是数据库结构演进的历史记录，必须审查、测试并纳入版本控制。

## 2. 初始化

```bash
uv run alembic init -t async migrations
```

在 `migrations/env.py` 中导入 Base 和所有 ORM 模型，并设置：

```python
from app.database.base import Base
from app.database.models.tenant import Tenant

target_metadata = Base.metadata
```

确保模型模块被导入，否则 Alembic 自动生成时可能看不到对应表。

## 3. 配置数据库 URL

可以从 Settings 获取数据库 URL，但不要把生产凭据硬编码到 `alembic.ini` 并提交到 Git。迁移环境应与应用配置保持一致。

异步模板通常通过 async engine 执行迁移；具体 `env.py` 内容以 Alembic 当前模板为准，不要把旧版同步配置直接复制进异步项目。

## 4. 生成迁移

```bash
uv run alembic revision --autogenerate -m "create tenants table"
uv run alembic upgrade head
uv run alembic current
uv run alembic history
```

自动生成只是候选脚本，不是最终正确答案。必须检查：

- 是否漏掉索引或约束。
- 是否误删字段或表。
- 默认值是 Python 默认还是数据库 Server Default。
- 字段类型、时区和可空性是否正确。
- 迁移是否支持已有数据。

## 5. 升级与回滚

`upgrade` 迁移到目标版本；`downgrade` 尝试回退。并非所有数据迁移都可逆，删除数据或不可逆转换必须谨慎设计。

生产环境建议采用 expand-and-contract：

1. 先添加向后兼容的新结构。
2. 发布兼容新旧结构的应用。
3. 回填数据。
4. 切换读写路径。
5. 确认安全后再删除旧结构。

## 6. 迁移执行策略

- 由受控发布步骤执行，不让每个应用 Worker 启动时同时跑迁移。
- 迁移前做好备份与回滚预案。
- 对大表索引、锁时间和数据回填评估影响。
- 在接近生产的 PostgreSQL 版本上测试。
- 迁移失败时先诊断数据库版本状态，不要盲目重复执行。

## 7. 验收标准

- [ ] Alembic 能识别 Tenant 模型。
- [ ] 初始迁移可在空数据库执行。
- [ ] `alembic current` 与预期版本一致。
- [ ] 迁移脚本已人工审查。
- [ ] 有明确的生产迁移与回滚策略。
- [ ] ORM 与数据库约束一致。

## 8. 下一节

下一节建立 pytest 测试体系，区分单元测试、数据库集成测试和 API 测试。
