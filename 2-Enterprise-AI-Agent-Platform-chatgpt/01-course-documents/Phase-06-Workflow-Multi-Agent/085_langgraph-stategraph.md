# 085 LangGraph StateGraph 与节点设计

## 1. 学习目标

本节学习 LangGraph StateGraph 的基本结构和企业级节点设计。

完成后应能够：

- 定义 Graph State；
- 创建 Node；
- 创建 Edge；
- 编译 StateGraph；
- 理解 Reducer；
- 设计可测试的 Node；
- 避免将 Runtime Resource 放入 State。

## 2. StateGraph 基本概念

StateGraph 由以下部分构成：

- State Schema；
- Node；
- Edge；
- Conditional Edge；
- Reducer；
- Checkpointer。

典型流程：

```text
START
  |
  v
Analyze
  |
  v
Execute
  |
  v
Review
  |
  v
END
```

## 3. State Schema

```python
from typing import TypedDict


class WorkflowState(TypedDict, total=False):

    task_id: str
    user_input: str

    plan: list[dict]

    execution_result: dict

    review_result: dict

    final_answer: str

    errors: list[str]
```

State 应保存可序列化的执行数据。

不应保存：

- AsyncSession；
- HTTP Client；
- Model 实例；
- Tool 实例；
- RuntimeContext；
- Secret；
- asyncio.Event。

## 4. Node 设计原则

一个 Node 应具备：

1. 明确输入；
2. 明确输出；
3. 单一职责；
4. 可测试；
5. 可观测；
6. 明确异常行为。

不要把所有业务逻辑塞进一个巨大 Node。

## 5. Node 示例

```python
async def analyze_node(state):

    user_input = state["user_input"]

    analysis = {
        "length": len(user_input),
        "needs_review": len(user_input) > 1000,
    }

    return {
        "execution_result": analysis,
    }
```

Node 返回 State Update，而不是任意修改共享状态。

## 6. Graph 构建

```python
from langgraph.graph import (
    StateGraph,
    START,
    END,
)


def build_workflow():

    builder = StateGraph(WorkflowState)

    builder.add_node(
        "analyze",
        analyze_node,
    )

    builder.add_edge(
        START,
        "analyze",
    )

    builder.add_edge(
        "analyze",
        END,
    )

    return builder.compile()
```

这里展示基础 Graph。

生产项目应由 Workflow Builder 统一构建和校验，不应让业务请求直接传入任意 Python 函数。

## 7. Reducer

多个节点可能更新同一个 State 字段。

Reducer 决定如何合并更新。

例如：

```python
import operator
from typing import Annotated, TypedDict


class WorkflowState(TypedDict):
    errors: Annotated[list[str], operator.add]
```

使用 Reducer 时必须考虑并行更新的语义。

如果多个节点同时追加数据，应确保顺序不影响业务结果，或者显式记录来源和顺序。

## 8. Node 与 RuntimeContext

RuntimeContext 不等于 Graph State。

建议通过运行时依赖注入提供：

- Identity；
- Agent；
- Model；
- Tool；
- Knowledge；
- Control；
- Resources。

不要将这些对象写入 Checkpoint。

每个 Attempt 都应重新构建 RuntimeContext。

## 9. Node 异常策略

节点异常可分为：

- 可重试；
- 不可重试；
- 业务拒绝；
- 人工审批；
- 取消；
- 超时。

不要将所有异常都转成空字符串继续执行。

## 10. 测试设计

- State Schema 正确；
- Node 输入输出正确；
- Node 可以独立测试；
- Graph 构建成功；
- Edge 连接正确；
- Reducer 行为正确；
- State 可序列化；
- Runtime Resource 不进入 State；
- 节点异常按策略处理。

## 11. 验收标准

- State Schema 清晰；
- Node 单一职责；
- Graph 构建集中管理；
- Reducer 使用明确；
- RuntimeContext 与 State 分离；
- Node 具备独立测试能力。
