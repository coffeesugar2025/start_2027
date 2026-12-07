# 098 Enterprise Incident Workflow 综合实战

> 所属：Workflow + Multi-Agent；批次：Batch 07；依据冻结课程目录编写。

## 1. 学习目标与适用场景

本节围绕 **Enterprise Incident Workflow 综合实战** 展开，覆盖范围为：Supervisor、分析/知识/监控/修复 Agent 协作。学习重点不是记住某个框架 API，而是理解该能力在企业级 Agent 平台中的业务边界、运行时边界、数据边界和运维边界。完成后应能解释其输入输出契约，画出主要组件交互，并设计可重复执行的验收测试。

该能力服务于 Enterprise IT Incident Investigation & Response 场景：平台接收事件后，需要在多租户环境下安全地分析、检索证据、调用工具、等待审批、执行受控操作，并留下可追踪的审计记录。

## 2. 核心概念与设计原则

首先明确三个问题：**谁发起、谁拥有状态、谁有权产生副作用**。用户、Agent、Worker、外部系统和人工审批者不是同一种主体。身份上下文应由可信入口建立并在服务间受控传播；Agent 输出的文本不能提升自身权限；外部系统返回的数据也不能覆盖平台策略。

其次区分控制面与执行面。控制面负责定义、策略、调度、版本、审批和观测；执行面负责一次具体运行。长时间执行必须具有超时、取消、恢复和幂等策略。任何可持久化对象都要定义唯一标识、租户归属、状态和版本。

本节需要特别考虑：Supervisor、分析/知识/监控/修复 Agent 协作。这些要素应映射为独立模块或清晰的接口，而不是依赖全局变量或隐式上下文。

## 3. 系统架构与职责边界

```text
API / Event Consumer
        |
Application Service
        |
Domain Contract + Policy Engine
        |
Runtime / Workflow / Connector
        |
Repository / Queue / External System
        |
Audit + Logs + Metrics + Traces
```

职责划分：

- **Domain**：状态、规则、实体、值对象和错误类型。
- **Application**：组织用例、事务边界、授权调用和事件发布。
- **Runtime**：执行图、Agent、工具或集成流程，管理超时和取消。
- **Infrastructure**：数据库、队列、身份提供方、外部 API 和遥测后端。
- **Governance**：租户隔离、策略、审批、审计、数据保留和发布门禁。

不要让基础设施对象泄漏到领域层；不要让业务规则散落在 API Router；不要在数据库事务中等待模型推理或远程 HTTP 请求。

## 4. 数据模型与状态流转

对需要持久化的对象，至少考虑：主键、tenant_id、owner/actor、状态、schema_version、created_at、updated_at、expires_at（适用时）和关联 ID。状态更新应采用条件更新或乐观锁，避免并发请求覆盖终态。跨服务事件应包含 event_id、schema_version、aggregate_id、occurred_at 和 correlation_id。

推荐流程：

1. 接收请求并验证 Schema、签名或身份。
2. 从可信上下文解析 tenant 与 principal。
3. 加载当前策略、资源定义和固定版本。
4. 检查权限、预算、风险等级与幂等键。
5. 执行操作并产生结构化事件。
6. 持久化业务结果，再确认消息或推进游标。
7. 失败时分类为可重试、永久失败、结果未知或需要人工处理。

对于不可逆副作用，采用审批、二次确认、幂等键、补偿或安全停止；不要把“请求超时”直接等同于“远端没有执行”。

## 5. Python 实现示例

下面示例展示本节关键边界。它是教学用接口片段，外部服务、框架和云资源需要在真实环境中配置后才能运行。

```python
incident = await intake.create(payload)
plan = await supervisor.plan(incident)
findings = await asyncio.gather(
    analysis_agent.run(plan.analysis), knowledge_agent.run(plan.knowledge),
    monitoring_agent.run(plan.monitoring))
return await supervisor.synthesize(incident, findings)
```

建议实现位置：领域契约放在 `app/domain/`，用例放在 `app/services/`，外部适配器放在 `app/infrastructure/`，API 和 Worker 只负责入口与生命周期。依赖版本应通过项目锁文件固定，并在 CI 中验证。

## 6. 与平台其他模块的集成

本节能力需要与 Task、TaskExecution、TaskAttempt、RuntimeContext 和 Observability 建立稳定关联。执行上下文至少包含可信的 tenant、actor、权限范围、trace context、deadline 和资源预算。恢复执行时重新解析当前权限；历史 Checkpoint 不能作为永久授权凭证。

若通过队列异步执行，采用 Outbox/Inbox 或等效机制保证业务状态与事件发布的一致性。消费者应幂等处理重复消息；只有业务结果提交后才确认消息。若对接第三方系统，使用 Connector Adapter 封装协议差异，并对请求/响应进行 Schema 校验。

## 7. 安全、可靠性与运维要求

至少建立以下控制：

- 最小权限和租户范围约束；
- Secret 外置、短期凭证和轮换；
- 请求签名/身份校验及重放保护（适用时）；
- 超时、限流、并发上限和熔断；
- 幂等键、重试上限、死信与人工恢复；
- 敏感字段脱敏和审计留痕；
- 结构化日志、指标、Trace 与告警；
- 数据保留、删除和备份恢复策略。

运行指标应区分业务成功率与 HTTP 接收成功率，跟踪队列等待、执行耗时、重试率、人工等待时间、外部依赖错误率和单位任务成本。高基数标识放入日志或 Trace，不放入 Metrics 标签。

## 8. 测试设计

测试按层次组织：

1. **Unit**：领域状态机、策略决策、Schema、错误分类和幂等逻辑。
2. **Integration**：数据库事务、队列 ACK、外部适配器、身份映射和审计写入。
3. **End-to-End**：从 API/事件入口到最终状态，验证跨模块关联。
4. **Failure/Chaos**：超时、断网、Worker 崩溃、重复消息、依赖不可用和恢复。
5. **Security**：跨租户、越权、Secret 泄漏、伪造身份和不可信内容输入。

测试必须断言最终持久化状态和副作用次数，不能只断言函数返回值。外部依赖测试应使用可控容器或契约测试；未运行的环境测试应明确标记为未执行。

## 9. 验收标准

- 模块边界、数据所有权和执行入口清晰。
- 所有持久化状态有合法状态迁移和并发保护。
- 身份、租户、权限和版本信息贯穿调用链。
- 失败分类、超时、取消、重试与恢复策略明确。
- 正常、异常、安全和恢复路径均有测试。
- 日志、指标、Trace 与审计能够关联同一业务任务。
- 文档区分教学代码、可运行实现和生产环境依赖。

## 10. 本节小结

本节完成 **Enterprise Incident Workflow 综合实战** 的工程化设计框架。落地时先建立可测试的领域契约，再接入基础设施，最后通过端到端与故障测试验证系统行为。下一篇将在本节建立的边界上继续推进课程链路。
