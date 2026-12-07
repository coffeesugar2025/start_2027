# Enterprise HR Agent Platform

企业级 HR 智能体平台示例工程。包含 Vue 3 管理端、FastAPI 后端、LangChain 1.x / LangGraph Agent Runtime、HR 业务模块、RAG、Memory、MCP 风格工具网关、审批、人机协同、审计、评估、Docker 部署和完整项目文档。

> **交付边界**：这是可本地运行、可测试、可扩展的完整参考实现，不是已经接入某家企业 HRIS/ATS/邮件/日历的生产系统。外部系统通过 adapter 接口接入；模型 API 需要用户自行配置。演示数据为虚构数据。涉及录用、淘汰、绩效定级、晋升、薪酬等重大员工利益事项，Agent 仅辅助整理和分析，必须由授权人员作出决定。

## 快速启动（Docker）

```bash
cp .env.example .env
docker compose up --build
```

- Vue 前端：http://localhost:5173
- FastAPI Swagger：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health
- PostgreSQL：localhost:5432
- Redis：localhost:6379

无 Docker 的后端启动：

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload
```

前端启动：

```bash
cd frontend
npm install
npm run dev
```

## 测试

```bash
cd backend
pytest -q
```

## 文档导航

- `docs/00-product-requirements.md`：产品需求与功能说明
- `docs/01-system-architecture.md`：总体架构、架构图、模块边界
- `docs/02-agent-design.md`：Agent / Supervisor / LangGraph 设计
- `docs/03-rag-memory-mcp.md`：RAG、Memory、MCP 与工具治理
- `docs/04-data-model.md`：数据模型与 SQL
- `docs/05-api-reference.md`：API 说明
- `docs/06-security-governance.md`：权限、安全、隐私、审计
- `docs/07-deployment-operations.md`：部署、运维与故障处理
- `docs/08-testing-evaluation.md`：测试和评估策略
- `docs/09-development-roadmap.md`：开发路线与验收清单
- `docs/diagrams/`：Mermaid 架构图、流程图、ER 图

## 技术栈

- Frontend: Vue 3, TypeScript, Vite, Pinia, Vue Router, Element Plus
- Backend: Python 3.11+, FastAPI, Pydantic 2, SQLAlchemy 2
- Agent: LangChain 1.x compatible interfaces, LangGraph StateGraph
- Data: PostgreSQL, Redis; local in-memory adapters for development/tests
- Retrieval: pluggable embedding/vector-store interfaces; local lexical fallback
- Ops: Docker Compose, pytest, structured logging, audit trail

## 版本策略

依赖使用兼容范围而非声称某个未验证的精确补丁版本。安装后请使用 `pip freeze` 和 `npm ls` 记录实际解析版本。LangChain 与 LangGraph 均采用 1.x 兼容 API；核心业务测试不依赖在线模型。
