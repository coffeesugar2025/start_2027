# 089 SubAgent 设计与能力隔离

## 1. 学习目标

本节学习 SubAgent 的设计和隔离机制。

完成后应能够：

- 定义 SubAgent；
- 设计能力边界；
- 设计独立 AgentVersion；
- 隔离 Tool 权限；
- 管理 SubAgent 上下文；
- 设计结果契约。

## 2. 为什么需要 SubAgent

不同任务需要不同能力。

例如：

| Agent | 职责 |
|---|---|
| Research Agent | 资料研究 |
| Coding Agent | 代码生成 |
| Review Agent | 质量审核 |
| Data Agent | 数据分析 |
| Planning Agent | 任务规划 |

将能力拆分可以降低单个 Agent 的复杂度。

## 3. SubAgent 不是简单 Prompt

一个 SubAgent 至少应包含：

- Agent Identity；
- AgentVersion；
- Model Configuration；
- System Prompt；
- Tool Permissions；
- Knowledge Scope；
- Memory Scope；
- Resource Limits；
- Output Contract。

## 4. AgentDefinition 与 AgentVersion

AgentDefinition 表示逻辑身份。

AgentVersion 表示不可变配置快照。

例如：

```text
ResearchAgent
    |
    +---- Version 1
    |
    +---- Version 2
    |
    +---- Version 3
```

创建 Task 时应 pin agent_version_id。

运行期间不能因为默认版本变化而漂移。

## 5. SubAgent Contract

```python
from dataclasses import dataclass


@dataclass
class SubAgentRequest:
    task_id: str
    tenant_id: str

    parent_agent_id: str
    target_agent_id: str
    target_agent_version_id: str

    instruction: str
    input_data: dict


@dataclass
class SubAgentResult:
    task_id: str
    agent_id: str
    agent_version_id: str

    status: str
    output: dict

    error_code: str | None = None
```

## 6. 能力隔离

SubAgent 只能使用明确授权的能力。

例如：

```text
Research Agent
    |
    +---- Search Tool
    |
    +---- Knowledge Read
    |
    +---- No Database Write

Coding Agent
    |
    +---- Code Tool
    |
    +---- Repository Read
    |
    +---- Restricted File Write

Review Agent
    |
    +---- Test Result Read
    |
    +---- Code Review
    |
    +---- No Production Deploy
```

不能让 SubAgent 继承 Supervisor 的全部权限。

## 7. Tool 权限双重检查

建议：

1. Context Builder 检查 Tool 是否授权；
2. Tool Gateway 再次检查授权。

第二层是不可绕过的安全边界。

SubAgent 不能通过修改 Prompt 获取新权限。

## 8. Context 隔离

SubAgent 不应该自动读取 Supervisor 的全部上下文。

只传递任务所需数据：

```text
Supervisor Context
       |
       v
Task Context Projection
       |
       v
SubAgent Context
```

避免无关历史、敏感信息和其他 Worker 的内部结果被无条件传递。

## 9. SubAgent Runtime

每个 Attempt 应构建自己的 RuntimeContext 和 RuntimeResources。

不要在 Graph State 中保存：

- Model Client；
- HTTP Client；
- AsyncSession；
- Secret；
- RuntimeContext；
- Tool 实例。

资源通过受控生命周期管理。

## 10. 输出校验

SubAgent 的输出必须满足 Output Contract。

例如：

```python
def validate_result(result):

    required = {
        "status",
        "output",
    }

    if not required.issubset(result):
        raise ValueError("invalid_subagent_result")

    if result["status"] not in {
        "SUCCESS",
        "FAILED",
        "REJECTED",
    }:
        raise ValueError("invalid_status")

    return result
```

## 11. 测试设计

- SubAgent 使用固定 AgentVersion；
- 未授权 Tool 不可调用；
- Supervisor 权限不会自动传递；
- SubAgent 只接收必要上下文；
- 输出契约有效；
- 不同 Tenant 不能互相访问；
- RuntimeResources 正确释放；
- Worker 失败可以隔离；
- 结果包含完整追踪信息。

## 12. 验收标准

- SubAgent 身份明确；
- 能力边界明确；
- Tool 权限独立；
- Context 最小化；
- AgentVersion 固定；
- 输出结构化；
- 每个 Attempt 独立管理资源。
