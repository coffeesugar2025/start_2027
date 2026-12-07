# 084 Workflow 与 Multi-Agent 总体架构

## 1. 学习目标

本节进入 Phase 6：Workflow 与 Multi-Agent。

完成后应能够：

- 理解 Workflow 与 Agent 的关系；
- 区分固定流程和自主决策；
- 设计 Workflow Runtime；
- 设计 Multi-Agent 协作结构；
- 理解 Supervisor、SubAgent 和 Handoff；
- 明确任务状态与 Graph 状态边界。

## 2. 为什么需要 Workflow

单个 Agent Loop 通常可以完成：

```text
Observe -> Think -> Act -> Observe
```

但企业级任务往往具有：

- 多步骤；
- 多角色；
- 条件分支；
- 人工审批；
- 超时和重试；
- 状态恢复；
- 多 Agent 协作。

这时需要 Workflow 对执行过程进行组织。

## 3. Workflow 与 Agent 的关系

Workflow 负责定义任务如何流转。

Agent 负责在特定节点内执行智能决策。

```text
Workflow
   |
   +---- Input Validation
   |
   +---- Planning Agent
   |
   +---- Research Agent
   |
   +---- Review Agent
   |
   +---- Approval
   |
   +---- Finalization
```

Workflow 不等于 Agent。

Agent 也不应该承担所有流程编排职责。

## 4. 三种执行模式

### Deterministic Workflow

流程路径由代码和业务规则决定。

适合：

- 审批；
- 支付；
- 固定业务流程；
- 强约束任务。

### Agent-driven Workflow

Agent 根据观察结果选择下一步。

适合：

- 探索性任务；
- 复杂问题分析；
- 动态工具选择。

### Hybrid Workflow

固定流程负责安全边界和关键节点，Agent 负责局部智能决策。

企业系统通常更适合 Hybrid。

## 5. 总体架构

```text
Task API
   |
   v
Task Service
   |
   v
Workflow Runtime
   |
   +---- Graph Engine
   |
   +---- Node Registry
   |
   +---- Agent Runtime
   |
   +---- Tool Gateway
   |
   +---- Memory / RAG
   |
   +---- Checkpoint
   |
   +---- Event / Audit
```

## 6. 业务状态与 Graph State

必须区分：

- Task：业务任务；
- TaskExecution：一次执行；
- TaskAttempt：一次尝试；
- Graph State：当前图执行状态；
- Checkpoint：Graph 恢复快照。

不能用 Graph State 代替业务任务状态。

一个 Task 可以有多个 Execution，一个 Execution 可以有多个 Attempt。

## 7. Workflow Definition

建议定义：

```python
from dataclasses import dataclass


@dataclass
class WorkflowDefinition:
    workflow_id: str
    name: str
    version: int
    entry_node: str
    enabled: bool


@dataclass
class WorkflowNodeDefinition:
    node_id: str
    node_type: str
    config: dict


@dataclass
class WorkflowEdgeDefinition:
    source: str
    target: str
    condition: str | None = None
```

Workflow Definition 应支持版本管理。

已启动的 Execution 应固定使用对应版本，不能在执行中无意漂移到新版本。

## 8. Workflow Runtime 职责

Runtime 负责：

- 加载 Workflow Definition；
- 验证节点和边；
- 构建 Graph；
- 注入 RuntimeContext；
- 执行节点；
- 管理 Checkpoint；
- 处理异常；
- 发布执行事件；
- 记录 Trace。

Runtime 不应该直接承担所有业务逻辑。

## 9. Multi-Agent 协作模式

| 模式 | 特点 |
|---|---|
| Sequential | 按顺序执行 |
| Parallel | 并行执行 |
| Supervisor | 统一调度多个 Agent |
| Handoff | Agent 之间移交控制权 |
| Hierarchical | 多层级 Agent 协作 |
| Debate | 多 Agent 观点分析 |

不同模式应根据任务依赖关系选择。

## 10. 企业级边界

每个 Agent 都应具有明确身份和能力边界。

建议：

- AgentDefinition 表示逻辑身份；
- AgentVersion 表示不可变配置快照；
- Task 创建时固定 agent_version_id；
- Tool 权限由服务端策略控制；
- Agent 不能自行扩大权限；
- 每个 Attempt 独立构建 RuntimeContext；
- 长时间执行必须具备恢复能力。

## 11. 测试设计

- Workflow Definition 校验；
- 无效节点引用检测；
- 无效边检测；
- 版本固定；
- Graph 构建；
- 节点异常处理；
- Checkpoint 恢复；
- 多 Agent 协作；
- 租户隔离；
- 执行审计。

## 12. 验收标准

- Workflow 与 Agent 职责清晰；
- Graph 状态与业务状态分离；
- Workflow Definition 可版本化；
- Runtime 具备恢复和异常处理能力；
- Agent 权限受统一 Runtime 管理。
