# Enterprise Agent Platform

企业 IT 故障调查与智能响应平台。当前版本 `v0.11.0` 在 v0.2.0 的安全加固基础上接入真实 LangChain Agent 运行路径：Supervisor 结构化规划、Log/DB/Infra 专业 SubAgent、只读工具调用、并行调查、结构化根因分析和审批边界。

> **安全边界：** 所有调查工具目前仍是演示适配器（mock data）；真实模型路径可通过 OpenAI API 启用，但不会因此自动接入真实企业日志/数据库/基础设施。Agent 工具均为只读。审批通过仍只标记为 `approved_for_manual_execution`，不执行生产修复。此版本是工程学习/验证基线，不应未经安全评审直接接入生产系统。


## v0.11.0 — 企业业务系统集成

- 新增 tenant-scoped Inventory / Sales Order API。
- 条件库存预留、订单幂等、事务性 Outbox、RBAC 与审计。
- MCP Tool Gateway 新增 tenant-scoped 只读库存和订单查询工具。

## v0.10.0 — Docker、Kubernetes 与 CI/CD


- **默认拒绝：** `SANDBOX_ENABLED=false`；执行能力未启用时拒绝运行。
- **镜像供应链：** 启用时强制使用 SHA-256 digest 固定的 Python 镜像；使用 `--pull=never`，不自动拉取镜像。
- **执行隔离：** 仅支持 Python 源码，通过 stdin 传入，不使用 shell，不接受任意 Docker 参数或宿主机路径。
- **容器硬化：** 无网络、只读 rootfs、drop all capabilities、no-new-privileges、非 root 用户、CPU/Memory/PID 限制、受限 tmpfs。
- **资源治理：** 源码长度、执行时间、输出长度限制；超时后通过 cidfile 尝试终止容器。
- **审计与观测：** 记录固定 operation/outcome 指标和执行完成日志，不记录源码正文。
- **测试边界：** 自动化测试只验证拒绝策略、配置和 Docker 命令参数；未在本轮启动真实 Docker 容器。

详细威胁模型、配置和生产升级要求见 `docs/sandbox-security.md`。

启用前必须使用可信 Registry 中经扫描/签名的不可变 digest：

```dotenv
SANDBOX_ENABLED=true
SANDBOX_IMAGE=registry.example.com/agent-python@sha256:<64-hex-digest>
SANDBOX_TIMEOUT_SECONDS=10
SANDBOX_MEMORY_LIMIT=256m
SANDBOX_CPU_LIMIT=1.0
SANDBOX_PIDS_LIMIT=64
SANDBOX_OUTPUT_LIMIT_BYTES=65536
```

当前执行器是服务端内部能力，没有直接注册给 Agent Tool Registry；接入前仍需补齐 `sandbox:execute` 权限、租户配额、审批策略、速率限制和完整审计。Docker 容器不是绝对安全边界，高风险多租户生产环境应采用独立执行节点并评估 gVisor/Kata。

### v0.11.0 本轮验证

- `python -m compileall -q app migrations tests`：通过。
- `python -m pytest -q -ra`：46 passed，7 skipped。
- 7 项跳过项仍需真实 LangGraph / PostgreSQL 环境；本轮没有 Docker daemon，因此没有真实容器隔离验收。
- Docker 镜像 digest、网络隔离、资源上限、超时 kill 需要在隔离测试节点验证。

## v0.8.0 — Observability 工程化接入

- **统一上下文：** API 接收并校验 `X-Request-ID` 与 W3C `traceparent`，响应返回关联 Header；日志关联 Request / Trace / Span / Task / Run ID。
- **跨进程 Trace：** 异步任务保存创建请求的 `request_id` 与 `traceparent`，Worker 恢复父 Trace 上下文，任务执行不再成为不可关联的观测断点。
- **关键 Span：** 覆盖 HTTP Request、Worker Task、Agent Graph、LLM Supervisor / Specialist / Synthesis、RAG SOP Retrieval、Memory Retrieval、MCP Tool。
- **Metrics：** `/metrics` 输出 Prometheus exposition，包括 HTTP 请求数/耗时、Span 成功/失败/耗时、Worker 任务终态、MCP 工具调用；Histogram 提供 bucket，支持 P95/P99 计算。
- **OTel 可选导出：** 安装 `.[observability]` 后，设置 `OTEL_ENABLED=true` 将 Trace 与 Metrics 通过 OTLP/HTTP 发往 Collector。Exporter 不可用时应用继续运行并记录错误。
- **监控栈：** `observability` Compose profile 增加 OpenTelemetry Collector、Prometheus、Tempo、Grafana；含初始 Dashboard 和 HTTP 5xx / P95 延迟告警规则。
- **数据库迁移：** `d2e7f9a1b3c5_observability_trace_context` 为 `agent_tasks` 增加 `request_id`、`traceparent`，支持异步任务跨进程关联。
- **隐私与标签治理：** 结构化日志不记录 Prompt/业务描述/Token 等敏感字段；Metrics 标签采用固定白名单，拒绝 task_id、user_id 等高基数标签。

### 启用观测栈

```bash
# 安装 OpenTelemetry SDK / OTLP HTTP exporters
uv sync --extra dev --extra observability

# .env 中启用 OTLP；endpoint 使用 Collector base URL，不带 /v1/traces
OTEL_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
OTEL_SAMPLE_RATIO=1.0

# 启动基础平台与可选观测栈
docker compose up --build -d
docker compose --profile observability up -d
```

访问：API `http://localhost:8000/metrics`，Prometheus `http://localhost:9090`，Tempo `http://localhost:3200`，Grafana `http://localhost:3000`。Grafana 使用部署方配置的管理员凭据；不要在生产环境使用默认凭据。

### v0.8.0 验证边界

- 单元/API/模拟 Worker：`39 passed`（包含 Trace Context、请求 Header、跨进程任务 Envelope、指标标签白名单、Histogram exposition、脱敏和 Span 成功/异常测试）。
- `7 skipped`：真实 LangGraph / PostgresSaver / 专用 PostgreSQL 测试因当前构建环境缺少依赖或 `TEST_POSTGRES_URL` 而跳过；不代表这些集成已验收。
- 本次没有 Docker daemon，未启动 Collector、Prometheus、Tempo、Grafana；Compose 服务连通性、真实 OTLP 导出与仪表盘加载仍需在具备 Docker 的环境验证。
- 当前构建环境未安装 OpenTelemetry SDK，因此真实 OTLP SDK/exporter 运行链路未在本轮执行；不将本地自定义 `/metrics` 测试等同于 Collector 验收。

详细设计见 `docs/observability.md`。

## v0.7.0 — Phase 4.2 Runtime Resource Governance

- **Priority-aware scheduling：** 异步任务接受 `priority`（-10 至 10），Worker 按优先级降序、同优先级 FIFO 领取。
- **Global / tenant concurrency：** PostgreSQL 单例协调行串行化 Claim 决策，实施全局和租户级活跃任务上限。
- **Task deadline：** 任务级 Deadline 在 LangGraph 节点边界检查；OpenAI 请求 Timeout 不超过任务剩余时间。
- **Token budget：** 模型调用前估算输入 Token 并预留输出预算，调用后按供应商 usage metadata 核算；小预算任务自动降低单次输出上限。
- **Usage / cost ledger：** 新增 `agent_usage_records`，逐次记录模型调用 Token，聚合到 AgentTask。只有显式配置模型价格后才计算估算美元成本。
- **Task API：** 状态接口返回 priority、token budget、input/output/total tokens 和 estimated cost。
- **Migration：** 新增 `c8f1a2d4e6b0_runtime_resource_governance`。
- **Learning Notebook：** `tutorials/phase_4_2_runtime_resource_governance.ipynb`，包含架构讲解、源码导航、实验和思考题。
- 详细设计和限制见 `docs/runtime-governance.md`。

### v0.7.0 本轮验证记录

- `python -m compileall -q app migrations tests scripts`：通过。
- `python -m pytest -q -ra`：33 passed，7 skipped。
- SQLite `alembic upgrade head`：通过；`alembic check`：`No new upgrade operations detected`。
- Docker Compose YAML：解析通过。
- Ruff：当前环境未安装，未执行。
- Docker / 真实 PostgreSQL 并发验收：当前环境未执行；SQLite 结果不能代替 PostgreSQL `FOR UPDATE` 验收。
- 真实 LangGraph callback usage 透传与 OpenAI usage metadata：未执行真实模型调用，需在配置好模型密钥的受控环境验证。

### Runtime governance configuration

```dotenv
RUNTIME_MAX_CONCURRENT_TASKS=8
RUNTIME_MAX_CONCURRENT_TASKS_PER_TENANT=3
RUNTIME_TASK_TIMEOUT_SECONDS=300
AGENT_TASK_TOKEN_BUDGET=20000
AGENT_MAX_OUTPUT_TOKENS=2048
# Configure only after verifying the model's current price card.
OPENAI_INPUT_COST_PER_1K_USD=
OPENAI_OUTPUT_COST_PER_1K_USD=
```

异步提交可覆盖优先级和 Token Budget：

```json
{
  "service_name": "order-service",
  "description": "Checkout requests are timing out",
  "priority": 5,
  "token_budget": 8000
}
```

**资源治理边界：** Prompt Token 预估基于字符长度，不是 tokenizer 精确计数；属于 best-effort 应用层预算保护，不是供应商硬账单上限。成本价格必须由运维人员根据当前模型价格卡配置。SQLite 不提供跨进程 `FOR UPDATE` 语义。优先级 Aging、精确 Tokenizer、Prometheus P95/P99 和同步 API 的持久化 Usage Ledger 尚未实现。

## v0.6.2 — Phase 4.1 Worker 进程级 SIGKILL 演练（历史版本）

- Worker Lease 回收时检查有效最大尝试次数；耗尽重试预算的过期任务进入 `failed`，已请求取消的过期任务进入 `cancelled`。
- Fencing Token 阻止过期 Worker 续租或写入重试状态。
- 保留真实 PostgreSQL + LangGraph Checkpointer 跨进程崩溃恢复测试，使用同一 `thread_id` 验证已完成节点不重复执行。
- 新增 Lease 接管与 Fencing、真实 `SKIP LOCKED` 行锁竞争、Worker 子进程 SIGKILL 测试。
- v0.6.2 验证曾得到 `27 passed, 5 skipped`；真实 PostgreSQL / LangGraph 故障演练仍需在专用环境执行，不能把 SQLite / Mock 测试当作真实故障验收。
- 详细步骤见 `docs/runtime-reliability.md`。

## v0.4.0 本阶段新增

- **MCP Tool Gateway：** 增加 allowlist + capability policy gateway，统一管理 Log / DB / Infra 只读工具；LangChain Agent 的工具包装器通过同一个 gateway facade 调用。
- **标准 MCP Server：** `app.mcp_server` 使用 FastMCP 暴露只读工具，可通过 stdio 接入支持 MCP 的外部客户端；服务进程的 tenant 和 service allowlist 由环境变量固定，不接受模型传入 tenant。
- **RAG Knowledge Service：** 文档上传、chunking、tenant/service ACL、引用元数据和检索 API；默认使用离线 lexical retrieval，可配置 OpenAI dense embeddings + hybrid scoring。
- **Knowledge citations：** SOP 检索结果携带 document/chunk/source/score 引用，进入最终 Incident findings。
- **Incident Memory：** 每次故障调查自动保存租户隔离的历史事件摘要、根因、证据和建议；后续同租户、同服务故障可检索历史经验。
- **数据库迁移：** 新增 `knowledge_chunks` 和 `incident_memories` 两张表。

> 当前 Agent 通过进程内 Gateway Facade 调用策略受控工具；独立 MCP Server 提供标准 MCP 协议入口，便于外部 MCP 客户端复用。远程 MCP Client / OAuth delegation 尚未接入本 API 进程，不能把 stdio server 当成已完成的多租户公网 MCP 服务。

- **真实模型运行路径：** `AGENT_MODE=openai` 时使用 `langchain-openai` 的 `ChatOpenAI`；配置模型名、温度、超时和重试次数。
- **Supervisor：** 使用结构化输出 `SupervisorPlan` 选择需要的专业 Agent，并给出调查重点。
- **专业 SubAgent：** Log Agent、Database Agent、Infrastructure Agent 使用 LangChain `create_agent`，每个 Agent 只暴露自己的只读工具。
- **工具范围约束：** 工具通过服务端闭包绑定本次 Incident 的 `service_name` 和必要上下文，不允许模型把工具参数改成任意服务或任意查询。
- **并行工作流：** LangGraph 将选定的专业 Agent 与 SOP 检索并行执行，再汇总。
- **结构化输出：** Pydantic `SupervisorPlan`、`AgentFinding`、`IncidentAnalysis` 约束 Agent 之间的数据契约。
- **失败处理：** 模型配置缺失返回 503；Agent 执行失败返回 502；不将底层供应商异常直接暴露给客户端。
- **可追踪性：** 图调用附带 run ID、request ID 和业务 tags；异步 Worker 路径已通过 LangChain usage callbacks 采集 Token，并将配置价格下的估算成本写入 Usage Ledger。
- **安全策略继承：** Phase 1 的 OIDC/JWT、租户隔离、RBAC、审批动作签名和审计机制保持不变。

## 架构

```text
Incident API
  |-- authenticated Principal / tenant / RBAC
  v
Incident Service
  v
LangGraph StateGraph
  |
  +--> Supervisor (structured plan)
  |       |-- select log specialist
  |       |-- select database specialist
  |       |-- select infrastructure specialist
  |
  +--> tenant-scoped RAG + incident memory retrieval
  +--> parallel fan-out
  |       |-- Log Agent -------- read_service_logs (read-only)
  |       |-- DB Agent --------- read_database_metrics (read-only)
  |       |-- Infra Agent ------ read_infrastructure_health (read-only)
  |       |-- SOP retrieval ---- search_sop (read-only)
  |
  +--> Synthesis (structured IncidentAnalysis + cited knowledge + historical context)
  +--> Report builder
  v
IncidentRun + Approval + AuditEvent (PostgreSQL / SQLite)
  |
  v
Human approval gate (no production executor)
```

### Agent 职责边界

| 角色 | 职责 | 可用工具 | 禁止事项 |
|---|---|---|---|
| Supervisor | 选择调查专家、制定调查重点 | 无 | 不直接操作外部系统 |
| Log Agent | 分析应用日志证据 | 只读日志摘要 | 不改日志、不访问其他服务 |
| DB Agent | 分析数据库连接池与慢查询指标 | 只读 DB 指标 | 不执行 SQL 写操作 |
| Infra Agent | 分析 CPU、内存、Pod 和部署状态 | 只读基础设施健康信息 | 不重启、不扩缩容、不发布 |
| Synthesis | 综合证据、生成根因假设与建议 | 无 | 不把假设写成已证实事实 |

## RAG、Memory 与 MCP

### 知识文档入库

需要 `knowledge:write` 权限：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/knowledge/documents \
  -H 'Content-Type: application/json' \
  -H 'X-Dev-User: alice' -H 'X-Dev-Tenant: tenant-a' \
  -H 'X-Dev-Roles: knowledge:write,knowledge:read' \
  -d '{"title":"Checkout DB Pool SOP","service_name":"order-service","content":"When checkout times out, inspect database connection pool saturation, acquisition wait time, and slow query latency before proposing remediation.","source_uri":"kb://sop/checkout-db-pool"}'
```

搜索知识：`POST /api/v1/knowledge/search`，需要 `knowledge:read`。Agent 调查时自动检索本租户、本服务或共享知识（`tenant_id=__shared__`），并把引用写入 `findings.knowledge_citations`。共享知识应由受控管理员流程写入，普通租户不能写入 `__shared__`。

### Embeddings 模式

默认 `KNOWLEDGE_EMBEDDING_MODE=keyword`，无需外部 API，使用词项相关度进行检索，适合本地开发和测试。设置 `KNOWLEDGE_EMBEDDING_MODE=openai` 后，文档和查询使用 `OPENAI_EMBEDDING_MODEL` 生成向量，和词项分数做混合排序。当前向量保存在 SQL JSON 列并在应用层计算余弦相似度，适合小规模学习项目；生产规模应迁移到 pgvector / Qdrant，并保留 tenant filter 在向量检索服务端执行。

### Incident Memory

每次调查完成后自动保存事件摘要、根因假设、证据和建议。`POST /api/v1/memory/search` 可检索历史经验，需要 `incident:read`。当前只检索相同 tenant + service，不把一个租户的历史故障暴露给另一个租户。当前是事件级记忆，不是用户偏好记忆，也没有自动将未经人工确认的根因提升为已验证知识。

### MCP Tool Gateway

```bash
# 每个 MCP server 进程绑定一个 tenant 和一组 service allowlist
MCP_TENANT_ID=tenant-a \
MCP_ALLOWED_SERVICES=order-service,payment-service \
uv run python -m app.mcp_server
```

这是 stdio MCP Server，面向本机 MCP Host / Client。生产部署不要直接将 stdio server 改成公网无认证 HTTP；应增加 Streamable HTTP transport、OIDC/OAuth token 验证、租户映射、工具级 RBAC、速率限制、调用审计和网络隔离。MCP 参数中的 `service_name` 仍须命中服务端 allowlist，tenant 由服务进程配置决定。

## 环境要求

- Python 3.11–3.13
- `uv`（推荐）
- OpenAI API Key（仅真实模型模式需要）
- Docker + Docker Compose（容器部署）

## 安装

```bash
uv sync --extra dev
cp .env.example .env
uv run alembic upgrade head
```

默认 `AGENT_MODE=mock`，无需 API Key，适合本地开发、测试和查看完整工作流结构。

### 启用真实 OpenAI Agent

在 `.env` 中设置：

```dotenv
APP_ENV=dev
AGENT_MODE=openai
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-4.1-mini
OPENAI_TEMPERATURE=0
AGENT_TIMEOUT_SECONDS=45
AGENT_MAX_RETRIES=1
```

重启服务后，提交 Incident 即会执行真实模型路径：Supervisor 先生成结构化计划，再由专业 Agent 使用受限只读工具，最后由模型生成结构化分析。当前 `AGENT_MODE=openai` 只代表使用真实模型推理；底层日志、DB 和 Infra 数据仍是示例适配器返回的模拟数据。

**注意：** 模型名称、账号权限、API Key 配额和供应商可用性由你的 OpenAI 项目决定。不要将 API Key 提交到 Git；生产环境应通过 Secret Manager 注入。建议先用低风险测试事件验证调用费用、超时和输出质量。

## 启动

```bash
uv run uvicorn app.main:app --reload
```

打开 <http://127.0.0.1:8000/docs>。

本地开发身份（仅 dev/test）：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/incidents \
  -H 'Content-Type: application/json' \
  -H 'X-Dev-User: alice' \
  -H 'X-Dev-Tenant: tenant-a' \
  -H 'X-Dev-Roles: incident:create,incident:read,approval:decide' \
  -d '{"service_name":"order-service","description":"Checkout requests are timing out"}'
```

响应中 `findings.agent_plan` 显示 Supervisor 选择的专家，`findings.agent_findings` 显示各专业 Agent 的结构化发现。

审批仍由另一个具备 `approval:decide` 权限的用户执行：

```bash
curl -X POST http://localhost:8000/api/v1/approvals/<APPROVAL_ID>/decision \
  -H 'Content-Type: application/json' \
  -H 'X-Dev-User: bob' -H 'X-Dev-Tenant: tenant-a' \
  -d '{"decision":"approve","reason":"Reviewed incident evidence"}'
```

## 测试

```bash
uv run python -m pytest -q
uv run ruff check app tests migrations scripts

# 真实 PostgreSQL + LangGraph 专项测试（使用独立、可丢弃的测试数据库）
docker compose up -d db
docker compose exec db psql -U agent -d postgres -c "CREATE DATABASE agent_platform_test;"
export TEST_POSTGRES_URL='postgresql://agent:agent_local_only@127.0.0.1:5432/agent_platform_test'
uv run python -m pytest -q tests/integration/test_postgres_runtime_reliability.py
```

测试包括：
- Phase 1 身份认证、RBAC、租户隔离、审批防篡改和审计行为。
- Supervisor / 专业 Agent / Synthesis 的 Mock 模式结构化契约。
- 若环境安装了真实 LangGraph，则额外运行 `tests/test_langgraph_runtime_integration.py`，编译并执行真实 StateGraph（不调用外部模型）。
- `tests/integration/test_postgres_runtime_reliability.py`：真实 PostgreSQL + LangGraph 跨进程崩溃恢复，以及 PostgreSQL `SKIP LOCKED` 并发任务领取测试；需设置 `TEST_POSTGRES_URL`。

真实 OpenAI API 测试需要显式配置 API Key，建议作为受控 CI smoke test 单独运行，避免普通单元测试产生费用。当前构建环境没有安装 LangGraph、LangChain 和 langchain-openai，因此本次没有完成真实 LangGraph runtime 或真实 OpenAI API 的端到端验收。请在 `uv sync --extra dev` 成功的 CI/本地环境执行上述测试，并配置 `AGENT_MODE=openai` 完成一次受控 API smoke test。

## 数据库迁移

本阶段没有新增数据库字段，沿用 v0.2.0 Alembic schema。全新数据库：

```bash
uv run alembic upgrade head
```

## Docker Compose

```bash
cp .env.example .env
# 如需真实模型，在 .env 配置 AGENT_MODE=openai 和 OPENAI_API_KEY
docker compose up --build -d
docker compose logs -f api
```

生产部署仍需替换 Compose 示例凭据、启用 `APP_ENV=prod`、配置 OIDC 和 Secret Manager。`APP_ENV=prod` 禁止 `AGENT_MODE=mock`。

## API

| Method | Path | 权限 |
|---|---|---|
| GET | `/api/v1/health` | 无 |
| POST | `/api/v1/incidents/async` | `incident:create` |
| GET | `/api/v1/tasks/{task_id}` | `incident:read` |
| POST | `/api/v1/tasks/{task_id}/cancel` | `incident:create` |
| POST | `/api/v1/incidents` | `incident:create` |
| GET | `/api/v1/incidents/{run_id}` | `incident:read` |
| POST | `/api/v1/approvals/{approval_id}/decision` | `approval:decide` |
| POST | `/api/v1/knowledge/documents` | `knowledge:write` |
| POST | `/api/v1/knowledge/search` | `knowledge:read` |
| POST | `/api/v1/memory/search` | `incident:read` |

## 目录

```text
app/
  api/          # HTTP routes
  core/         # settings, DB, auth, request observability
  domain/       # SQLAlchemy models and Pydantic contracts
  services/     # LangGraph workflow, LangChain agents and read-only adapters
migrations/     # Alembic revisions
 tests/         # API, security, agent contract and optional LangGraph integration tests
```

## Phase 4.1 可靠性验收边界

- 真实 PostgreSQL / LangGraph 跨进程崩溃恢复测试位于 `tests/integration/test_postgres_runtime_reliability.py`，需设置 `TEST_POSTGRES_URL` 并安装真实依赖。
- 当前环境已执行的 SQLite/API/Worker 单元测试不验证 PostgreSQL `SKIP LOCKED` 并发行为。
- LangGraph Checkpoint 在节点边界提供恢复能力，不提供外部副作用 exactly-once；有副作用的工具仍须幂等或通过 transactional outbox。
- 运行中取消仍是协作式，不会强制中断正在执行的模型 HTTP 请求或同步工具调用。

## 当前限制与下一步

- RAG 默认是 lexical retrieval；OpenAI embeddings 模式需配置 Key，尚未引入专用向量数据库和重排模型。
- MCP server 当前是 stdio、单进程单租户作用域；Agent 使用同一 Gateway Facade 的进程内工具包装器，远程 MCPAdapter 连接和 OAuth delegation 尚未接入。
- Memory 是简单的相似词检索与事件记录，没有长期记忆压缩、过期策略、人工确认晋升、删除/保留策略或敏感信息自动脱敏。
- 真实 LangGraph runtime / OpenAI API / MCP SDK 协议握手需要在完整依赖环境做集成验收。
- 生产规模建议将 JSON embeddings 迁移到 pgvector / Qdrant，增加文档版本、增量更新、删除传播、权限标签、reranker、评测集和召回质量指标。
- MCP 生产化还需 Streamable HTTP、OAuth/OIDC、服务端租户绑定、工具级策略、速率限制、审计与供应链安全。

## 历史路线与尚未完成 / 下一步

- 真实 LangGraph runtime 和真实 OpenAI API 端到端验收（当前构建容器无相关包和 API Key）。
- 用真实日志平台、数据库监控、Kubernetes/云监控替换示例工具适配器，并在每个适配器内实施服务级 ACL。
- 为工具层增加限流、并发上限、调用预算、熔断和供应商故障降级。
- 增加 LangSmith / OpenTelemetry trace、Token 用量、模型成本和 P95/P99 指标，并制定敏感数据脱敏规则。
- Phase 4.2：模型 Token / 成本预算、任务优先级、并发与资源治理、端到端 timeout。
- 后续补齐 checkpoint retention / prune、节点级协作取消，以及有副作用工具的幂等键 / transactional outbox。

## v0.7.0 — Phase 4.2 Runtime Resource Governance

- **Task priority:** asynchronous incident submission accepts `priority` from -10 to 10. Workers claim higher-priority tasks first, then preserve FIFO order within the same priority.
- **Concurrency governance:** a PostgreSQL singleton coordinator row serializes claim decisions. Configurable global and per-tenant running-task caps prevent worker replicas from exceeding configured concurrency. SQLite remains a development/test fallback and does not prove cross-process row-lock semantics. Priority aging/fairness is not implemented yet, so a sustained stream of high-priority work can delay low-priority tasks.
- **Task deadline:** each async task receives a wall-clock deadline. LangGraph nodes check the deadline at node boundaries; each OpenAI request timeout is clamped to the remaining task time. A synchronous tool or provider call must still honor its own timeout; Python cannot safely kill an arbitrary in-flight thread.
- **Token budget:** each async task has a configurable token budget and maximum output-token cap (per-task output cap is reduced for smaller budgets). LangChain callbacks reserve estimated prompt tokens plus the configured output cap before a model call, then reconcile against provider-reported usage. Prompt preflight is an estimate, not a tokenizer-exact guarantee; this is a bounded best-effort budget guard, not a provider-side hard billing cap.
- **Usage and cost ledger:** provider-reported input/output tokens are persisted per model invocation in `agent_usage_records` and aggregated on `agent_tasks`. USD cost is calculated only when explicit per-1K input/output price settings are configured; otherwise cost remains unknown rather than being fabricated.
- **Task status API:** exposes priority, token budget, input/output/total token counts and estimated cost.
- **Database migration:** `c8f1a2d4e6b0_runtime_resource_governance` adds task governance fields, usage ledger, and concurrency coordinator.

### v0.7.0 本轮验证记录

- `python -m compileall -q app migrations tests scripts`：通过。
- `python -m pytest -q -ra`：33 passed，7 skipped。
- SQLite `alembic upgrade head`：通过；`alembic check`：`No new upgrade operations detected`。
- Ruff：当前环境未安装，未执行。
- Docker / 真实 PostgreSQL 并发验收：当前环境未执行；不能用 SQLite 结果代替 PostgreSQL `FOR UPDATE` 验收。
- 真实 LangGraph callback usage 透传与 OpenAI usage metadata：未执行真实模型调用，需在配置好模型密钥的受控环境验证。

配套学习 Notebook：`tutorials/phase_4_2_runtime_resource_governance.ipynb`。

### Runtime governance configuration

```dotenv
RUNTIME_MAX_CONCURRENT_TASKS=8
RUNTIME_MAX_CONCURRENT_TASKS_PER_TENANT=3
RUNTIME_TASK_TIMEOUT_SECONDS=300
AGENT_TASK_TOKEN_BUDGET=20000
AGENT_MAX_OUTPUT_TOKENS=2048
# Configure only after verifying the model's current price card.
OPENAI_INPUT_COST_PER_1K_USD=
OPENAI_OUTPUT_COST_PER_1K_USD=
```

Asynchronous submission can override priority and token budget:

```json
{
  "service_name": "order-service",
  "description": "Checkout requests are timing out",
  "priority": 5,
  "token_budget": 8000
}
```

The usage ledger currently records LangChain model callbacks for the async Worker path. Mock mode generates no provider token usage. Synchronous `/incidents` requests do not yet create durable AgentTask usage records. Cost values are estimates derived from configured price-card settings and should not be treated as invoices.


## Deployment

See [docs/deployment.md](docs/deployment.md) for Docker Compose, Kubernetes manifests, migration ordering, CI and rollback guidance.


## Deployment

See [docs/deployment.md](docs/deployment.md) for Docker Compose, Kubernetes manifests, migration ordering, CI and rollback guidance.


## Deployment

See [docs/deployment.md](docs/deployment.md) for Docker Compose, Kubernetes manifests, migration ordering, CI and rollback guidance.


## Deployment

See [docs/deployment.md](docs/deployment.md) for Docker Compose, Kubernetes manifests, migration ordering, CI and rollback guidance.


## Chapter 16 — Business system integration

See [business system integration](docs/business-system-integration.md) for tenant-scoped inventory and order APIs, atomic stock reservation, idempotency, audit, and transactional outbox patterns.
