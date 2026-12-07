# 001｜企业级 Agent 平台：项目目标与总体架构

## 1. 学习目标

本节定义整个项目要解决的问题、系统边界和总体架构。后续课程不是堆叠孤立的 Agent Demo，而是逐步构建一个支持多租户、可治理、可观测、可恢复和可部署的企业级 Agent 平台。

最终业务场景为 **Enterprise IT Incident Investigation & Response Platform**：接收 IT 告警或故障工单，组织多个专业 Agent 调查原因、检索知识、查询监控、提出修复方案，并在需要时等待人工审批后执行。

完成本节后，应能回答：

- 平台服务谁、解决什么业务问题？
- Agent、Tool、Workflow、Runtime、Scheduler 分别负责什么？
- 哪些状态必须持久化，哪些只存在于一次运行中？
- 如何避免把单体 Agent Demo 直接当作生产架构？

## 2. 业务范围与核心用例

### 2.1 典型流程

1. 用户或外部 ITSM 系统提交 Incident。
2. API 验证身份、租户和请求，创建 Task。
3. Scheduler 将待执行任务交给 Worker。
4. Runtime 加载固定版本的 Agent Definition。
5. Supervisor Agent 将任务分派给分析、知识检索、监控和修复 Agent。
6. Agent 通过受控 Tool Gateway 调用 ITSM、监控、CMDB 等系统。
7. 高风险修复进入 Human-in-the-loop 审批。
8. 执行结果、状态变更和审计事件持久化。
9. Observability 收集日志、指标、Trace、成本和质量数据。

### 2.2 第一版明确不做什么

- 不允许 Agent 绕过 Gateway 直接访问任意内部系统。
- 不把模型输出视为可信命令。
- 不在 HTTP 请求生命周期内执行长时间 Agent 工作。
- 不把 Redis 消息当作唯一业务状态。
- 不承诺任意外部副作用都能 exactly-once。
- 不把跨租户数据混入共享上下文或缓存。

## 3. 逻辑架构

```text
Client / ITSM
     |
     v
API & Identity
     |
     v
Application Services ---- PostgreSQL
     |                       |
     |                    Outbox
     v                       |
Agent Registry               v
     |                  Scheduler
     |                       |
     v                       v
Runtime <---------------- Worker
     |
     +---- LangGraph Workflow
     |
     +---- Tool Gateway ---- MCP / Enterprise Tools
     |
     +---- RAG / Knowledge
     |
     +---- Memory
     |
     +---- HITL
     |
     v
Audit + Observability
```

### 3.1 分层职责

| 层 | 主要职责 | 不应承担的职责 |
|---|---|---|
| API | 协议适配、认证入口、请求校验 | 长时间运行 Agent |
| Application | 用例编排、事务边界 | 直接实现模型推理 |
| Domain | 核心实体、状态规则 | 依赖 FastAPI/Redis |
| Persistence | ORM、Repository、迁移 | 决定业务工作流 |
| Scheduler | 排队、领取、重试、恢复 | 执行 Graph 业务逻辑 |
| Worker/Runtime | 构建上下文、执行 Graph | 作为唯一业务状态来源 |
| Tool Platform | 工具发现、授权、调用 | 无限制代理外部请求 |
| Knowledge/Memory | 检索知识、管理记忆 | 绕过租户与 ACL |
| Governance | HITL、安全、审计 | 只记录最终成功结果 |

## 4. 核心领域对象

- **Tenant**：数据与资源隔离边界。
- **AgentDefinition**：Agent 的逻辑定义。
- **AgentVersion**：不可变的发布版本。
- **AgentTask**：用户提交的业务任务。
- **TaskExecution**：一次完整执行生命周期。
- **TaskAttempt**：一次具体运行尝试。
- **RuntimeContext**：某次 Attempt 的运行依赖与身份上下文。
- **ToolDefinition**：可被授权调用的工具定义。
- **KnowledgeDocument / Chunk**：知识资产及其切片。
- **MemoryRecord**：按主体和作用域管理的记忆。
- **AuditEvent**：安全与业务操作证据。

不要把这些对象全部塞进一个 `Agent` ORM 表。它们有不同生命周期、并发语义和权限边界。

## 5. 关键架构决策

### 5.1 PostgreSQL 是业务状态权威来源

Task、Execution、Attempt、审批、租户、Registry 等关键状态以 PostgreSQL 为准。Redis Streams 用于异步消息传递。消息丢失或重复时，应能通过数据库状态和 Outbox 重新协调。

### 5.2 至少一次投递 + 幂等处理

Outbox Dispatcher 可能在消息已成功写入 Redis、但尚未将 Outbox 标记为已发布时崩溃。因此重复投递是正常情况。消费者必须基于稳定业务标识和数据库状态实现幂等，不应假设 exactly-once。

### 5.3 Agent Version 固定绑定

Task 创建时固定 `agent_version_id`。即使 Registry 默认版本更新，已创建 Task 的执行语义也不应悄悄改变。

### 5.4 外部副作用需要单独治理

发送邮件、重启服务、修改云资源等操作不能只依赖数据库事务。需要幂等键、操作记录、审批、超时后的结果核查和补偿策略。

## 6. 建议项目结构

```text
app/
├── api/
├── application/
├── domain/
├── database/
│   ├── models/
│   └── repositories/
├── registry/
├── runtime/
├── scheduler/
├── worker/
├── messaging/
├── tools/
├── knowledge/
├── memory/
├── workflows/
├── governance/
├── observability/
└── core/
tests/
migrations/
deploy/
docs/
```

后续章节会逐步创建这些目录，不要求在第一天一次性建完。

## 7. 非功能需求

- **可靠性**：任务状态可恢复，消息允许重复。
- **安全性**：身份可信、租户隔离、工具最小权限。
- **可观测性**：请求、Task、Execution、Attempt、Tool Call 可关联。
- **可扩展性**：API、Scheduler、Worker 可独立扩缩容。
- **可维护性**：接口清晰、依赖方向稳定、版本可追踪。
- **可测试性**：模型、工具、队列和数据库可替换为测试实现。

## 8. 验收标准

- [ ] 能画出 API → Task → Scheduler → Worker → Runtime 的主链路。
- [ ] 能解释 Task、Execution、Attempt 的区别。
- [ ] 能说明 PostgreSQL、Redis、Outbox 各自的职责。
- [ ] 能说明 Agent Version 为什么必须固定绑定。
- [ ] 能列出至少五个禁止 Agent 直接执行的高风险边界。

## 9. 下一节

下一节建立可复现的 Python 3.12 工程环境，锁定依赖并统一开发命令。
