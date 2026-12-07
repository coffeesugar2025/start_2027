
# 031 Execution Engine：执行引擎架构

## 1. 学习目标

本节建立企业级 Agent Execution Engine 的整体认知。

完成本节后，应能够：

- 区分 Task、TaskExecution、TaskAttempt 和 ExecutionEngine。
- 解释 Scheduler、Worker 与 ExecutionEngine 的职责边界。
- 设计一次 Agent 执行的完整生命周期。
- 理解执行引擎为什么不能承担任务调度职责。
- 为 LangGraph 执行适配建立稳定接口。

## 2. 核心概念

Execution Engine 是 Worker 内部负责运行 Agent 工作流的执行组件。

它负责：

1. 接收已经获得执行权的 TaskExecution。
2. 获取对应的 AgentVersion。
3. 构建本次 Attempt 的 RuntimeContext。
4. 解析 Graph 定义并创建运行实例。
5. 执行 Agent Graph。
6. 收集事件、状态和最终结果。
7. 将执行结果交给应用服务持久化。

它不负责：

- 从任务队列中竞争任务。
- 决定任务优先级。
- 管理全局 Worker 数量。
- 处理跨 Worker 的调度配额。
- 自行决定任务是否可以被其他 Worker 接管。

这些职责属于 Scheduler 和 Worker Runtime。

## 3. 系统架构

```text
Task API
   |
TaskService
   |
PostgreSQL
   |
Transactional Outbox
   |
Outbox Dispatcher
   |
Redis Streams
   |
Scheduler / Worker
   |
ExecutionApplicationService
   |
ExecutionEngine
   |
Agent Graph
   |
Tool Gateway / Model Gateway / RAG
```

PostgreSQL 保存业务状态，是任务是否完成、是否可重试的权威来源。

Redis Streams 负责传递工作消息，不代表任务已经成功执行。

Worker 收到消息后仍然必须向数据库确认执行权。消息到达不等于执行权已经获得。

## 4. 核心接口

```python
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ExecutionRequest:
    tenant_id: str
    task_id: str
    execution_id: str
    attempt_id: str
    agent_version_id: str
    fencing_token: int
    correlation_id: str


@dataclass
class ExecutionResult:
    status: str
    output: dict[str, Any]
    error_code: str | None = None
    error_message: str | None = None


class ExecutionEngine(Protocol):
    async def execute(
        self,
        request: ExecutionRequest,
    ) -> ExecutionResult:
        ...
```

接口刻意不暴露 SQLAlchemy Session、Redis Client 或具体模型实例。

这样可以让执行引擎保持应用层边界清晰，并通过依赖注入接入基础设施。

## 5. 执行流程

建议采用以下顺序：

1. Worker 完成 Claim。
2. Worker 获取 Execution Lease。
3. Worker 创建 TaskAttempt。
4. Application Service 构建 ExecutionRequest。
5. RuntimeContextBuilder 构建运行上下文。
6. ExecutionEngine 解析 Agent Graph。
7. Graph 执行模型调用和工具调用。
8. ExecutionEngine 返回结果。
9. Application Service 校验执行所有权。
10. 在数据库事务中持久化结果和状态。
11. 成功提交后确认消息。

数据库事务不能覆盖整个 Agent 执行过程。

模型调用可能持续数秒甚至数分钟。如果长时间持有数据库事务，会造成连接占用、锁竞争和数据库资源浪费。

## 6. 设计原则

### 6.1 引擎无状态化

ExecutionEngine 本身尽量保持无状态。

执行状态应存放在：

- PostgreSQL 业务表；
- LangGraph Checkpointer；
- Execution Event 存储；
- 必要的外部资源管理组件。

不要依赖某个 Worker 进程的内存保存唯一执行状态。

### 6.2 Attempt 隔离

每次 Attempt 都应该有独立 RuntimeContext 和 RuntimeResources。

重试时不能直接复用上一次 Attempt 的数据库 Session、HTTP Client、Cancel Event 或模型客户端状态。

### 6.3 执行所有权

执行完成时必须检查 fencing_token。

即使旧 Worker 在失联后恢复，也不能覆盖新 Worker 已经产生的执行结果。

### 6.4 版本固定

Task 创建时固定 agent_version_id。

ExecutionEngine 必须按照这个版本解析 Agent，不能在重试时自动使用最新默认版本。

## 7. 错误分类

建议至少区分：

| 错误类别 | 示例 | 处理方式 |
|---|---|---|
| ConfigurationError | Agent 配置不存在 | 不重试 |
| AuthorizationError | Tool 无权限 | 不重试 |
| TransientError | 临时网络故障 | 按策略重试 |
| TimeoutError | 执行超时 | 根据错误策略处理 |
| CancellationError | 用户取消 | 终止 |
| InternalError | 未知内部异常 | 告警并谨慎重试 |

错误分类应成为统一领域契约，而不是依赖字符串匹配异常消息。

## 8. 测试设计

需要覆盖：

- 正常执行返回成功结果。
- Graph 初始化失败。
- 模型调用失败。
- 工具调用失败。
- RuntimeContext 构建失败。
- 执行过程中收到取消信号。
- 旧 fencing_token 无法提交结果。
- 重试使用原始 agent_version_id。

## 9. 验收标准

- ExecutionEngine 不直接消费 Redis 消息。
- ExecutionEngine 不负责 Claim Task。
- 每次 Attempt 独立构建 RuntimeContext。
- AgentVersion 在执行期间保持固定。
- 执行结果持久化前校验执行所有权。
- 模型调用期间不持有长事务。

## 10. 本节总结

ExecutionEngine 是 Agent 的执行核心，但不是整个任务平台的调度中心。

把调度、执行、状态持久化和资源管理分离，是后续实现可靠恢复、水平扩展和多租户隔离的基础。
