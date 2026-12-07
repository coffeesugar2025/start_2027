
# 034 Execution Events 与 Streaming Adapter

## 1. 学习目标

本节建立统一的 Execution Event 模型，并理解内部事件与外部 Streaming Protocol 的区别。

目标是让 API、Worker、ExecutionEngine 和前端之间拥有稳定的事件契约。

## 2. 为什么需要事件层

如果直接把 LangGraph 原始事件发送给前端，会产生：

- 前端依赖 LangGraph 内部事件格式。
- 框架升级导致客户端协议变化。
- 内部节点名称和实现细节泄露。
- 不同 Agent 的事件格式不一致。
- 无法统一审计、过滤和重放。

因此应设计自己的 Execution Event Contract。

## 3. 事件结构

建议事件包含：

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class ExecutionEvent:
    event_id: str
    event_type: str
    schema_version: int

    tenant_id: str
    task_id: str
    execution_id: str
    attempt_id: str

    sequence: int
    occurred_at: datetime

    correlation_id: str
    payload: dict[str, Any]
```

event_id 用于事件唯一标识。

sequence 用于同一次执行内的顺序控制。

schema_version 用于事件契约演进。

不能仅依赖时间戳排序，因为多个事件可能拥有相同时间戳，分布式时钟也不保证完全一致。

## 4. 事件类型

建议建立有限的事件类型集合：

| 事件 | 含义 |
|---|---|
| execution.started | 执行开始 |
| execution.progress | 执行进度 |
| node.started | 节点开始 |
| node.completed | 节点完成 |
| tool.started | 工具调用开始 |
| tool.completed | 工具调用完成 |
| model.token | 模型 Token |
| execution.completed | 执行完成 |
| execution.failed | 执行失败 |
| execution.cancelled | 执行取消 |

事件名称应稳定，不直接暴露框架私有类名。

## 5. 事件生产与消费

建议采用 Protocol 隔离：

```python
from typing import Protocol


class ExecutionEventPublisher(Protocol):
    async def publish(
        self,
        event: ExecutionEvent,
    ) -> None:
        ...


class ExecutionEventHandler(Protocol):
    async def handle(
        self,
        event: ExecutionEvent,
    ) -> None:
        ...
```

生产端负责产生领域事件。

Adapter 负责把领域事件转换成 SSE、WebSocket 或持久化记录。

不要让业务 Node 直接拼接 SSE 字符串。

## 6. SSE Adapter

SSE 是服务端向客户端单向推送事件的协议。

示意：

```python
import json


def encode_sse(event: ExecutionEvent) -> str:
    payload = {
        "event_id": event.event_id,
        "execution_id": event.execution_id,
        "sequence": event.sequence,
        "payload": event.payload,
    }

    return (
        f"id: {event.event_id}\n"
        f"event: {event.event_type}\n"
        f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
    )
```

生产环境还需要：

- 正确设置 Content-Type。
- 心跳事件。
- 客户端断开检测。
- 背压处理。
- 慢客户端隔离。
- Last-Event-ID 恢复策略。

SSE 连接不能成为唯一的事件存储。

客户端断线后，应从事件持久化层恢复，而不是要求 Worker 永远保留历史输出。

## 7. WebSocket Adapter

WebSocket 适合双向交互，例如：

- 客户端发送取消命令。
- 人工审批交互。
- 实时状态订阅。
- 双向协作。

但连接断开不能直接代表 Execution 取消。

取消必须成为经过授权的业务命令，并由 Task / Execution 状态机处理。

## 8. 事件可靠性

必须区分：

- 事件已产生；
- 事件已持久化；
- 事件已发布；
- 客户端已收到。

这些不是同一个状态。

如果事件用于审计，应可靠持久化。

如果事件仅用于实时 UI 展示，可以允许部分非关键事件丢失，但必须明确区分。

对于重要事件，可以使用数据库 Outbox 或专门的事件表实现可靠发布。

## 9. 安全边界

向客户端推送事件前必须验证：

- 用户是否属于目标租户；
- 用户是否拥有目标 Task 的访问权；
- execution_id 是否属于该 Task；
- payload 是否包含内部敏感字段。

不要把 RuntimeContext、模型密钥、内部异常堆栈或数据库连接信息放进事件。

## 10. 测试设计

- 事件 schema 校验。
- sequence 单调递增。
- 重复 event_id 处理。
- SSE 编码正确。
- 客户端断开不会错误取消任务。
- 未授权用户不能订阅执行事件。
- 慢客户端不会阻塞 Worker。
- 事件恢复能够按游标读取。

## 11. 验收标准

领域事件与传输协议分离。

前端不依赖 LangGraph 原始事件格式。

关键事件具有可追踪性，敏感字段经过过滤。

## 12. 本节总结

Execution Event 是执行引擎与外部系统之间的稳定语言。

SSE 和 WebSocket 只是传输适配器，不应成为业务事件模型本身。
