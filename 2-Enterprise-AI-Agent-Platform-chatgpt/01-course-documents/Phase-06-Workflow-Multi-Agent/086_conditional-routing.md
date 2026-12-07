# 086 Conditional Routing 与动态流程

## 1. 学习目标

本节学习 Workflow 条件路由和动态执行路径。

完成后应能够：

- 使用 Conditional Edge；
- 设计路由函数；
- 设计动态分支；
- 处理路由异常；
- 防止无限循环；
- 实现最大步骤和执行预算控制。

## 2. 为什么需要 Conditional Routing

固定 Edge 只能表达固定流程。

企业任务经常需要根据结果选择不同路径。

例如：

```text
Analyze
   |
   v
Route
   |
   +----> Need Research ----> Research
   |
   +----> Need Approval ----> Approval
   |
   +----> Direct Answer ----> Finalize
```

## 3. 路由函数

```python
def route_after_analysis(state):

    result = state.get("analysis_result", {})

    if result.get("requires_approval"):
        return "approval"

    if result.get("requires_research"):
        return "research"

    return "finalize"
```

路由函数应尽量保持确定性。

不要把所有路由规则交给一个无法约束的 LLM。

## 4. Conditional Edge

```python
builder.add_conditional_edges(
    "analyze",
    route_after_analysis,
    {
        "approval": "approval",
        "research": "research",
        "finalize": "finalize",
    },
)
```

映射中的目标必须存在。

构建 Graph 前应检查所有目标节点。

## 5. 动态路由与 Send

对于需要根据任务列表动态创建并行分支的情况，可以使用 LangGraph 的 Send。

示意：

```python
from langgraph.types import Send


def dispatch_tasks(state):

    tasks = state.get("tasks", [])

    return [
        Send(
            "worker",
            {
                "task": task,
                "task_index": index,
            },
        )
        for index, task in enumerate(tasks)
    ]
```

动态分支需要考虑：

- 并行数量；
- 任务唯一 ID；
- 输出合并；
- 超时；
- 失败隔离；
- 取消传播。

## 6. 循环控制

Agent Workflow 可能出现：

```text
Analyze -> Execute -> Review -> Execute -> Review
```

如果没有退出条件，可能无限循环。

建议设置：

- max_iterations；
- max_tool_calls；
- max_model_calls；
- max_execution_time；
- max_cost；
- cancellation_token。

## 7. 路由结果校验

模型返回路由决策时，不应直接使用任意字符串跳转。

建议：

1. 定义允许的 Route Enum；
2. 校验模型输出；
3. 验证目标节点；
4. 检查当前 Agent 权限；
5. 执行预算检查；
6. 再执行路由。

## 8. 失败路径

必须为以下情况设计路径：

- 模型返回非法路由；
- 目标节点不存在；
- 预算耗尽；
- 节点失败；
- 用户取消；
- 超时；
- 权限拒绝。

不要让错误路径静默跳过。

## 9. 测试设计

- 每个合法路由都能到达正确节点；
- 非法路由被拒绝；
- 不存在的目标节点构建失败；
- 循环达到上限后停止；
- 动态分支数量受限；
- 并行结果正确合并；
- 单个分支失败按策略处理；
- 取消能够传播；
- 权限不足不能进入目标节点。

## 10. 验收标准

- 路由逻辑明确；
- 目标节点经过校验；
- 循环具备上限；
- 动态分支有资源预算；
- 失败路径完整；
- 路由过程可观测。
