# 综合案例后端（FastAPI + LangGraph + DeepAgents）

## 启动

```bash
# 在项目根目录
uv sync
uv run uvicorn apps.backend.app.main:app --reload --port 8000
```

- OpenAPI 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>
- 前端默认代理到该端口（见 `apps/frontend/vite.config.ts`）。

## 架构

```
apps/backend/app/
├─ main.py        # FastAPI 路由：会话 / SSE 对话 / 审批 / Trace / 评测 / 知识库 / 任务
├─ core.py        # 身份与 RBAC、SQLite 会话存储、审批单、Trace 持久化
├─ graphs.py      # 两个场景的编排（LangGraph 状态机 + DeepAgents）
├─ services.py    # SSE 流式执行、知识库、评测、长任务
└─ schemas.py     # Pydantic 请求/响应模型
```

### 电商履约：LangGraph 状态机

```
intake → order → inventory → production → sop → analyze → propose
                                                        │
                          ┌─────────────────────────────┴──────────┐
                    需要审批                                  不需要审批
                          ▼                                      ▼
                      approval (interrupt) ────────────────→ execute → report → END
```

- 每个节点内部真实调用 `agent_learning.tools`（ERP/WMS/MES/知识库）；
- 写操作前用 `check_tool_permission` 判定：不允许 → 拒绝；需审批 → `interrupt()`；
- 审批由 `POST /api/approvals/{id}` 恢复（`Command(resume=...)`）；
- 报告里带 SOP 引用、执行结果与审计链校验结果。

### 企业运维：DeepAgents

- `create_deep_agent(tools=OPS_TOOLS, subagents=[triage, runbook-reader], interrupt_on={restart_service, rollback_deploy})`
- 自带 todo 规划、文件系统、子 Agent、人工审批中间件；
- `restart_service` / `rollback_deploy` 被 `interrupt_on` 拦住，审批后才执行。

## 身份与权限

请求头 `X-User-Id`，后端映射到角色：

| user_id | 角色 | 能力 |
| --- | --- | --- |
| U-1001 | customer_service | 电商对话、知识库、评测查看 |
| U-2001 | ops_oncall | 运维对话、只读诊断 |
| U-2002 | ops_admin | 运维 + 电商 + 审批 + 跑评测 + 建任务 |
| U-3001 | finance_manager | 电商 + 退款审批 |
| U-4001 | auditor | 全部只读 |

演示「职责分离」：客服发起 12000 元退款 → 生成审批单，但客服自己无权审批（403），需切到 U-3001 批准。

## 关键实现点

| 能力 | 位置 |
| --- | --- |
| 流式输出（SSE） | `services._stream_graph` + `sse()` |
| 中断/恢复 | `graphs.node_approval` + `services.resume_turn` |
| 权限上下文 | `enterprise.global_actor` + `actor_context` |
| 审计哈希链 | `data.audit` / `data.verify_audit_chain` |
| Trace | `tracing.Tracer` + `TraceCallbackHandler` |
| 评测 | `evals.run_suite` + `services.run_eval` |
| 长任务 | `enterprise.DurableTaskQueue` + lifespan 后台 worker |
| 知识库 | `rag.default_index`（混合检索 + 去重引用） |

## 测试

```bash
uv run pytest tests/test_app_api.py -q
```

覆盖：健康检查、RBAC、SSE 对话、退款审批（含越权 403）、运维 DeepAgent 审批、Trace、知识库、评测、长任务。
