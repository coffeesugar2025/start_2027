# Agent 与 LangGraph 设计

## 1. Agent 角色

| Agent | 职责 | 禁止事项 |
|---|---|---|
| Supervisor | 意图分类、路由、任务协调、汇总 | 不直接做业务最终决策 |
| Recruitment | JD、面试计划、流程建议 | 不自动淘汰/录用候选人 |
| Employee | 员工政策与服务问答 | 不编造未检索到的政策 |
| Attendance | 假勤规则解释、申请辅助 | 不绕过审批修改考勤 |
| Onboarding（扩展） | 入职任务拆解和跟踪 | 不擅自开通真实账号 |
| Performance | 目标、证据、反馈整理 | 不自动绩效定级或决定薪酬晋升 |
| Learning | 培训计划和课程推荐 | 不把推荐当作强制人事决定 |
| HR Analytics（扩展） | 聚合指标与趋势解释 | 不泄露可识别个人的敏感统计 |

## 2. LangGraph State

`HRGraphState` 当前包含 message、context、route、answer、citations、trace_id、requires_approval。生产版本应增加 tenant_id、user_id、roles、task_id、messages、tool_calls、risk_level、approval_id、retry_count、deadline 和 checkpoint metadata。

## 3. 图结构

```mermaid
stateDiagram-v2
  [*] --> Receive
  Receive --> Authenticate
  Authenticate --> Classify
  Classify --> EmployeeAgent: employee
  Classify --> RecruitmentAgent: recruitment
  Classify --> AttendanceAgent: attendance
  Classify --> LearningAgent: learning
  Classify --> PerformanceAgent: performance
  EmployeeAgent --> Validate
  RecruitmentAgent --> Validate
  AttendanceAgent --> Validate
  LearningAgent --> Validate
  PerformanceAgent --> Validate
  Validate --> HumanApproval: sensitive action
  Validate --> Respond: informational task
  HumanApproval --> Respond: approved / rejected
  Respond --> [*]
```

当前实现以可运行的最小图为主：classify -> agent -> END。状态图中其余节点是扩展设计，需在接入真实业务写操作前实现并测试。

## 4. LangChain 与 LangGraph 使用方式

- LangGraph `StateGraph` 承载可恢复的有状态流程。
- LangChain 1.x 生态用于模型、消息、提示模板、工具 schema 和检索组件集成。
- 当前演示默认 mock 模型，保证无 API Key 也可运行；`model_gateway/llm.py` 提供 LangChain `init_chat_model` 的 OpenAI adapter，启用时需配置 `langchain-openai` 所需密钥与模型。
- 不将模型输出当作可信指令；工具执行前再次做参数、角色、租户、审批检查。

## 5. Tool Calling 生命周期

```mermaid
flowchart TD
  A[Agent 请求工具] --> B[Registry 查找工具]
  B --> C{工具存在?}
  C -- 否 --> X[拒绝并记录]
  C -- 是 --> D[角色/租户/参数校验]
  D --> E{是否敏感动作?}
  E -- 是 --> F[创建人工审批]
  E -- 否 --> G[执行工具]
  F --> H{审批通过?}
  H -- 否 --> X
  H -- 是 --> G
  G --> I[审计与结果回传]
```

## 6. 可靠性设计

超时、重试、指数退避、熔断、幂等键、任务队列、checkpoint 和人工恢复应在真实外部工具接入时逐项实现。对非幂等动作（发送 offer、创建员工账号、发薪）必须使用业务幂等键并保存执行结果。
