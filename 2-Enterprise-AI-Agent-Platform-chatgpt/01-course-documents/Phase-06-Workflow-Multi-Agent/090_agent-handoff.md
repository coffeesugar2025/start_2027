# 090 Agent Handoff 与任务委派

## 1. 学习目标

本节学习 Agent Handoff 和任务委派机制。

完成后应能够：

- 区分普通函数调用与 Handoff；
- 设计任务委派协议；
- 管理控制权转移；
- 处理任务状态；
- 实现结果回传；
- 防止重复委派；
- 建立 Handoff 审计。

## 2. 什么是 Handoff

Handoff 是 Agent 将当前任务的控制权或某个子任务交给另一个 Agent 处理。

它不只是调用一个 Python 函数。

它通常包含：

- 来源 Agent；
- 目标 Agent；
- 委派原因；
- 任务输入；
- 权限上下文；
- 预算；
- 执行状态；
- 返回结果。

## 3. Handoff 与普通 Tool Call 的区别

| 维度 | Tool Call | Handoff |
|---|---|---|
| 执行对象 | 工具 | 另一个 Agent |
| 控制权 | 通常留在当前 Agent | 可能发生转移 |
| 上下文 | 工具输入参数 | 任务上下文 |
| 生命周期 | 通常较短 | 可长期运行 |
| 状态 | Tool Result | Delegated Task |
| 恢复 | Tool 重试 | 委派任务恢复 |

## 4. Handoff 流程

```text
Source Agent
     |
     v
Handoff Decision
     |
     v
Validate Target Agent
     |
     v
Check Authorization
     |
     v
Create Delegated Task
     |
     v
Dispatch Target Agent
     |
     v
Wait / Continue
     |
     v
Receive Result
     |
     v
Validate Result
     |
     v
Resume Source Workflow
```

## 5. Handoff Request

```python
from dataclasses import dataclass


@dataclass
class HandoffRequest:
    handoff_id: str

    tenant_id: str

    source_agent_id: str
    source_agent_version_id: str

    target_agent_id: str
    target_agent_version_id: str

    parent_task_id: str
    delegated_task_id: str

    instruction: str
    input_data: dict

    idempotency_key: str
```

## 6. Handoff Result

```python
@dataclass
class HandoffResult:
    handoff_id: str
    delegated_task_id: str

    status: str

    output: dict | None
    error_code: str | None

    source_execution_id: str
    target_execution_id: str | None
```

## 7. 委派任务持久化

建议独立建立 Handoff 记录。

```text
AgentTask
   |
   +---- Parent Task
             |
             +---- Delegated Task
                       |
                       +---- Handoff Record
                       |
                       +---- TaskExecution
```

Handoff 不应该只存在于某个 Node 的临时变量中。

否则服务重启后无法可靠恢复委派关系。

## 8. 幂等性

同一个 Handoff 可能因为网络超时或 Worker 重试被重复提交。

建议：

```text
UNIQUE (
    tenant_id,
    idempotency_key
)
```

Request Hash 使用 canonical JSON + SHA256。

Canonical JSON 应排除服务端默认值等不稳定字段。

如果相同 Idempotency Key 对应不同 Request Hash，应返回冲突，而不是复用旧任务。

## 9. 任务状态

建议：

```text
CREATED
   |
   v
DISPATCHED
   |
   v
RUNNING
   |
   +----> SUCCEEDED
   |
   +----> FAILED
   |
   +----> CANCELLED
   |
   +----> TIMED_OUT
```

状态转换必须经过业务状态机校验。

不能由模型直接修改数据库状态。

## 10. 控制权与结果回传

目标 Agent 完成任务后，应将结构化结果返回给来源 Workflow。

来源 Agent 必须验证：

- delegated_task_id；
- tenant_id；
- target_agent_id；
- target_agent_version_id；
- result status；
- output schema；
- execution_id。

不要无条件信任另一个 Agent 的自然语言结果。

## 11. 超时与取消

委派任务应支持：

- Deadline；
- Timeout；
- Cancellation；
- Retry Policy；
- Max Attempts；
- Result Expiration。

取消操作需要传播到目标 Execution。

但取消信号不能作为普通 Graph State 数据持久化。

应由 Runtime Control Plane 管理。

## 12. 事务与锁顺序

数据库锁顺序保持一致：

```text
AgentTask
   ->
TaskExecution
   ->
TaskAttempt
```

Handoff 创建和业务状态变更应使用短事务。

不要在数据库事务中等待模型调用或远程 Agent 完成。

Worker Lease、Heartbeat 和 Fencing Token 用于防止过期 Worker 继续写入。

## 13. 测试设计

- 合法 Handoff 能够创建委派任务；
- 未授权目标 Agent 被拒绝；
- AgentVersion 被固定；
- 重复请求不会重复创建任务；
- Request Hash 不一致时返回冲突；
- 目标 Agent 失败能够回传；
- 超时能够触发状态变化；
- 取消能够传播；
- 跨租户委派被拒绝；
- 结果 Schema 得到验证；
- Handoff 关系可以审计；
- Worker Lease 失效后不能继续提交结果。

## 14. 验收标准

- Handoff 是持久化业务对象；
- 任务委派有独立状态；
- 目标 Agent 经过授权；
- AgentVersion 固定；
- 幂等性由数据库约束保证；
- 结果回传经过校验；
- 超时和取消可控；
- 控制权转移可追踪。

## 15. 本节总结

Handoff 是 Multi-Agent 协作的重要机制。

它将一个 Agent 的任务交给另一个 Agent，同时保留任务身份、权限、版本、状态和执行关系。

至此，Batch 06 的 076–090 全部完成。
