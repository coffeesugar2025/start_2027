# 开发路线与验收清单

## 已交付参考实现

- Vue 3 基础工作台、AI 对话、员工、假勤、Agent、知识库、审批页面。
- FastAPI API、演示身份、员工/请假内存仓库。
- Supervisor + 五个专业 Agent；LangGraph StateGraph（安装依赖时启用）。
- RAG 本地检索、短期 Memory、Tool Registry、MCP 风格 Gateway、Skills Catalog。
- 状态机、人工审批服务、审计、Trace、基础 Evaluation、测试和 Docker 文件。
- 产品、架构、Agent、RAG/Memory/MCP、数据模型、API、安全、运维、测试文档和 Mermaid 图。

## 生产化剩余工作

1. OIDC/JWT 与企业 SSO。
2. SQLAlchemy Repository、Alembic migrations、完整 PostgreSQL 持久化。
3. Redis Checkpointer / LangGraph 持久化与后台任务队列。
4. pgvector/Qdrant、Embedding、Reranker、文档 ACL。
5. 官方 MCP SDK 传输层、OAuth、MCP server 生命周期。
6. ATS/HRIS/邮件/日历/电子签章 adapter 的真实供应商实现。
7. 招聘、入职、离职、绩效、培训、薪酬等完整业务模块。
8. 端到端 UI 测试、负载测试、渗透测试和合规评估。

## 建议实施批次

| Batch | 内容 | 交付门槛 |
|---|---|---|
| 01 | 身份、租户、数据库持久化 | 多租户隔离测试通过 |
| 02 | HR 核心业务 CRUD | API + UI + migration + tests |
| 03 | LangChain Model Gateway | 多模型路由与结构化输出测试 |
| 04 | Multi-Agent Supervisor | 意图路由与委派评估通过 |
| 05 | LangGraph 长流程 | Checkpoint、恢复、HITL 通过 |
| 06 | MCP / Skills / Tool Governance | 权限、schema、审计测试通过 |
| 07 | RAG / Memory | ACL、引用、删除与评估通过 |
| 08 | 企业安全 | SSO、ABAC、DLP、审计通过 |
| 09 | 高级能力 | Text2SQL、知识图谱、分析 Agent |
| 10 | 生产交付 | E2E、性能、安全、部署验收 |
