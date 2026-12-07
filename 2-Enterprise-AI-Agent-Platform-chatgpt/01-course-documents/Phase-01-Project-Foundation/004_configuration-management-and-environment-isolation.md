# 004｜配置管理与环境隔离

## 1. 学习目标

本节使用 Pydantic Settings 管理应用配置，建立类型校验、环境隔离和安全边界。配置不是随处读取的全局字典，而是应用启动时加载、验证并注入的依赖。

## 2. 配置来源与优先级

常见配置来源：

1. 部署平台注入的环境变量。
2. 本地 `.env` 文件。
3. 代码中的安全默认值。

生产环境不要依赖 `.env` 文件保存密钥。配置应在启动时验证，缺少必需项时快速失败，而不是运行到某个请求才报错。

## 3. Settings 实现

文件：`app/core/config.py`

```python
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "enterprise-agent-platform"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False

    database_url: SecretStr
    redis_url: SecretStr

    api_prefix: str = "/api/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

`SecretStr` 可减少意外打印明文的风险，但它不是密钥保险箱。不要主动调用 `get_secret_value()` 后写日志。

## 4. 环境隔离

建议：

| 环境 | 用途 | 数据 |
|---|---|---|
| local | 本地开发 | 本地容器、虚拟数据 |
| test | 自动化测试 | 独立测试数据库 |
| staging | 发布前验证 | 脱敏或合成数据 |
| production | 正式业务 | 受控数据与正式密钥 |

不要只靠 `DEBUG=True/False` 区分所有环境。环境名、数据库、外部服务、日志策略都应明确。

## 5. 配置注入

业务代码不应到处调用 `os.getenv()`。推荐在应用组装阶段获取 Settings，再将具体依赖传入组件。

```python
from fastapi import FastAPI

from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, debug=settings.debug)
    app.state.settings = settings
    return app
```

更复杂的数据库、Redis 客户端会在后续章节通过 lifespan 创建，并通过依赖注入提供给请求处理器。

## 6. 示例配置文件

`.env.example`：

```dotenv
APP_NAME=enterprise-agent-platform
APP_ENV=local
DEBUG=false
DATABASE_URL=postgresql+asyncpg://app:app@localhost:5432/agent_platform
REDIS_URL=redis://localhost:6379/0
API_PREFIX=/api/v1
```

注意：示例中的本地账号仅供本机容器使用，不得复用为生产凭据。

`.gitignore` 至少包括：

```gitignore
.env
.env.*
!.env.example
.venv/
__pycache__/
.pytest_cache/
.ruff_cache/
```

## 7. 配置校验与安全注意事项

- 对 URL、端口、超时、并发数设置类型和范围约束。
- 对生产环境禁止危险默认值，例如公开调试接口。
- 不要把密钥放在异常消息、日志、Trace 属性或模型 Prompt 中。
- 配置变更应可追踪；高风险配置最好有审批与审计。
- 不要在模块 import 时创建连接或读取远程 Secret。

## 8. 验收标准

- [ ] Settings 能从环境变量读取配置。
- [ ] 缺少必需配置时应用启动失败并给出可理解错误。
- [ ] `.env` 已被 Git 忽略，`.env.example` 已提交。
- [ ] 业务代码没有散落的环境变量读取。
- [ ] 日志不会打印数据库密码或 Redis 凭据。

## 9. 下一节

下一节建立结构化日志和应用生命周期，为后续 Task、Execution、Tool Call 的追踪打下基础。
