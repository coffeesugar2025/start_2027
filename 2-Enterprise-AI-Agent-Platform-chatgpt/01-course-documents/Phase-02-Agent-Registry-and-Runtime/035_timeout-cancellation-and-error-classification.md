
# 035 Timeout、Cancellation 与异常分类

## 1. 学习目标

本节解决长时间 Agent 执行中的三个核心问题：

- 如何限制执行时间？
- 如何可靠取消执行？
- 如何区分可重试和不可重试异常？

## 2. Timeout 的层次

不要只设置一个全局 timeout。

至少应区分：

| 层次 | 示例 |
|---|---|
| Task Deadline | 用户允许任务执行的总时长 |
| Execution Timeout | 一次 Execution 的时间限制 |
| Attempt Timeout | 单次尝试的时间限制 |
| Node Timeout | 单个 Graph Node 的时间限制 |
| Tool Timeout | 单次工具调用的时间限制 |
| Model Timeout | 模型请求的时间限制 |

总截止时间应由服务端计算。

例如：

```python
from datetime import datetime, timezone, timedelta


def calculate_deadline(seconds: int):
    return datetime.now(timezone.utc) + timedelta(
        seconds=seconds
    )
```

不能允许客户端通过请求参数无限扩大服务端的资源上限。

## 3. Cancellation 的含义

Cancellation 是业务控制信号，不等于 Python Task 被强制杀死。

推荐流程：

```text
用户取消请求
    |
API Authorization
    |
TaskService
    |
数据库记录取消意图
    |
通知 Worker
    |
Execution Control
    |
Graph Cooperative Stop
    |
持久化最终状态
```

取消请求应具有幂等性。

重复取消同一个已经取消的任务，不应造成状态混乱。

## 4. 协作式取消

示意：

```python
import asyncio


class CancellationToken:
    def __init__(self):
        self._event = asyncio.Event()

    def cancel(self):
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    async def wait(self):
        await self._event.wait()

    def raise_if_cancelled(self):
        if self.cancelled:
            raise asyncio.CancelledError()
```

节点执行前、外部调用前和关键循环中应检查取消信号。

对无法中断的外部请求，还必须配置独立网络超时。

不能假设取消 Python Task 就能撤销已经发送到第三方系统的操作。

## 5. asyncio 超时

```python
import asyncio


async def run_with_timeout(coro, timeout_seconds: float):
    try:
        async with asyncio.timeout(timeout_seconds):
            return await coro
    except TimeoutError:
        raise
```

需要注意：

- `asyncio.timeout` 要求 Python 3.11 及以上。
- 被取消的协程需要正确清理资源。
- 不应吞掉 `CancelledError`。
- 外部副作用可能已经发生，超时不代表操作一定失败。

## 6. 异常分类

建议建立统一异常体系：

```python
class AgentExecutionError(Exception):
    code = "EXECUTION_ERROR"
    retryable = False


class ConfigurationError(AgentExecutionError):
    code = "CONFIGURATION_ERROR"


class AuthorizationError(AgentExecutionError):
    code = "AUTHORIZATION_ERROR"


class TransientExecutionError(AgentExecutionError):
    code = "TRANSIENT_ERROR"
    retryable = True


class ExecutionDeadlineExceeded(AgentExecutionError):
    code = "EXECUTION_DEADLINE_EXCEEDED"


class ToolExecutionError(AgentExecutionError):
    code = "TOOL_EXECUTION_ERROR"
```

是否可重试不能只看异常类。

还需要考虑：

- 当前 Task 是否仍允许重试；
- 剩余 Attempt 次数；
- 是否超过 Deadline；
- 工具操作是否具有幂等性；
- 是否发生不可逆副作用；
- 当前错误是否属于策略允许重试的类型。

## 7. Retry 与 Cancellation 的边界

取消的任务不应该被普通 Retry Scheduler 自动重新执行。

否则用户已经取消的任务可能在稍后重新启动。

数据库状态更新必须检查当前状态和版本。

建议使用条件更新或行锁保护状态转换。

## 8. 资源清理

每次 Attempt 都需要明确资源生命周期。

建议使用 `AsyncExitStack`：

```python
from contextlib import AsyncExitStack


async def execute_attempt():
    async with AsyncExitStack() as stack:
        http_client = await stack.enter_async_context(
            create_http_client()
        )

        return await run_graph(http_client)
```

实际项目应根据 HTTP Client 和其他资源的具体接口实现异步上下文管理。

资源清理逻辑必须在成功、失败、超时和取消路径中执行。

## 9. 持久化规则

执行超时和取消最终都需要转换成明确业务状态。

例如：

```text
RUNNING
  ├── COMPLETED
  ├── FAILED
  ├── CANCEL_REQUESTED
  │      └── CANCELLED
  └── TIMED_OUT
```

具体状态机应由 Task / Execution Domain 统一管理。

ExecutionEngine 不应绕过领域服务随意更新数据库状态。

## 10. 测试设计

- Task Deadline 生效。
- Attempt Timeout 生效。
- Tool Timeout 不影响其他独立任务。
- 取消信号能够传播到 Graph。
- 取消后资源得到清理。
- CancelledError 不被错误转换为普通失败。
- 超时后副作用不被盲目重试。
- 已取消任务不会被 Retry Scheduler 重新调度。

## 11. 验收标准

超时、取消和异常分类具有独立语义。

所有执行路径都有资源清理。

取消状态由业务状态机管理，重试策略能够识别取消状态。

## 12. 本节总结

企业级 Agent 不仅要能够执行，还必须能够及时停止、正确恢复和安全失败。

Timeout、Cancellation 与 Retry 必须作为统一执行治理能力设计。
