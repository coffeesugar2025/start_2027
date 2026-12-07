# Notebook 编写规范（作者：所有章节构建者必读）

> 项目根目录：`C:\Users\a1572\Documents\deepseek-harness\default-workspace\agent-learning`
> 目标：51 个可执行 Notebook，严格覆盖 6 章大纲；离线可跑、在线可切、代码可复用。

## 0. 铁律（违反即返工）

1. **不得修改 `src/agent_learning/**`、`data/**`、`scripts/**`**。共享层已定型；缺能力就在 Notebook 里写局部函数。
2. **不得访问外网**：不下载模型、不调用真实 API、不 import 需要联网的东西（tiktoken 已内置降级）。
3. **每个 Notebook 必须执行通过**：`uv run python scripts/notebooks.py execute --chapter XX` 返回 0。
4. **不写死 API Key**，不出现 `input()`，单个 `time.sleep` 不超过 0.5 秒。
5. **输出要克制**：不要 print 整个 JSON（>800 字符请截断），不要输出巨大 DataFrame（`.head()`）。
6. **只写自己章节目录**：`notebooks_src/XX_xxx/*.cells`，不要动别人的。
7. 中文讲解、中文注释；术语首次出现给英文原文。
8. 每个 Notebook 结尾必须有：`## 小结`（3-5 条）+ `## 练习`（2-3 题，不给答案）。

## 1. 源文件格式（`.cells`）

```
@@ md
# 01_01 Agent Loop：Observe → Think → Act → Observe

正文（Markdown，可放表格/公式/提示块）

@@ code
print("hello")

@@ md
## 小结
...
```

- 只允许两种标记：`@@ md` 与 `@@ code`（行首，独立一行）。
- 文件名即 Notebook 名：`notebooks_src/01_agent_core/01_01_agent_loop.cells` → `notebooks/01_agent_core/01_01_agent_loop.ipynb`。
- 建议每个 Notebook 12–18 个 cell（md 与 code 大致 1:1），单个 code cell 不超过 40 行。

构建 / 执行：

```bash
uv run python scripts/notebooks.py build --chapter 01
uv run python scripts/notebooks.py execute --chapter 01
uv run python scripts/notebooks.py execute --chapter 01 --only 01_03   # 只跑一个
```

（Jupyter 运行时目录已由脚本指到项目内，无需额外环境变量；沙箱环境已开 `JUPYTER_ALLOW_INSECURE_WRITES`。）

## 2. 每个 Notebook 的开头模板

```python
from agent_learning.config import settings
from agent_learning.models import get_model, describe
from agent_learning.nb import banner, section, show_messages, show_tools, table

banner("01_01 Agent Loop", "Observe → Think → Act → Observe")
print(describe(get_model()))
```

在线/离线双路径统一写法：

```python
from agent_learning.config import settings

if settings.offline:
    # 离线：确定性脚本模型，保证可复现
    model = get_model(script=[...])
else:
    model = get_model("fast")
```

**不要**写 `if os.getenv("OPENAI_API_KEY")` 这种判断，统一用 `settings.offline`。

## 3. 已核实的 API 备忘（LangChain 1.5.2 / LangGraph 1.2.25 / deepagents 0.7.44）

```python
from langchain.agents import create_agent
create_agent(model, tools=None, *, system_prompt=None, middleware=(), response_format=None,
             state_schema=None, context_schema=None, checkpointer=None, store=None,
             interrupt_before=None, interrupt_after=None, debug=False, name=None, cache=None)

# 中间件（langchain.agents.middleware）
HumanInTheLoopMiddleware(interrupt_on={"refund_order": True})      # approve / edit / reject / respond
SummarizationMiddleware(model, trigger=("tokens", 4000), keep=("messages", 20))
ModelFallbackMiddleware(first_model, *additional_models)
ToolRetryMiddleware / ModelRetryMiddleware / ToolCallLimitMiddleware / ModelCallLimitMiddleware
PIIMiddleware / ToolErrorMiddleware / LLMToolSelectorMiddleware / ModelRouterMiddleware
TodoListMiddleware / ShellToolMiddleware / ContextEditingMiddleware

# LangGraph
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, Send, interrupt
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver          # 用 with SqliteSaver.from_conn_string(path) as saver:
from langgraph.store.memory import InMemoryStore

# deepagents
from deepagents import create_deep_agent
create_deep_agent(model, tools=None, *, system_prompt=None, middleware=(), subagents=None,
                  skills=None, memory=None, permissions=None, backend=None, interrupt_on=None,
                  response_format=None, checkpointer=None, store=None, name=None)
# subagents=[{"name": "researcher", "description": "...", "prompt": "..."}] 或 CompiledSubAgent
```

### 中断 / 恢复（已实测）

```python
cfg = {"configurable": {"thread_id": "t1"}}
res = agent.invoke({"messages": [HumanMessage("给 SO20240512001 退款 1200 元")]}, config=cfg)
res["__interrupt__"][0].value["action_requests"][0]   # {"name": ..., "args": {...}, "description": ...}
agent.invoke(Command(resume={"decisions": [{"type": "approve"}]}), config=cfg)
agent.invoke(Command(resume={"decisions": [{"type": "reject", "message": "金额需财务复核"}]}), config=cfg)
```

### MCP（已实测可行）

```python
from fastmcp import FastMCP, Client
mcp = FastMCP("erp-tools")
@mcp.tool
def erp_query_order(order_id: str) -> str: ...

async with Client(mcp) as client:            # 进程内，无需起服务
    tools = await client.list_tools()
    await client.call_tool("erp_query_order", {"order_id": "SO20240512001"})
```

LangChain 适配器（HTTP 传输，工具是**异步**的，用 `await tool.ainvoke(...)`）：

```python
from langchain_mcp_adapters.client import MultiServerMCPClient
client = MultiServerMCPClient({"erp": {"transport": "streamable_http", "url": "http://127.0.0.1:8799/mcp"}})
tools = await client.get_tools()
result = await tools[0].ainvoke({"order_id": "SO20240512001"})
```

起服务用 `uvicorn.Config(mcp.http_app(), host="127.0.0.1", port=8799)` + 后台线程，退出时 `server.should_exit = True`。
**注意**：stdio 传输在受限环境会被沙箱拦截，教程统一用「进程内 Client」+「HTTP」两种方式。

### 离线模型 `FakeChatModel`（`agent_learning.offline`）

- `get_model(script=["第一轮", {"content": "", "tool_calls": [{"name": ..., "args": {...}}]}, "最终回答"])`
- 脚本按调用次数推进；一个 agent 循环里可能被调用多次，脚本要按真实调用轮次写。
- 不传 script 时 `smart=True`：根据用户文本选工具、抠参数（订单号/数字），拿到 ToolMessage 后自动总结。
- 只能"一轮工具"，多轮工具链请用 script。
- 结构化输出：`get_model(script=['{"label": "negative", "score": 0.9}'])` + `.with_structured_output(Schema)`。

## 4. 共享能力速查

```python
from agent_learning import data
data.orders() / data.inventory() / data.production() / data.ops() / data.policies()
data.load_documents(scope="all"|"ecom"|"ops")     # 11 份 front matter 文档
data.golden("ecom_tasks"|"ops_tasks"|"tool_calls"|"rag_qa")
data.ensure_db() / data.query(sql) / data.audit(...) / data.verify_audit_chain()

from agent_learning.tools import ALL_TOOLS, ECOM_TOOLS, OPS_TOOLS, TOOL_REGISTRY, tool_manifest
from agent_learning.rag import default_index, split_documents, HybridIndex, citations, faithfulness, recall_at_k, mrr, ndcg_at_k
from agent_learning.evals import run_suite, RuleJudge, percentiles, compare
from agent_learning.enterprise import (
    actor_context, check_tool_permission, ApprovalRequired, retry_call, run_with_timeout,
    CircuitBreaker, FlakyService, IdempotencyStore, SecretProvider, PIIRedactor,
    DurableTaskQueue, Metrics, CostTracker,
)
from agent_learning.tracing import Tracer, TraceCallbackHandler, log_event
from agent_learning.runtime import AgentRuntime, RuntimeConfig, default_runtime
from agent_learning.tokens import count_tokens, count_message_tokens, estimate_cost
from agent_learning.models import MODEL_CATALOG
```

身份上下文（写操作必须带）：

```python
from agent_learning.enterprise import actor_context
with actor_context("U-1001"):        # 客服；U-2001 运维；U-2002 运维主管；U-3001 财务
    agent.invoke(...)
```

## 5. 章节清单（严格按此文件名）

### 01_agent_core（11）

| 文件 | 必须讲到的内容 |
| --- | --- |
| `01_01_agent_loop` | 手写 while 循环（无框架）；打印 Observe/Think/Act 每步；终止条件、最大步数、异常；再对照 `create_agent` 跑同一任务；消息协议 |
| `01_02_reasoning_planning` | ReAct（Thought/Action/Observation）、Planning（先出计划再执行）、Plan-and-Solve；三种策略的消息序列对比；适用场景 |
| `01_03_tool_calling` | `@tool` + Pydantic 参数校验；错误参数演示；工具路由（多工具选少数）；并行工具调用；`handle_tool_error`；结果裁剪 |
| `01_04_workflow_graph_state` | Workflow / Graph / State Machine 三者对比；StateGraph 顺序+条件+循环；Reducer；`Command`；`Send` 并行；子图 |
| `01_05_multi_agent` | Supervisor 决策路由；SubAgent 作为工具；handoff；并行 fan-out + 汇总；单点失败隔离 |
| `01_06_memory` | 短期（checkpointer thread）；长期（InMemoryStore namespace）；用户画像；语义记忆检索；更新/遗忘；记忆的 token 成本 |
| `01_07_context_engineering` | 上下文分层（system/task/tools/memory/history/retrieval）；token 预算分配表；压缩与裁剪；结构化上下文模板 |
| `01_08_human_in_the_loop` | `interrupt` + `Command(resume)`；HITL 中间件 approve/edit/reject；审批状态机；SQLite 断点恢复；超时升级 |
| `01_09_skills_mcp` | Skill 封装与渐进式加载；fastmcp server + 进程内 client；LangChain MCP 适配器；工具协议与错误处理 |
| `01_10_runtime` | 用 `agent_learning.runtime` 逐段拆解：生命周期/事件/预算/权限/审批/检查点；与 `create_agent` 对照 |
| `01_11_deep_agents` | `create_deep_agent` 参数；todo 规划、filesystem、subagents、skills、memory、interrupt_on；离线 vs 真实模型建议 |

### 02_rag（7）

| 文件 | 必须讲到的内容 |
| --- | --- |
| `02_01_basic_rag_pipeline` | 解析 front matter → 三种切分策略对比 → Embedding → 向量检索 → 拼上下文 → 生成 → 引用 |
| `02_02_vector_stores` | InMemory / FAISS / Chroma / Qdrant(local) 四种后端切换与持久化；metadata filter；小数据性能对比 |
| `02_03_retrieval_optimization` | Hybrid（BM25+向量 RRF）、Rerank、Query Rewrite、Multi-Query；用 `rag_qa` 评估 recall@k / MRR / nDCG 前后对比 |
| `02_04_knowledge_lifecycle` | 增量索引；版本管理（同 doc 多版本取最新）；更新/删除；ACL 权限隔离；索引漂移检测 |
| `02_05_graphrag_kg` | 实体/关系抽取 → 构图（networkx）→ 社区摘要 → 图检索 vs 向量检索对比 |
| `02_06_text2sql_text2cypher` | Schema 注入、Text2SQL（离线模板 + 在线 LLM）、只读校验、执行与解释；Text2Cypher（neo4j 不可用时降级内存图） |
| `02_07_quality_citation_eval` | 引用溯源、faithfulness、召回评估、拒答策略、幻觉治理、质量看板 |

### 03_llm（7）

| 文件 | 必须讲到的内容 |
| --- | --- |
| `03_01_model_access` | `init_chat_model` 多厂商统一接入；流式；多模态消息结构；错误与超时；`MODEL_CATALOG` 选型表 |
| `03_02_prompt_structured_output` | Prompt 模板/few-shot；Pydantic 结构化输出；JSON mode；解析失败重试；流式结构化 |
| `03_03_model_routing_fallback` | 按任务/成本/长度路由；`ModelFallbackMiddleware`；模型切换；灰度；路由决策可观测 |
| `03_04_cost_latency_cache` | token 计数、成本表、精确缓存 + 语义缓存、批处理、延迟拆解、预算护栏 |
| `03_05_deploy_ollama_vllm` | Ollama 本地、vLLM/SGLang OpenAI 兼容、启动脚本、健康检查、压测（模拟）；输出 Dockerfile/compose |
| `03_06_finetune_lora` | SFT/LoRA/QLoRA/DPO/RLHF 概念、数据格式、训练脚本骨架；用 numpy 演示 LoRA 低秩更新与 DPO loss |
| `03_07_compression` | int8/int4 量化误差模拟；logits 蒸馏（numpy 小网络）；magnitude 剪枝；三者权衡 |

### 04_engineering（9）

| 文件 | 必须讲到的内容 |
| --- | --- |
| `04_01_reliability` | Retry/Timeout/Fallback/Circuit Breaker（`FlakyService` 注入失败）；退避策略对比；与幂等配合 |
| `04_02_checkpoint_resume` | InMemory/SQLite 检查点；thread_id；崩溃恢复；时间旅行；幂等键 |
| `04_03_security_rbac_secrets` | RBAC 策略引擎；租户数据隔离；SecretProvider；PII 脱敏；最小权限 |
| `04_04_tool_permission_audit` | 工具权限矩阵；审批中间件；审计哈希链与验签；越权检测 |
| `04_05_sandbox` | 白名单、资源限制、超时、只读；Code Interpreter 模式；逃逸案例分析 |
| `04_06_long_running_tasks` | `DurableTaskQueue`；worker；断点续跑；进度事件；超时重试 |
| `04_07_observability` | Tracer/Span；回调采集；结构化日志；Metrics p95/p99；Trace 树；LangSmith 接入说明 |
| `04_08_performance` | asyncio 并发；队列背压；缓存；批量；P95/P99 压测与容量估算 |
| `04_09_deployment` | Dockerfile / compose / K8s manifests / 健康检查 / CI-CD / 灰度回滚；生成文件并校验 YAML |

### 05_integration（8）

| 文件 | 必须讲到的内容 |
| --- | --- |
| `05_01_rest_webhook` | REST 客户端（鉴权/分页/重试）；FastAPI 服务；Webhook 签名验签 + 幂等 |
| `05_02_mcp_integration` | 构建 ERP MCP Server；Client 接入；工具发现与调用；权限与错误处理 |
| `05_03_database_transactions` | 事务、Unit of Work、乐观锁、回滚、读写分离、审计与业务同事务 |
| `05_04_identity_authz` | OIDC/JWT 校验（本地密钥模拟）、token 交换、身份映射、租户隔离、身份注入 Agent |
| `05_05_file_object_storage` | 本地 FS 沙箱 + S3 兼容抽象、预签名 URL 模拟、内容哈希、分片上传 |
| `05_06_business_systems` | 邮件/IM/OA/CRM 适配器统一接口；重试幂等；模板；失败补偿 |
| `05_07_workflow_approval` | 审批流对接：建单、回调、状态同步、超时升级、补偿 |
| `05_08_end_to_end_order_exception` | 8 步端到端：ERP→WMS→MES→SOP→分析→建议→审批→写回；输出完整轨迹与指标；DeepAgents 版本对比 |

### 06_eval（8）

| 文件 | 必须讲到的内容 |
| --- | --- |
| `06_01_task_success` | `ecom_tasks` 跑分、成功率、失败归因、CI 门禁 |
| `06_02_tool_calling_accuracy` | `tool_calls` 跑分、选择准确率、参数正确率、混淆矩阵 |
| `06_03_rag_eval` | recall/precision/MRR/nDCG + faithfulness 全链路 |
| `06_04_model_quality` | 标注集 accuracy、幻觉率、拒答率、校准曲线 |
| `06_05_cost_eval` | token/成本/每任务成本、预算控制、优化前后对比 |
| `06_06_performance_latency` | 延迟分布 p50/p95/p99、吞吐、并发曲线（matplotlib） |
| `06_07_stability_recovery` | 故障注入（工具失败/超时/模型异常）、失败率、恢复率、熔断效果 |
| `06_08_regression_replay` | golden replay、快照对比、回归门禁、发布看板 |

## 6. 完成标准（DoD）

- [ ] 本章所有 `.cells` 已存在，文件名与上表一致
- [ ] `uv run python scripts/notebooks.py build --chapter XX` 成功
- [ ] `uv run python scripts/notebooks.py execute --chapter XX` 全部 ✓
- [ ] `uv run python scripts/notebooks.py check` 无漂移
- [ ] 没有改动 `src/`、`data/`、`scripts/`
- [ ] 每个 Notebook 有小结与练习
