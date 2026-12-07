# 大纲 ↔ Notebook 对照表

> 用途：证明「严格按大纲」覆盖，也方便按知识点跳读。
> 每个知识点至少有一个可执行 Notebook；标 ★ 的是该能力的关键实战。

## 第 1 章 Agent 核心架构

| 能力方向 | 需要掌握的内容 | 对应 Notebook |
| --- | --- | --- |
| Agent Loop | Observe → Think → Act → Observe | `01_agent_core/01_01_agent_loop` ★ |
| 推理与规划 | ReAct、Planning、Plan-and-Solve | `01_agent_core/01_02_reasoning_planning` ★ |
| Tool Calling | 工具注册、参数校验、工具路由 | `01_agent_core/01_03_tool_calling` ★ |
| Agent Workflow | Workflow、Graph、State Machine | `01_agent_core/01_04_workflow_graph_state` ★ |
| Multi-Agent | Supervisor、SubAgent、协作与任务委派 | `01_agent_core/01_05_multi_agent` ★ |
| Memory | 短期记忆、长期记忆、用户记忆 | `01_agent_core/01_06_memory` ★ |
| Context Engineering | 上下文构建、压缩、Token 预算 | `01_agent_core/01_07_context_engineering` ★ |
| Human-in-the-loop | 人工审批、人工接管、断点恢复 | `01_agent_core/01_08_human_in_the_loop` ★ |
| Skills / MCP | 能力封装、工具协议、外部服务集成 | `01_agent_core/01_09_skills_mcp` ★ |
| Runtime | 执行循环、任务生命周期、状态管理 | `01_agent_core/01_10_runtime` ★ |
| （框架补充） | Deep Agents：规划/子 Agent/文件系统/Skills | `01_agent_core/01_11_deep_agents` ★ |

> 🎯 终点：`01_10_runtime` 会带你逐行实现一个 Runtime，并在最后与 `create_agent` 对照。

## 第 2 章 RAG 与知识工程

| 层级 | 核心能力 | 对应 Notebook |
| --- | --- | --- |
| 基础 RAG | 文档解析、Chunk、Embedding、Vector Search | `02_rag/02_01_basic_rag_pipeline` ★ |
| 检索优化 | Hybrid Search、Rerank、Query Rewrite | `02_rag/02_03_retrieval_optimization` ★ |
| 知识管理 | 增量索引、版本管理、更新、删除、权限隔离 | `02_rag/02_04_knowledge_lifecycle` ★ |
| 高级检索 | GraphRAG、Knowledge Graph、Text2SQL、Text2Cypher | `02_rag/02_05_graphrag_kg`、`02_rag/02_06_text2sql_text2cypher` ★ |
| 质量控制 | 引用溯源、召回评估、答案忠实度、幻觉治理 | `02_rag/02_07_quality_citation_eval` ★ |
| （技术选型） | Milvus / Qdrant / Chroma / FAISS / Pinecone | `02_rag/02_02_vector_stores` ★ |
| （框架） | LlamaIndex、LangChain | 贯穿 `02_rag` 全部（LangChain 生态实现） |

## 第 3 章 LLM 与模型工程

| 层级 | 核心内容 | 对应 Notebook |
| --- | --- | --- |
| 模型接入 | OpenAI、Claude、Gemini、DeepSeek、Qwen、Llama | `03_llm/03_01_model_access` ★ |
| 应用开发 | Prompt、Structured Output、JSON Mode | `03_llm/03_02_prompt_structured_output` ★ |
| 模型管理 | Model Routing、Fallback、模型切换 | `03_llm/03_03_model_routing_fallback` ★ |
| 性能优化 | Token 成本、Latency、Batch、缓存 | `03_llm/03_04_cost_latency_cache` ★ |
| 模型部署 | Ollama、vLLM、SGLang、Xinference | `03_llm/03_05_deploy_ollama_vllm` ★ |
| 模型微调 | SFT、LoRA、QLoRA、DPO、RLHF | `03_llm/03_06_finetune_lora` ★ |
| 模型压缩 | Quantization、Distillation、Pruning | `03_llm/03_07_compression` ★ |

## 第 4 章 企业级工程能力

| 能力 | 关键技术 | 对应 Notebook |
| --- | --- | --- |
| 可靠性 | Retry、Timeout、Fallback、Circuit Breaker | `04_engineering/04_01_reliability` ★ |
| 错误恢复 | Checkpoint、Resume、Idempotency | `04_engineering/04_02_checkpoint_resume` ★ |
| 安全 | RBAC、数据隔离、Secret 管理 | `04_engineering/04_03_security_rbac_secrets` ★ |
| 权限控制 | Tool Permission、审批机制、审计 | `04_engineering/04_04_tool_permission_audit` ★ |
| 沙箱执行 | Sandbox、Code Interpreter、Harness | `04_engineering/04_05_sandbox` ★ |
| 长任务 | Async Task、任务持久化、恢复机制 | `04_engineering/04_06_long_running_tasks` ★ |
| 可观测性 | Trace、Logging、Metrics | `04_engineering/04_07_observability` ★ |
| 性能管理 | 并发、队列、缓存、P95/P99 | `04_engineering/04_08_performance` ★ |
| 部署 | Docker、Kubernetes、CI/CD | `04_engineering/04_09_deployment` ★ |

## 第 5 章 企业业务系统集成

| 分类 | 能力要点 | 对应 Notebook |
| --- | --- | --- |
| 基础对接能力 | API / RESTful / Webhook | `05_integration/05_01_rest_webhook` ★ |
| MCP 集成 | MCP Server / Client | `05_integration/05_02_mcp_integration` ★ |
| 数据存储 | 数据库读写与事务处理 | `05_integration/05_03_database_transactions` ★ |
| 身份权限 | 企业认证、授权和身份映射 | `05_integration/05_04_identity_authz` ★ |
| 文件存储 | 文件系统、对象存储 | `05_integration/05_05_file_object_storage` ★ |
| 业务系统打通 | 邮件、IM、OA、CRM 等系统集成 | `05_integration/05_06_business_systems` ★ |
| 流程对接 | 工作流和审批系统集成 | `05_integration/05_07_workflow_approval` ★ |
| 示例场景 | 订单异常 8 步端到端 | `05_integration/05_08_end_to_end_order_exception` ★★ |

## 第 6 章 Agent 评测体系

| 评测维度 | 指标 | 对应 Notebook |
| --- | --- | --- |
| 任务质量 | Task Success Rate | `06_eval/06_01_task_success` ★ |
| 工具能力 | Tool Calling Accuracy | `06_eval/06_02_tool_calling_accuracy` ★ |
| RAG 质量 | Recall、Precision、Faithfulness | `06_eval/06_03_rag_eval` ★ |
| 模型质量 | Accuracy、Hallucination Rate | `06_eval/06_04_model_quality` ★ |
| 成本 | Token Cost、Cost per Task | `06_eval/06_05_cost_eval` ★ |
| 性能 | Latency、P95、P99 | `06_eval/06_06_performance_latency` ★ |
| 稳定性 | Failure Rate、Recovery Rate | `06_eval/06_07_stability_recovery` ★ |
| 回归测试 | Golden Cases、Replay、Regression | `06_eval/06_08_regression_replay` ★ |

## 综合案例（大纲之外，用户追加）

| 场景 | 技术栈 | 位置 |
| --- | --- | --- |
| 电商履约：订单异常 8 步闭环 | Vue3 + FastAPI + LangGraph（HITL/审计/评测） | `apps/` |
| 企业运维：告警分诊 → 诊断 → 审批 → 处置 | Vue3 + FastAPI + DeepAgents（subagents/skills/interrupt） | `apps/` |

两个场景共用同一套工具、知识库、权限、审计、Trace 与评测体系，避免"演示代码"与"教程代码"两张皮。
