# Enterprise Agent Platform：001–150 完整课程总目录

> **版本：** 1.0  
> **范围：** Phase 1–12  
> **总篇数：** 150 篇独立 Markdown 教程  
> **项目目标：** 构建企业级 AI Agent 平台（Enterprise Agent Platform）  
> **综合业务场景：** Enterprise IT Incident Investigation & Response Platform

---

## 一、课程定位与交付原则

本课程采用项目驱动方式，从基础工程设施逐步构建企业级 Agent 平台。每篇教程对应一个独立 Markdown 文件，使用全局连续编号 `001`–`150`。

### 统一技术方向

- Python 3.12
- LangChain 1.x、LangGraph
- FastAPI、Pydantic
- SQLAlchemy 2.x、Alembic
- PostgreSQL、Redis
- Vector Database、Embedding
- MCP SDK
- pytest
- Docker、Kubernetes
- OpenTelemetry

具体依赖版本以每个工程批次实际选定并验证的兼容版本为准，不把某个历史版本永久写死。

### 每篇教程的统一结构

1. 学习目标与适用场景
2. 核心概念与工作原理
3. 架构设计与模块边界
4. 数据模型 / 数据库设计（适用时）
5. Python 实现与建议文件路径
6. 与已有模块的集成方式
7. 异常处理、安全与生产注意事项
8. 测试设计与验收标准
9. 本节小结与下一节衔接

> 测试代码会按工程阶段集中补齐并实际运行。目录中的“测试设计与验收”不代表对应测试已经执行通过。

---

## 二、150 篇课程目录

## Phase 1：Project Foundation（001–015）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 001 | 企业级 Agent 平台：项目目标与总体架构 | 业务边界、核心场景、系统上下文、架构分层、技术选型 |
| 002 | Python 工程环境与依赖管理 | Python 3.12、uv、虚拟环境、依赖锁定、可复现开发环境 |
| 003 | 项目目录结构与工程规范 | 分层目录、模块边界、命名规范、配置与代码组织 |
| 004 | 配置管理与环境隔离 | Pydantic Settings、环境变量、开发/测试/生产配置、敏感配置管理 |
| 005 | 日志系统与应用启动基础 | 结构化日志、日志级别、Correlation ID、应用生命周期 |
| 006 | Docker Compose 与基础设施环境 | PostgreSQL、Redis、本地依赖编排、健康检查与持久化 |
| 007 | SQLAlchemy 2.x Async 数据访问基础 | AsyncEngine、AsyncSession、连接池、事务与生命周期 |
| 008 | Tenant 数据模型与多租户基础 | Tenant ORM、UUID、约束、索引、租户隔离基础 |
| 009 | Pydantic Schema 与数据校验 | Request/Response Schema、字段约束、序列化、边界校验 |
| 010 | Repository Pattern 与数据访问层 | Repository Protocol、实现类、查询封装、事务边界 |
| 011 | Service Layer 与业务逻辑组织 | Application Service、领域规则、依赖注入、异常边界 |
| 012 | FastAPI API 基础与依赖注入 | Router、Dependency、请求上下文、统一响应与错误处理 |
| 013 | Alembic 数据库迁移管理 | Migration、Revision、升级/回滚、Schema 演进 |
| 014 | pytest 测试体系与测试基础设施 | Fixtures、Async 测试、数据库隔离、单元与集成测试布局 |
| 015 | Docker 化、项目文档与基础验收 | Dockerfile、启动流程、README、配置说明、基础验收清单 |

## Phase 2：Agent Registry + Runtime（016–042）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 016 | Agent Registry + Runtime 总体架构 | Registry、Definition、Version、Task、Execution、Runtime 的关系 |
| 017 | Agent Definition：Agent 定义模型 | Agent 元数据、能力声明、配置结构、生命周期 |
| 018 | Agent Version：版本管理与不可变快照 | 版本号、发布状态、版本快照、兼容性与回滚 |
| 019 | Agent Registry：注册与查询服务 | 注册、查询、默认版本、状态校验、租户归属 |
| 020 | Agent Registry API 与应用服务 | Registry Service、API Schema、路由、权限边界 |
| 021 | Task Management：任务领域模型 | AgentTask、TaskStatus、任务输入输出、业务状态机 |
| 022 | Task Execution：执行记录模型 | TaskExecution、TaskAttempt、生命周期与实体边界 |
| 023 | 任务幂等与并发安全 | Idempotency Key、Request Hash、唯一约束、行锁与并发请求 |
| 024 | Task API、Service 与 Repository 集成 | 创建任务、查询任务、取消请求、事务控制 |
| 025 | Execution Management：执行生命周期 | 执行创建、Attempt 管理、重试边界、状态迁移 |
| 026 | Worker Lease 与执行所有权基础 | Lease、Owner、过期时间、续租、失联判断 |
| 027 | Heartbeat、Fencing Token 与执行安全 | 心跳、单调递增 Token、过期 Worker 防护、状态写入保护 |
| 028 | Runtime Context：运行上下文模型 | Identity、Agent、Model、Tool、Knowledge、Control、Resources |
| 029 | Runtime Context Builder 与资源管理 | Context Builder、Secret Resolver、AsyncExitStack、资源清理 |
| 030 | Runtime Context Snapshot 与安全边界 | Snapshot、可序列化字段、敏感数据排除、恢复边界 |
| 031 | Execution Engine：执行引擎架构 | Engine Protocol、Graph Registry、Graph Builder、执行入口 |
| 032 | LangGraph State 与 RuntimeContext 边界 | Graph State、输入输出 Schema、状态持久化边界 |
| 033 | Tool Gateway 与执行期授权 | 工具过滤、二次授权、参数校验、调用审计 |
| 034 | Execution Events 与 Streaming Adapter | 事件模型、流式输出、适配器、传输层解耦 |
| 035 | Timeout、Cancellation 与异常分类 | 超时、协作式取消、异常映射、失败分类 |
| 036 | State Manager：Checkpoint 与恢复 | Checkpointer、Thread/Execution 关联、恢复与版本兼容 |
| 037 | Scheduler Architecture：调度器总体架构 | Scheduler、Dispatcher、Queue、Worker、Recovery 职责 |
| 038 | Job Queue：Redis Streams 消息队列 | Stream、Consumer Group、ACK、Pending、消息模型 |
| 039 | Transactional Outbox：可靠事件发布 | Outbox 表、同事务写入、至少一次投递、幂等消费 |
| 040 | Outbox Dispatcher：领取、投递与重试 | SKIP LOCKED、Lease、Claim Generation、退避与恢复 |
| 041 | Worker Architecture：Worker 生命周期 | Worker Pool、Consumer Loop、执行上下文、资源管理 |
| 042 | Scheduler 完整性、审计服务与集成验收 | Claim、Lease、Retry、DLQ、Recovery、Audit Service、端到端整合 |

> Phase 2 的 2.9 Scheduler 详细学习顺序仍按既定的 2.9.1–2.9.15 展开；本总目录将相关主题归并到全局编号 037–042。正式编写时会保留小节编号映射，避免丢失已约定的 2.9 内容。

## Phase 3：Tool Platform + MCP（043–055）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 043 | Tool Platform 总体架构与设计原则 | Tool 生命周期、Registry、Gateway、Adapter、执行边界 |
| 044 | Tool Definition 与 Tool Schema | 工具元数据、JSON Schema、输入输出约束、版本 |
| 045 | Tool Registry：注册、发现与版本管理 | 注册、查询、启停、版本兼容、租户作用域 |
| 046 | Tool Adapter 与统一调用接口 | Protocol、适配器模式、超时、重试、错误归一化 |
| 047 | Tool Gateway：统一执行入口 | 参数验证、身份透传、授权、限流、执行结果封装 |
| 048 | Tool Permission 与 Policy Enforcement | Tool Scope、RBAC/ABAC 接入、最小权限、执行期校验 |
| 049 | MCP 协议与核心概念 | Host、Client、Server、Tools、Resources、Prompts、协议交互 |
| 050 | MCP Server：工具服务化 | Server 生命周期、Tool 暴露、Schema、错误与日志 |
| 051 | MCP Client：连接与调用管理 | Client Session、Transport、连接池、超时与断线恢复 |
| 052 | MCP Transport 与部署模式 | stdio、Streamable HTTP、进程边界、远程服务部署 |
| 053 | MCP 安全与信任边界 | 身份认证、授权、输入验证、Secret、服务端信任模型 |
| 054 | MCP 与内部 Tool Platform 集成 | MCP Adapter、Registry 同步、Gateway 复用、能力发现 |
| 055 | Tool Platform + MCP 综合实战与验收 | 多工具接入、权限验证、故障注入、集成测试与运维指标 |

## Phase 4：RAG + Knowledge Engineering（056–072）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 056 | RAG 总体架构与知识工程生命周期 | Ingestion、Indexing、Retrieval、Generation、Evaluation |
| 057 | Knowledge Source 与数据接入模型 | 数据源抽象、连接器、租户、权限与同步策略 |
| 058 | Document Processing 文档解析流水线 | PDF、Office、HTML、文本抽取、元数据与解析错误 |
| 059 | 文档清洗、规范化与质量控制 | 去噪、重复检测、编码处理、结构保留、质量评分 |
| 060 | Chunking：切分策略与边界设计 | 固定长度、递归、结构化切分、Overlap、语义边界 |
| 061 | Chunk Metadata 与文档版本管理 | Source ID、版本、页码、ACL、增量更新与删除 |
| 062 | Embedding 模型与向量化服务 | Embedding 接口、批处理、维度、模型版本与成本 |
| 063 | Vector Database 与索引设计 | Collection、Vector Index、距离度量、过滤与隔离 |
| 064 | Vector Search 与检索参数 | Top-K、阈值、Metadata Filter、召回率与延迟 |
| 065 | Keyword Search 与倒排检索 | BM25、词项分析、字段权重、关键词召回 |
| 066 | Hybrid Search 混合检索 | Dense/Sparse 融合、RRF、权重策略与去重 |
| 067 | Reranking：候选重排 | Cross-Encoder、候选集、重排延迟、效果权衡 |
| 068 | Query Understanding 与 Query Rewrite | 查询改写、扩展、意图识别、多查询检索 |
| 069 | Context Assembly 与 Prompt Grounding | 上下文组装、Token Budget、引用来源、冲突处理 |
| 070 | RAG 权限过滤与 Tenant Isolation | ACL Filter、文档授权、检索前后校验、防越权泄漏 |
| 071 | RAG Evaluation 与检索质量评估 | Recall、MRR、NDCG、Faithfulness、测试数据集 |
| 072 | Knowledge Pipeline 运维与 RAG 综合验收 | 增量索引、重建、失败恢复、监控、端到端案例 |

## Phase 5：Memory System（073–083）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 073 | Agent Memory 总体架构与记忆分类 | Working、Short-term、Long-term、Episodic、Semantic Memory |
| 074 | Conversation Memory 与短期上下文 | 会话历史、窗口策略、摘要、Token 控制 |
| 075 | Memory Data Model 与持久化设计 | Memory Record、Scope、Owner、Metadata、生命周期字段 |
| 076 | Long-term Memory 写入与提取 | 候选记忆、信息抽取、去重、可信度与写入策略 |
| 077 | Memory Retrieval 与相关性排序 | 语义检索、关键词检索、时间衰减、相关性融合 |
| 078 | Memory Consolidation 与摘要压缩 | 归并、冲突检测、摘要更新、遗忘与压缩 |
| 079 | Memory Lifecycle 与过期治理 | TTL、归档、删除、用户控制、数据保留策略 |
| 080 | Memory Security 与 Tenant Isolation | 记忆访问控制、敏感信息过滤、租户隔离 |
| 081 | Memory 与 RAG 的边界及协作 | 用户记忆、知识库、会话上下文的职责区分 |
| 082 | Memory 与 LangGraph Runtime 集成 | Checkpoint、Store、Thread、Runtime Context 集成 |
| 083 | Memory Evaluation、测试与综合实战 | 记忆准确率、召回评估、冲突场景、生命周期验收 |

## Phase 6：Workflow + Multi-Agent（084–098）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 084 | Workflow 与 Multi-Agent 总体架构 | Workflow、Graph、State Machine、Agent 协作边界 |
| 085 | LangGraph StateGraph 与节点设计 | State、Node、Edge、Reducer、Typed State |
| 086 | Conditional Routing 与动态流程 | 条件边、路由函数、循环、终止条件 |
| 087 | Workflow Persistence 与 Checkpoint | 持久化、恢复、重放、版本兼容 |
| 088 | Supervisor Agent 架构与职责 | 任务理解、规划、路由、委派、结果汇总 |
| 089 | SubAgent 设计与能力隔离 | 专业 Agent、输入输出契约、工具权限与上下文隔离 |
| 090 | Agent Handoff 与任务委派 | 任务描述、交接上下文、结果协议、失败回传 |
| 091 | Parallel Execution 与并行协作 | Fan-out/Fan-in、并发限制、结果聚合与取消 |
| 092 | Multi-Agent Shared State 与消息协作 | 共享状态、消息模型、冲突与一致性 |
| 093 | Planning、Task Decomposition 与执行策略 | 任务拆解、依赖图、计划验证、动态重规划 |
| 094 | Workflow Retry、Timeout 与 Fault Isolation | 节点重试、超时、隔离、补偿与恢复 |
| 095 | Human/Tool/Agent 混合工作流 | 工具节点、Agent 节点、审批节点与状态衔接 |
| 096 | Multi-Agent Observability 与 Trace | Agent Trace、节点事件、因果关联、成本归属 |
| 097 | Multi-Agent Evaluation 与质量治理 | 任务完成率、协作效率、工具正确性、回归评估 |
| 098 | Enterprise Incident Workflow 综合实战 | Supervisor、分析/知识/监控/修复 Agent 协作 |

## Phase 7：Human-in-the-loop（099–107）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 099 | HITL 总体架构与介入场景 | 人工审批、人工补充、人工接管、风险分级 |
| 100 | Interrupt 与 Workflow 暂停机制 | 中断点、持久化状态、等待人工决策 |
| 101 | Approval Request 数据模型与 API | 审批单、审批人、状态、期限、幂等操作 |
| 102 | Approval Policy 与风险分级 | 风险规则、审批门槛、多级审批、策略配置 |
| 103 | Resume 与人工决策恢复 | 决策输入、状态恢复、重复提交与过期处理 |
| 104 | Human Override 与人工接管 | 修改计划、拒绝执行、转人工处理、责任记录 |
| 105 | HITL 安全、审计与通知 | 审批权限、不可抵赖记录、通知与提醒 |
| 106 | HITL 与 LangGraph / Scheduler 集成 | Interrupt、Checkpoint、Resume、Worker 交接 |
| 107 | HITL 综合案例与验收 | 高风险修复审批、拒绝/超时/重复审批测试 |

## Phase 8：Security + Governance（108–118）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 108 | Agent Security 总体威胁模型 | 信任边界、攻击面、资产、威胁与安全基线 |
| 109 | Authentication 与 Identity Context | 用户身份、服务身份、Token 验证、可信上下文 |
| 110 | RBAC：角色与权限模型 | Role、Permission、Resource、Action、授权关系 |
| 111 | ABAC 与 Policy Engine | 属性策略、上下文决策、策略组合与解释 |
| 112 | Tenant Isolation 与数据访问治理 | 行级隔离、查询约束、缓存隔离、对象归属 |
| 113 | Tool / Agent 执行权限治理 | 最小权限、委派权限、权限衰减、二次校验 |
| 114 | Secret Management 与密钥轮换 | Secret Resolver、KMS/Vault 接入、轮换与泄漏防护 |
| 115 | Prompt Injection 与内容安全 | 不可信输入、检索内容隔离、工具调用防护 |
| 116 | Data Governance 与隐私保护 | 数据分类、脱敏、保留期限、删除与导出 |
| 117 | Audit Trail 与合规审计 | 操作事件、主体/客体、因果链、审计不可篡改 |
| 118 | Security Testing 与治理验收 | 越权、跨租户、注入、密钥泄漏与安全回归 |

## Phase 9：Observability（119–126）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 119 | Observability 总体架构 | Logs、Metrics、Traces、Events、关联模型 |
| 120 | Structured Logging 与 Correlation | 结构化日志、Trace ID、Tenant/Task/Execution 关联 |
| 121 | Metrics 与 Prometheus 指标设计 | Counter、Gauge、Histogram、业务与系统指标 |
| 122 | Distributed Tracing 与 OpenTelemetry | Span、Context Propagation、跨服务追踪 |
| 123 | LLM / Agent Observability | Prompt、Model Call、Token、Tool、Graph 节点追踪 |
| 124 | Evaluation、质量与回归监控 | 离线评测、在线评测、反馈、质量门禁 |
| 125 | Cost、Latency 与 Reliability Monitoring | Token 成本、延迟分位数、错误率、SLO/告警 |
| 126 | Dashboard、Alerting 与故障排查 | 看板、告警路由、Runbook、Incident Debugging |

## Phase 10：Production Deployment（127–134）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 127 | Production Architecture 与部署拓扑 | API、Scheduler、Worker、数据库、队列的生产部署 |
| 128 | Docker 镜像构建与安全基线 | 多阶段构建、非 root、镜像瘦身、漏洞扫描 |
| 129 | Kubernetes Workload 与配置管理 | Deployment、StatefulSet、ConfigMap、Secret、Probe |
| 130 | Worker Scaling 与资源治理 | HPA、队列深度、并发配额、CPU/Memory 限制 |
| 131 | CI/CD 与自动化交付 | Build、Test、Scan、Artifact、Deploy、Rollback |
| 132 | Database / Redis 生产运维 | 备份、恢复、迁移、连接池、持久化与高可用 |
| 133 | High Availability、Disaster Recovery 与升级 | 故障域、恢复目标、滚动升级、兼容性与回滚 |
| 134 | Production Readiness Review 与上线验收 | 安全、性能、容量、监控、Runbook、上线门禁 |

## Phase 11：Enterprise Integration（135–141）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 135 | Enterprise Integration 总体架构 | 集成边界、适配器、身份传递、错误与数据契约 |
| 136 | Enterprise API 与系统连接器 | REST API、SDK、连接配置、限流与重试 |
| 137 | SSO、OAuth2 与企业身份集成 | OIDC、OAuth2、服务账号、身份映射 |
| 138 | Webhook 与事件驱动集成 | 签名验证、幂等、重放保护、事件订阅 |
| 139 | ITSM / CMDB / Monitoring 系统集成 | Incident、Asset、Alert、Change、Knowledge 数据映射 |
| 140 | Enterprise Messaging 与异步集成 | 消息契约、事件版本、死信、顺序与重复处理 |
| 141 | Integration Governance 与综合验收 | 连接器生命周期、凭据治理、审计、契约测试 |

## Phase 12：Integrated Project（142–150）

| 编号 | 教程标题 | 核心内容 |
|---:|---|---|
| 142 | 综合项目需求分析与领域建模 | IT Incident 场景、角色、用例、领域对象与验收目标 |
| 143 | 综合平台架构与工程骨架整合 | 模块边界、部署拓扑、配置、依赖与集成方案 |
| 144 | Incident Intake 与 Agent Task 全链路 | 告警/工单接入、任务创建、幂等、租户与调度 |
| 145 | Supervisor 与专业 Agent 协作实现 | Incident Analysis、Knowledge、Monitoring、Remediation Agent |
| 146 | RAG、Memory 与 MCP 工具链整合 | 知识检索、记忆读写、监控/ITSM 工具调用 |
| 147 | HITL 修复审批与安全执行 | 风险判定、审批、Resume、修复执行与回滚边界 |
| 148 | Audit、Observability 与运营治理整合 | 审计链、Trace、Metrics、成本、质量与运营看板 |
| 149 | 端到端测试、故障注入与性能验证 | E2E、并发、恢复、权限、超时、容量与回归 |
| 150 | 最终部署、运行手册与项目验收 | Docker/Kubernetes 部署、Runbook、演示场景、最终验收 |

---

## 三、全局批次计划（10 批）

每批 15 篇，便于分段编写、检查和交付。批次边界按全局编号固定；Phase 边界与批次边界不要求完全重合。

| 批次 | 全局编号 | 覆盖范围 |
|---|---|---|
| Batch 00 | 目录 | 本文件：001–150 总目录与编号冻结 |
| Batch 01 | 001–015 | Phase 1：Project Foundation |
| Batch 02 | 016–030 | Phase 2：Agent Registry + Runtime（上） |
| Batch 03 | 031–045 | Phase 2（下）+ Phase 3（开头） |
| Batch 04 | 046–060 | Phase 3（后续）+ Phase 4（开头） |
| Batch 05 | 061–075 | Phase 4（后续）+ Phase 5（开头） |
| Batch 06 | 076–090 | Phase 5（后续）+ Phase 6（开头） |
| Batch 07 | 091–105 | Phase 6（后续）+ Phase 7 |
| Batch 08 | 106–120 | Phase 7（收尾）+ Phase 8 + Phase 9（开头） |
| Batch 09 | 121–135 | Phase 9（收尾）+ Phase 10 + Phase 11（开头） |
| Batch 10 | 136–150 | Phase 11（收尾）+ Phase 12 综合案例 |

---

## 四、工程文件与命名规范

建议最终 ZIP 采用以下目录：

```text
Enterprise-Agent-Platform/
├── README.md
├── 00-Course-Catalog/
│   └── 000_001-150-course-catalog.md
├── Phase-01-Project-Foundation/
│   ├── 001_project-goals-and-architecture.md
│   └── ...
├── Phase-02-Agent-Registry-Runtime/
│   ├── 016_agent-registry-runtime-architecture.md
│   └── ...
├── Phase-03-Tool-Platform-MCP/
├── Phase-04-RAG-Knowledge-Engineering/
├── Phase-05-Memory-System/
├── Phase-06-Workflow-Multi-Agent/
├── Phase-07-Human-in-the-loop/
├── Phase-08-Security-Governance/
├── Phase-09-Observability/
├── Phase-10-Production-Deployment/
├── Phase-11-Enterprise-Integration/
└── Phase-12-Integrated-Project/
```

文件名规则：

```text
NNN_short-kebab-case-title.md
```

例如：

```text
001_enterprise-agent-platform-goals-and-architecture.md
016_agent-registry-runtime-architecture.md
150_final-deployment-and-acceptance.md
```

---

## 五、目录冻结与变更规则

1. 全局编号固定为 `001`–`150`，不因批次调整而重排。
2. 每篇教程独立成文；不以一个大文件代替多篇教程。
3. 若发现必须补充的知识点，优先放入对应教程，不随意新增编号。
4. 若确实需要新增独立教程，先说明原因、影响范围与编号调整方案，再经确认后修改目录。
5. 代码示例必须标明项目相对路径，并说明与已学模块的依赖关系。
6. 对简化示例、占位实现和生产实现的差异必须明确标注。
7. 每批完成后核对编号连续性、文件数、内部链接和依赖关系。
8. 最终 ZIP 必须检查压缩包可打开、150 篇教程文件齐全，且目录与实际文件一致。

## 六、最终验收标准

- [ ] 存在 001–150 全部 150 篇独立 Markdown 教程
- [ ] 每篇教程归属正确 Phase，文件命名符合规范
- [ ] README 与课程总目录完整
- [ ] 章节引用、路径和技术名词保持一致
- [ ] 代码示例明确标识教学示例、占位实现或可运行实现
- [ ] 测试章节与实际测试结果区分清楚
- [ ] ZIP 可正常解压，内部文件数量与目录一致
- [ ] 对未实际运行的代码，不宣称测试通过或生产可用

---

**目录状态：** Batch 00 总目录初稿。  
**下一步：** 审核并冻结 001–150 编号，然后开始 Batch 01（001–015）。
