# 005｜日志系统与应用启动基础

## 1. 学习目标

本节建立统一日志规范和应用生命周期管理。日志要帮助定位问题，但不能成为敏感数据泄漏渠道。应用资源应在启动时创建、关闭时释放。

## 2. 日志设计

建议采用结构化日志，至少包含：

- `timestamp`
- `level`
- `logger`
- `message`
- `service`
- `environment`
- `request_id` 或 `correlation_id`

后续可增加 `tenant_id`、`task_id`、`execution_id`、`attempt_id`、`trace_id`。只有在确有授权和诊断需要时才记录租户标识，避免把个人或业务敏感信息放进日志。

## 3. 基础日志配置

文件：`app/core/logging.py`

```python
import logging
import logging.config


def configure_logging(level: str = "INFO") -> None:
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "standard": {
                    "format": (
                        "%(asctime)s %(levelname)s "
                        "%(name)s %(message)s"
                    )
                }
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "standard",
                }
            },
            "root": {
                "level": level,
                "handlers": ["console"],
            },
        }
    )
```

这是可运行的基础配置。生产环境可换成 JSON formatter，并由日志采集平台解析字段。

## 4. 记录日志的原则

```python
import logging

logger = logging.getLogger(__name__)


def log_task_created(task_id: str, correlation_id: str) -> None:
    logger.info(
        "task_created task_id=%s correlation_id=%s",
        task_id,
        correlation_id,
    )
```

不要记录：

- API Key、密码、访问令牌。
- 完整用户请求中的敏感字段。
- 未脱敏的文档全文。
- 模型内部隐藏推理或不必要的 Prompt 内容。
- 可用于重放高风险操作的秘密参数。

异常日志要保留足够上下文，但避免将整个请求对象直接序列化。

## 5. FastAPI lifespan

应用生命周期适合管理数据库连接池、Redis Client、HTTP Client 等共享资源。

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging()

    app.state.settings = settings
    # 后续章节在这里创建 engine、Redis client 等资源。
    try:
        yield
    finally:
        # 后续章节在这里按创建顺序的逆序关闭资源。
        pass


def create_app() -> FastAPI:
    return FastAPI(
        title="Enterprise Agent Platform",
        lifespan=lifespan,
    )


app = create_app()
```

不要在每个请求中创建一个新的全局连接池。也不要在模块 import 时执行网络连接。

## 6. Correlation ID

API 请求进入系统时生成或验证一个关联 ID，并向应用服务、队列消息和日志上下文传递。外部客户端提供的 ID 应做长度和字符校验，避免日志注入。

不要把 Correlation ID 当作认证凭证。它只用于关联诊断信息。

## 7. 验收标准

- [ ] 应用启动时统一配置日志。
- [ ] 日志包含时间、级别和模块名。
- [ ] 日志中没有明文密钥或完整敏感载荷。
- [ ] 共享资源通过 lifespan 创建和关闭。
- [ ] 能使用一个关联 ID 串联一次 API 请求的日志。

## 8. 下一节

下一节通过 Docker Compose 启动 PostgreSQL 和 Redis，为数据库与消息队列开发提供一致的本地依赖。
