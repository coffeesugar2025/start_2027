# 系统总体架构

## 1. 架构原则

- **业务与智能分离**：业务规则由 Service/Domain 实施，LLM 不直接拥有数据库写权限。
- **工具最小权限**：Agent 只能调用注册且授权的工具。
- **人工决策优先**：影响员工重大利益的决定不能由模型自动完成。
- **可替换基础设施**：数据库、向量库、模型供应商和外部 HR 系统采用 adapter。
- **可追踪**：每次 Agent 执行具有 trace_id，并记录必要审计事件。

## 2. 逻辑分层

1. Presentation：Vue 3 / TypeScript。
2. API：FastAPI、请求校验、身份上下文、限流（生产扩展）。
3. Application：用例服务、权限策略、审批编排。
4. Agent Runtime：Supervisor、专业 Agent、LangGraph、模型路由。
5. Knowledge & Context：RAG、Memory、Skills、MCP Tools。
6. Domain：员工、招聘、假勤、入职、绩效、培训、离职。
7. Infrastructure：PostgreSQL、Redis、对象存储、向量数据库、外部系统。
8. Governance：审计、可观测、评估、安全策略。

## 3. 部署架构

```mermaid
flowchart LR
  U[HR / Manager / Employee] --> V[Vue 3 Web]
  V -->|HTTPS / JSON| API[FastAPI]
  API --> AUTH[Identity + RBAC]
  API --> APP[Application Services]
  APP --> G[LangGraph Runtime]
  G --> S[Supervisor]
  S --> A1[Recruitment Agent]
  S --> A2[Employee Agent]
  S --> A3[Attendance Agent]
  S --> A4[Learning Agent]
  S --> A5[Performance Agent]
  G --> RAG[RAG Retrieval]
  G --> MEM[Memory]
  G --> MCP[MCP / Tool Gateway]
  MCP --> HRIS[HRIS / ATS / Calendar Adapters]
  APP --> PG[(PostgreSQL)]
  MEM --> REDIS[(Redis)]
  RAG --> VDB[(Vector Store)]
  API --> OBS[Tracing / Audit / Evaluation]
```

## 4. 运行时交互

```mermaid
sequenceDiagram
  participant User
  participant Vue
  participant API as FastAPI
  participant Graph as LangGraph
  participant Sup as Supervisor
  participant Agent as HR Agent
  participant RAG
  User->>Vue: 提交 HR 问题
  Vue->>API: POST /api/v1/chat
  API->>API: 身份、租户、权限校验
  API->>Graph: invoke(state)
  Graph->>Sup: 意图分类与路由
  Sup->>Agent: 委派任务
  Agent->>RAG: 检索制度依据
  RAG-->>Agent: 文档片段与来源
  Agent-->>Graph: 结构化结果
  Graph-->>API: answer + citations + trace
  API-->>Vue: ChatResponse
```

## 5. 关键边界

- 前端不直接访问数据库。
- Agent 不绕过 API 和业务服务写入核心业务数据。
- RAG 检索必须在生产环境加入 tenant_id、document_acl、classification 过滤。
- MCP Server 需要身份认证、工具 schema 校验、速率限制和审计。
- 演示版 API 使用 Header 身份模拟，仅供本地开发；生产必须替换为 OIDC/JWT 验证。
