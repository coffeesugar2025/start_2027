# Agent 学习知识体系

> 从「会调用 `create_agent()`」到「能独立设计 Agent Runtime」的完整实战教程。
> **51 个可执行 Notebook + 1 个全栈综合案例**，离线可跑，接上真实模型即用于生产验证。

| 依赖 | 版本 |
| --- | --- |
| Python | 3.12 |
| 包管理 | uv |
| LangChain | 1.5.x |
| LangGraph | 1.2.x |
| Deep Agents | 0.7.x |
| 前端 | Vue 3 + TypeScript + Vite |
| 后端 | FastAPI + LangGraph + SQLite |

---

## 0. 入口导航

| 想做什么 | 去哪里 |
| --- | --- |
| 看全部 51 个 Notebook 的索引 | [`notebooks/INDEX.md`](notebooks/INDEX.md) |
| 对照大纲逐条找知识点 | [`docs/CURRICULUM.md`](docs/CURRICULUM.md) |
| 跑综合案例（前端 + 后端） | [`apps/README.md`](apps/README.md) |
| 看接口契约 | [`docs/API.md`](docs/API.md) |
| 改 Notebook 源码 | [`docs/SPEC.md`](docs/SPEC.md) + `notebooks_src/` |

## 1. 这套教程解决什么问题

市面上的 Agent 教程大多停在「调一个 API、跑一个 demo」。但在企业里，真正难的是：

- Agent 为什么会**转不停 / 提前停**？上下文怎么组织、怎么压缩？
- 工具**选错、参数错、越权**怎么防？危险操作为什么必须审批？
- 服务**挂了怎么恢复**？任务跑到一半进程死了怎么办？
- 知识库**更新了、权限变了、召回了但答错了**怎么处理？
- 怎么用**数据证明**改版之后 Agent 真的变好了？

这套教程按 6 个能力层组织，每层都给出**可运行的实现 + 可观测的结果 + 可复用的工程结论**。

## 2. 快速开始

```bash
# 1) 安装依赖（Python 3.12 + uv）
uv sync

# 2) 启动 Jupyter
uv run jupyter lab notebooks/

# 3) 打开 notebooks/00_intro/00_环境与学习地图.ipynb
#    Kernel → Restart & Run All，全部通过即可开始
```

**不需要 API Key**：默认离线模式使用确定性模拟模型（`FakeChatModel`），
消息序列、状态流转、审批中断、失败恢复全部真实执行，只是"大脑"换成了可复现的脚本。

想接真实模型，把 `.env.example` 复制成 `.env`，填任意一家：

```bash
cp .env.example .env
# MODEL_PROVIDER=deepseek
# DEEPSEEK_API_KEY=sk-xxx
# MODEL_NAME=deepseek-chat
```

代码零改动：所有 Notebook 统一走 `get_model()`，它根据 `.env` 自动切换。
想强制省钱：`AGENT_LEARN_OFFLINE=1`。

## 3. 目录结构

```
agent-learning/
├─ notebooks/                 # ★ 交付物：已执行的 ipynb（按章节分目录）
├─ notebooks_src/             # 源文件：@@ md / @@ code 纯文本，便于 review 与 diff
├─ src/agent_learning/        # 共享代码：模型工厂、业务工具、RAG、评测、Runtime、企业能力
├─ data/                      # 电商 ERP/WMS/MES + 运维告警 + 11 份 SOP/手册 + 评测集
├─ apps/
│  ├─ backend/                # FastAPI + LangGraph + DeepAgents（SSE/审批/Trace/评测）
│  └─ frontend/               # Vue3 控制台（对话/审批/运维/评测/知识库/Trace）
├─ scripts/                   # Notebook 构建与执行、API 探查、冒烟脚本
├─ docs/                      # SPEC（编写规范）、CURRICULUM（大纲对照）、API（契约）
├─ tests/                     # 共享代码 + 后端 API 测试
└─ pyproject.toml             # uv 工程，Python 3.12
```

## 4. 学习地图

| 章节 | Notebook | 学完能做到 |
| --- | --- | --- |
| 01 Agent 核心架构 | `01_01` ~ `01_11`（11 个） | 手写 Loop、规划、工具、图、多 Agent、记忆、上下文、HITL、MCP、Deep Agents、Runtime |
| 02 RAG 与知识工程 | `02_01` ~ `02_07`（7 个） | 搭企业知识库：混合检索、重排、增量索引、权限隔离、GraphRAG、Text2SQL |
| 03 LLM 与模型工程 | `03_01` ~ `03_07`（7 个） | 模型选型、结构化输出、路由、成本、部署、LoRA/量化/蒸馏原理 |
| 04 企业级工程能力 | `04_01` ~ `04_09`（9 个） | 重试熔断、断点恢复、RBAC、审批审计、沙箱、长任务、可观测、部署 |
| 05 企业业务集成 | `05_01` ~ `05_08`（8 个） | REST/MCP/事务/身份/文件/IM/OA/CRM/审批流 + 端到端案例 |
| 06 Agent 评测体系 | `06_01` ~ `06_08`（8 个） | 成功率、工具准确率、RAG 质量、成本、性能、稳定性、回归门禁 |
| 综合案例 | `apps/` | 电商履约 + 企业运维两个完整系统（Vue3 + FastAPI + LangGraph/DeepAgents） |

完整的大纲逐条对照见 [`docs/CURRICULUM.md`](docs/CURRICULUM.md)。

### 推荐路线

- **4 周冲刺**：00 → 01（全）→ 02（01/03/07）→ 04（01/02/04）→ 05（08）→ 06（01/08）
- **8 周系统学**：按 01 → 02 → 03 → 04 → 05 → 06 顺序，每周一章 + 综合案例拆解
- **面试突击**：01_01 / 01_04 / 01_08 / 01_10、02_03、04_01 / 04_04、06_01 / 06_03

## 5. 综合案例：电商履约 + 企业运维

```bash
# 后端（默认 8000 端口）
uv run uvicorn apps.backend.app.main:app --reload --port 8000

# 前端（另开终端，默认 5173 端口，已配置 /api 代理）
cd apps/frontend
npm install
npm run dev
```

### 电商履约：LangGraph 状态机

```
intake → order → inventory → production → sop → analyze → propose
                                                        │
                          需要审批 ──→ approval(interrupt) ──→ execute → report
                          不需要 ───────────────────────────→ execute → report
```

一次真实运行会：查 ERP 订单 → 查 WMS 库存 → 查 MES 工单 → 检索 SOP → 归因 → 给 3 个方案
→ 高危操作弹审批 → 审批后执行 → 写回并输出带引用的报告 + 审计链校验结果。

### 企业运维：DeepAgents

`create_deep_agent` + 子 Agent（分诊 / 手册检索）+ 文件系统 + `interrupt_on`
（重启、回滚必须审批），和电商共用权限、审计、Trace、评测体系。

### 平台能力（与教程一一对应）

| 能力 | 教程章节 | 案例落点 |
| --- | --- | --- |
| Agent Loop / 状态机 | 01 | `graphs.py` 的电商图 |
| Deep Agents / 子 Agent | 01_11 | `graphs.build_ops_graph` |
| 工具调用与参数校验 | 01_03 | `agent_learning/tools.py` |
| 记忆 / 上下文 | 01_06 / 01_07 | 会话 + 检查点 + 报告压缩 |
| Human-in-the-loop | 01_08 | `interrupt` + 审批 API + 前端审批卡 |
| RAG | 02 | `/api/kb/*` + 报告内引用 |
| 模型路由 / 成本 | 03 | `get_model(role=...)` + 评测成本列 |
| 可靠性 / 恢复 | 04_01 / 04_02 | 重试、SQLite 检查点 |
| RBAC / 审批 / 审计 | 04_03 / 04_04 | `X-User-Id` → 角色 → 403 / 审批单 / 哈希链 |
| 沙箱 | 04_05 | `run_diagnostic` 命令白名单 |
| 长任务 | 04_06 | `/api/tasks` + 后台 worker |
| 可观测 | 04_07 | `/api/trace/{run_id}` + 前端瀑布图 |
| 评测 | 06 | `/api/eval/*` + 评测看板 |
| 业务集成 | 05 | ERP/WMS/MES/SOP + 审批流 |
| 前端 | — | 对话 / 审批 / 运维 / 评测 / 知识库 / Trace |

## 6. 工程校验

```bash
# 共享代码 + 后端 API 测试
uv run pytest -q

# Notebook 源文件与 ipynb 是否同步（防止两边漂移）
uv run python scripts/notebooks.py check

# 重新生成 / 执行某一章
uv run python scripts/notebooks.py build --chapter 01
uv run python scripts/notebooks.py execute --chapter 01
```

## 7. 为什么这样设计

**1）离线优先，不是为了省 Key，而是为了可复现。**
Agent 的多数 bug 在状态流转、权限、异常分支，而不是模型能力。`FakeChatModel`
让每条分支都能被稳定触发、被断言、被截图。

**2）一份数据贯穿六章。**
`SO20240512001` 的库存缺口、`ALERT-9002` 的连接池打满、11 份带 front matter 的 SOP，
从第 1 章的 Loop 一直用到第 6 章的评测和综合案例，避免"每章换一个玩具"。

**3）教程代码 = 生产代码。**
`src/agent_learning` 既被 51 个 Notebook 引用，也被 FastAPI 后端引用；
案例不是"另写一遍"，而是把教程里的能力组装起来。

**4）Notebook 用文本源生成。**
`notebooks_src/*.cells` 是可读、可 diff、可 review 的文本；`scripts/notebooks.py`
生成标准 ipynb 并执行。改代码、看 diff、跑 CI 都不再和 JSON 打架。

## 8. 常见问题

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `ModuleNotFoundError: agent_learning` | 依赖没同步 | `uv sync` |
| Kernel 里 import 不到项目 | 选了全局内核 | 重启 Jupyter，选项目 `.venv` 内核 |
| 明明有 Key 还是离线 | 没识别到 provider | 检查 `.env` 与 `MODEL_PROVIDER` |
| 想强制离线 | 有 Key 但不想花钱 | `AGENT_LEARN_OFFLINE=1` |
| 前端 404 / CORS | 后端没起或端口不同 | 先起 8000，或改 `VITE_API_BASE` |
| Notebook 执行慢 | 首次构建索引/下载依赖 | 重跑一次；离线不下载模型 |
| 中文输出乱码（终端） | Windows 控制台编码 | `chcp 65001`；Notebook 内正常 |
| `npm run dev` 报 `spawn EPERM` | 受限沙箱禁止 esbuild 起子进程 | 在本机终端运行；CI/沙箱可用 `npm run build`（会自动降级） |

## 9. 已知边界

- 离线模型只保证**流程正确**，不代表真实推理质量；涉及"模型判断"的结论请用真实模型复验。
- 向量检索默认用哈希 Embedding（零依赖、可离线）；生产请换 `text-embedding-3-*` / bge 等。
- 案例的 ERP/WMS/MES/邮件/IM 均为**本地模拟**，用于演示协议、事务、幂等、审批，不连接真实系统。
- 微调/量化章节用 numpy 演示原理与数值，不包含真实 GPU 训练脚本执行。

---

**许可证**：仅用于教学与研究。数据为虚构样例。
