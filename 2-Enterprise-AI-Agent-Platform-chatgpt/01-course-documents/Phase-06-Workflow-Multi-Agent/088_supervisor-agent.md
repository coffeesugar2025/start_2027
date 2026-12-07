# 088 Supervisor Agent 架构与职责

## 1. 学习目标

本节学习 Supervisor Agent 的架构和调度职责。

完成后应能够：

- 理解 Supervisor Pattern；
- 设计 Supervisor State；
- 设计 Worker Registry；
- 实现任务分派；
- 处理 Worker 失败；
- 控制 Supervisor 权限和循环。

## 2. Supervisor Pattern

Supervisor 负责：

- 理解用户目标；
- 拆解任务；
- 选择 SubAgent；
- 分配工作；
- 收集结果；
- 判断是否继续；
- 汇总最终输出。

```text
             Supervisor
                  |
       +----------+----------+
       |          |          |
       v          v          v
   Research    Coding     Review
    Agent      Agent      Agent
       |          |          |
       +----------+----------+
                  |
                  v
             Supervisor
                  |
                  v
              Finalize
```

## 3. Supervisor 不应承担所有工作

Supervisor 主要负责协调。

不应该同时承担所有研究、代码开发、测试和审核工作。

否则会产生：

- 单点复杂度过高；
- Prompt 过长；
- 上下文污染；
- 权限边界模糊；
- 难以独立测试。

## 4. Worker Registry

建议定义：

```python
from dataclasses import dataclass


@dataclass
class WorkerCapability:
    agent_id: str
    agent_version_id: str

    name: str
    description: str

    supported_tasks: list[str]
    enabled: bool
```

Registry 必须返回经过授权的 Worker。

不能让 Supervisor 直接通过模型输出任意 Agent ID。

## 5. Supervisor State

```python
from typing import TypedDict


class SupervisorState(TypedDict, total=False):

    user_request: str

    plan: list[dict]

    selected_workers: list[str]

    worker_results: list[dict]

    pending_tasks: list[dict]

    final_answer: str

    iteration: int
```

State 只保存可序列化数据。

不要保存 Agent 实例和 Model Client。

## 6. 任务分派

```python
class SupervisorService:

    def __init__(
        self,
        planner,
        worker_registry,
        dispatcher,
    ):
        self.planner = planner
        self.worker_registry = worker_registry
        self.dispatcher = dispatcher

    async def dispatch(self, request):

        plan = await self.planner.create_plan(
            request
        )

        results = []

        for item in plan.tasks:

            worker = await self.worker_registry.resolve(
                capability=item.capability,
                tenant_id=request.tenant_id,
            )

            result = await self.dispatcher.execute(
                worker=worker,
                task=item,
            )

            results.append(result)

        return results
```

这是串行调度示例。

并行执行应在明确依赖关系和资源预算后实现。

## 7. Supervisor 决策约束

Supervisor 的决策必须受到：

- Worker Registry；
- Tenant Policy；
- Tool Policy；
- Execution Budget；
- Max Iterations；
- Timeout；
- Cancellation；

等约束。

Supervisor 不能自行授予 Worker 新权限。

## 8. Worker 结果验证

Worker 返回结果应包含：

- task_id；
- worker_agent_id；
- agent_version_id；
- status；
- result；
- error；
- execution_id；
- trace_id。

不能只返回一个未经验证的字符串。

## 9. 循环控制

Supervisor 可能不断重新分派任务。

建议限制：

- 最大迭代次数；
- 最大 Worker 数量；
- 最大模型调用；
- 最大工具调用；
- 最大执行时间；
- 最大费用。

## 10. 测试设计

- Supervisor 能正确拆分任务；
- Registry 只能返回授权 Worker；
- Worker 版本固定；
- Worker 失败能够处理；
- Worker 结果可以追踪；
- 超出预算时停止；
- 最大迭代生效；
- Supervisor 不能越权；
- 最终结果能够汇总。

## 11. 验收标准

- Supervisor 与 Worker 职责分离；
- Worker 通过 Registry 管理；
- 调度具备权限检查；
- 任务结果结构化；
- 执行预算明确；
- 调度过程可观测。
