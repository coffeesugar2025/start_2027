# 综合案例：电商履约 + 企业运维 Agent 平台

> 这套案例不是"另一个 demo"，而是把教程 6 章的能力**组装成一个能跑的系统**：
> LangGraph 状态机、DeepAgents 子 Agent、RAG、RBAC、审批、审计、沙箱、长任务、Trace、评测。

## 两个场景

| 场景 | 编排方式 | 关键能力 |
| --- | --- | --- |
| 电商履约（订单异常） | LangGraph 状态机 + `interrupt` 审批 | ERP/WMS/MES 取证、SOP 引用、方案生成、审批后写回、审计链 |
| 企业运维（告警处置） | DeepAgents（todo + 子 Agent + 文件系统） | 告警分诊、runbook 检索、只读诊断、重启/回滚审批 |

## 启动

```bash
# 后端
uv sync
uv run uvicorn apps.backend.app.main:app --reload --port 8000

# 前端（另开终端）
cd apps/frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>，右上角切换身份：

- `U-1001` 客服：发起订单异常处理、退款申请
- `U-3001` 财务：审批大额退款
- `U-2001` 运维：查告警、只读诊断
- `U-2002` 运维主管：审批重启/回滚
- `U-4001` 审计：只读全部

### 演示脚本（建议按顺序）

1. 以 `U-1001` 提问：`帮我查一下订单 SO20240512001 为什么还没发货`
   → 看到 4 次工具调用、根因分析、3 个方案、SOP 引用、审计链校验。
2. 以 `U-1001` 提问：`给订单 SO20240512001 退款 12000 元`
   → 弹出审批卡（`can_approve=false`）；点批准会被 403 拦住（职责分离）。
3. 切到 `U-3001`，在审批卡上批准 → 继续执行 → 报告里出现退款结果。
4. 切到 `U-2001`，场景选"企业运维"，提问：`重启 order-service`
   → 弹审批；切 `U-2002` 批准 → 执行成功。
5. 打开左侧「Trace」看本次运行的 span 瀑布；打开「评测」跑一次 `ecom_tasks`。

## 目录

```
apps/
├─ backend/
│  ├─ app/main.py      # FastAPI 路由
│  ├─ app/core.py      # RBAC + 会话/审批/Trace 存储
│  ├─ app/graphs.py    # 两个场景的编排
│  ├─ app/services.py  # SSE 流式执行、知识库、评测、长任务
│  ├─ app/schemas.py
│  └─ Dockerfile
├─ frontend/           # Vue3 + TS + Vite 控制台（见其 README）
└─ docker-compose.yml
```

## 与教程的对应关系

- 第 1 章：Agent Loop / 状态机 / HITL / DeepAgents / Runtime
- 第 2 章：混合检索、引用、ACL、质量评估
- 第 3 章：模型工厂（离线/在线切换）、成本与延迟
- 第 4 章：重试、检查点、RBAC、审批、审计、沙箱、长任务、Trace
- 第 5 章：REST/MCP/事务/身份/审批流
- 第 6 章：评测套件、回归门禁、发布看板

## 验证

```bash
uv run pytest tests/test_app_api.py -q   # 11 个接口级测试
```
