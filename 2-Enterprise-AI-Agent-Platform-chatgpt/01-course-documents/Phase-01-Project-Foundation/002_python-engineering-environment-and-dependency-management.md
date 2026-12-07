# 002｜Python 工程环境与依赖管理

## 1. 学习目标

建立团队成员和 CI 都能复现的 Python 开发环境。环境管理的目标不是“本机能运行”，而是让依赖解析、安装、测试和构建结果可追踪。

本项目以 Python 3.12 为基线，使用 `uv` 管理项目、虚拟环境和锁文件。

## 2. 初始化项目

```bash
mkdir enterprise-agent-platform
cd enterprise-agent-platform

uv init --python 3.12
uv python pin 3.12
uv add fastapi pydantic pydantic-settings
uv add sqlalchemy asyncpg alembic
uv add redis
uv add --dev pytest pytest-asyncio httpx ruff mypy
```

说明：

- `pyproject.toml` 描述项目元数据和依赖范围。
- `uv.lock` 固定解析后的依赖版本及来源信息。
- `.venv/` 是本地虚拟环境，不应提交到 Git。
- `uv sync --locked` 用于严格按锁文件安装，CI 中尤其重要。

安装 LangChain、LangGraph、MCP 等依赖时，应在相应阶段根据兼容矩阵添加，并执行测试验证，不要为了“预先装全”而引入大量未使用依赖。

## 3. 依赖分组

建议把运行依赖与开发依赖分开：

```toml
[project]
name = "enterprise-agent-platform"
version = "0.1.0"
requires-python = ">=3.12,<3.13"
dependencies = [
  "fastapi",
  "pydantic",
  "pydantic-settings",
  "sqlalchemy",
  "asyncpg",
  "alembic",
  "redis",
]

[dependency-groups]
dev = [
  "pytest",
  "pytest-asyncio",
  "httpx",
  "ruff",
  "mypy",
]
```

版本范围要结合项目策略确定。应用项目通常应提交锁文件，避免不同机器在不同日期解析出不同依赖组合。

## 4. 常用命令

```bash
uv sync
uv sync --locked
uv run python --version
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv lock
uv add package-name
uv remove package-name
```

开发时可使用 `uv run`，避免依赖开发者是否激活了虚拟环境。

## 5. 版本策略

建议记录以下信息：

| 项目 | 策略 |
|---|---|
| Python | 固定主次版本，统一 3.12 |
| 直接依赖 | 在 `pyproject.toml` 声明 |
| 完整解析结果 | 提交 `uv.lock` |
| CI 安装 | `uv sync --locked` |
| 升级依赖 | 单独变更、跑全量测试 |
| 安全更新 | 记录版本与影响范围 |

不要把 `pip freeze` 输出直接当作长期依赖管理方案；它通常会包含环境中偶然安装的包，也不表达清晰的依赖意图。

## 6. 开发工具配置

在 `pyproject.toml` 中配置 Ruff 与 pytest：

```toml
[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

团队应统一格式化与 lint 规则。不要在每个模块里采用不同的风格。

## 7. 环境变量与密钥

`.env` 可用于本地开发，但必须加入 `.gitignore`。提交 `.env.example`，只包含变量名和无敏感示例值。

```dotenv
APP_ENV=local
DATABASE_URL=postgresql+asyncpg://app:app@localhost:5432/agent_platform
REDIS_URL=redis://localhost:6379/0
```

生产密钥应由部署平台 Secret、Vault 或云 KMS 提供，不应烘焙进镜像或写入 Git。

## 8. 验收标准

- [ ] `uv run python --version` 显示 Python 3.12。
- [ ] `uv.lock` 已生成并纳入版本控制。
- [ ] 新环境执行 `uv sync --locked` 可安装依赖。
- [ ] `.env` 不会被 Git 跟踪。
- [ ] pytest、Ruff 可通过统一命令运行。
- [ ] 依赖升级有明确变更记录。

## 9. 下一节

下一节定义项目目录结构、模块边界和依赖方向，避免工程逐渐退化成互相导入的代码集合。
