# 015｜Docker 化、项目文档与基础验收

## 1. 学习目标

完成 Phase 1 的工程收尾：提供可构建的应用镜像、清晰的本地启动流程、数据库迁移步骤、测试命令和故障排查说明。

本节完成的是基础工程底座，不代表企业级 Agent 平台已经具备生产部署能力；Kubernetes、HA、Secrets、CI/CD 和安全加固会在后续 Phase 处理。

## 2. Dockerfile 示例

文件：`Dockerfile`

```dockerfile
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

这是教学起点。生产镜像还应考虑非 root 用户、依赖安装缓存、镜像扫描、构建阶段分离、健康检查和镜像 digest 固定。需在真实构建环境验证 `uv sync` 的安装布局与启动命令。

## 3. 本地启动流程

建议 README 提供明确步骤：

```bash
# 1. 安装依赖
uv sync

# 2. 准备环境变量
cp .env.example .env

# 3. 启动基础设施
docker compose -f deploy/docker-compose.yml up -d

# 4. 执行数据库迁移
uv run alembic upgrade head

# 5. 启动 API
uv run uvicorn app.main:app --reload

# 6. 执行测试与静态检查
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

实际执行前应确认 `.env` 中数据库地址与 Compose 端口映射一致。

## 4. README 最低内容

根目录 `README.md` 至少包括：

- 项目目标与业务场景。
- 技术栈及版本基线。
- 架构图和模块职责。
- 环境要求与安装步骤。
- 环境变量说明。
- 启动、迁移、测试命令。
- 目录结构。
- 开发规范。
- 已实现功能与未实现功能。
- 安全提示和问题排查。

README 必须如实区分“计划实现”“示例实现”“已运行验证”，不能把路线图写成已完成能力。

## 5. Phase 1 验收清单

### 工程环境

- [ ] Python 3.12 可用。
- [ ] `uv.lock` 已提交。
- [ ] 全新环境可执行 `uv sync --locked`。

### 基础设施

- [ ] PostgreSQL 与 Redis 可通过 Compose 启动。
- [ ] 健康检查正常。
- [ ] 数据卷行为已验证。

### 应用基础

- [ ] FastAPI 应用可启动。
- [ ] Settings 类型校验正常。
- [ ] 日志初始化正常。
- [ ] SQLAlchemy Async Engine / Session 生命周期明确。

### 数据库

- [ ] Tenant ORM 与 DDL 一致。
- [ ] Alembic 初始迁移可执行。
- [ ] 数据库约束和索引已审查。

### 质量与文档

- [ ] pytest 可运行。
- [ ] Ruff 检查可运行。
- [ ] README 启动说明经过实际操作验证。
- [ ] `.env` 和密钥不会进入版本控制。

## 6. Phase 1 的边界

Phase 1 只交付可持续开发的基础设施。它还没有实现 Agent Registry、Task Scheduler、Worker、Runtime、Tool Platform 或 RAG。不要为了让首页看起来功能丰富而提前引入未设计完成的业务代码。

## 7. Phase 1 总结

完成 Phase 1 后，项目应拥有：

- 可复现的 Python 工程环境。
- 清晰的目录与依赖边界。
- 类型化配置和基础日志。
- PostgreSQL、Redis 本地环境。
- SQLAlchemy Async 数据访问基础。
- Tenant 数据模型。
- Pydantic Schema、Repository、Service、FastAPI API。
- Alembic 迁移和 pytest 测试骨架。
- Docker 化起点与可操作 README。

## 8. 下一阶段

Phase 2 将在这套基础设施上构建 **Agent Registry + Runtime**，逐步实现 Agent Definition、Version、Task、Execution、Runtime Context、Execution Engine、State Manager、Scheduler 和 Audit Service。
