# Notebook 索引

> 共 51 个 Notebook。建议从 `00_intro/00_环境与学习地图.ipynb` 开始。
> 每个 Notebook 都可以 `Restart & Run All`，离线即可跑通。

## 00 导学

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [00_环境与学习地图](<00_intro/00_环境与学习地图.ipynb>) | 00 环境与学习地图 | 10+7 |

## 01 Agent 核心架构

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [01_01_agent_loop](<01_agent_core/01_01_agent_loop.ipynb>) | 01_01 Agent Loop：Observe → Think → Act → Observe | 8+10 |
| [01_02_reasoning_planning](<01_agent_core/01_02_reasoning_planning.ipynb>) | 01_02 推理与规划：ReAct、Planning、Plan-and-Solve | 9+9 |
| [01_03_tool_calling](<01_agent_core/01_03_tool_calling.ipynb>) | 01_03 工具调用（Tool Calling）工程化 | 8+8 |
| [01_04_workflow_graph_state](<01_agent_core/01_04_workflow_graph_state.ipynb>) | 01_04 Workflow / Graph / State Machine | 8+9 |
| [01_05_multi_agent](<01_agent_core/01_05_multi_agent.ipynb>) | 01_05 多 Agent：Supervisor、SubAgent、Handoff、Fan-out | 8+7 |
| [01_06_memory](<01_agent_core/01_06_memory.ipynb>) | 01_06 记忆（Memory）：短期、长期、语义 | 9+8 |
| [01_07_context_engineering](<01_agent_core/01_07_context_engineering.ipynb>) | 01_07 上下文工程（Context Engineering） | 9+7 |
| [01_08_human_in_the_loop](<01_agent_core/01_08_human_in_the_loop.ipynb>) | 01_08 人在回路（Human-in-the-Loop） | 8+9 |
| [01_09_skills_mcp](<01_agent_core/01_09_skills_mcp.ipynb>) | 01_09 Skill 与 MCP | 9+7 |
| [01_10_runtime](<01_agent_core/01_10_runtime.ipynb>) | 01_10 Runtime：把 Loop 装进可运维的外壳 | 8+10 |
| [01_11_deep_agents](<01_agent_core/01_11_deep_agents.ipynb>) | 01_11 Deep Agents：把「规划 + 文件系统 + 子代理」打包 | 9+7 |

## 02 RAG 与知识工程

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [02_01_basic_rag_pipeline](<02_rag/02_01_basic_rag_pipeline.ipynb>) | 02_01 最小可用 RAG 流水线：解析 → 切分 → Embedding → 检索 → 生成 | 9+8 |
| [02_02_vector_stores](<02_rag/02_02_vector_stores.ipynb>) | 02_02 向量库选型：InMemory / FAISS / Chroma / Qdrant 四种后端实战 | 10+8 |
| [02_03_retrieval_optimization](<02_rag/02_03_retrieval_optimization.ipynb>) | 02_03 检索优化：Hybrid / Rerank / Query Rewrite / Multi-Query | 7+7 |
| [02_04_knowledge_lifecycle](<02_rag/02_04_knowledge_lifecycle.ipynb>) | 02_04 知识库生命周期：增量索引、版本、删除、ACL 与索引漂移 | 8+7 |
| [02_05_graphrag_kg](<02_rag/02_05_graphrag_kg.ipynb>) | 02_05 GraphRAG：实体关系抽取 → 知识图谱 → 2-hop 检索 | 7+7 |
| [02_06_text2sql_text2cypher](<02_rag/02_06_text2sql_text2cypher.ipynb>) | 02_06 Text2SQL 与 Text2Cypher：把自然语言变成结构化查询 | 8+10 |
| [02_07_quality_citation_eval](<02_rag/02_07_quality_citation_eval.ipynb>) | 02_07 质量、引用与拒答：让 RAG「可核验、可度量、可拦截」 | 7+10 |

## 03 LLM 与模型工程

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [03_01_model_access](<03_llm/03_01_model_access.ipynb>) | 03_01 模型统一接入：一个入口，六家厂商 | 8+9 |
| [03_02_prompt_structured_output](<03_llm/03_02_prompt_structured_output.ipynb>) | 03_02 Prompt 模板与结构化输出：让模型输出「可编程」的结果 | 8+10 |
| [03_03_model_routing_fallback](<03_llm/03_03_model_routing_fallback.ipynb>) | 03_03 模型路由与降级：把「一组模型」用成「一个模型」 | 8+9 |
| [03_04_cost_latency_cache](<03_llm/03_04_cost_latency_cache.ipynb>) | 03_04 成本、延迟与缓存：把每一分钱和每一毫秒算清楚 | 9+9 |
| [03_05_deploy_ollama_vllm](<03_llm/03_05_deploy_ollama_vllm.ipynb>) | 03_05 部署：Ollama / vLLM / SGLang 与容器化 | 7+7 |
| [03_06_finetune_lora](<03_llm/03_06_finetune_lora.ipynb>) | 03_06 微调：SFT / LoRA / QLoRA / DPO | 8+9 |
| [03_07_compression](<03_llm/03_07_compression.ipynb>) | 03_07 模型压缩：量化 · 蒸馏 · 剪枝 | 6+9 |

## 04 企业级工程能力

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [04_01_reliability](<04_engineering/04_01_reliability.ipynb>) | 04_01 可靠性：重试、超时、降级、熔断 | 9+7 |
| [04_02_checkpoint_resume](<04_engineering/04_02_checkpoint_resume.ipynb>) | 04_02 断点续跑：检查点、会话隔离与幂等 | 10+7 |
| [04_03_security_rbac_secrets](<04_engineering/04_03_security_rbac_secrets.ipynb>) | 04_03 安全：RBAC、租户隔离、密钥与 PII | 10+7 |
| [04_04_tool_permission_audit](<04_engineering/04_04_tool_permission_audit.ipynb>) | 04_04 工具权限与审计：矩阵、审批、哈希链 | 10+7 |
| [04_05_sandbox](<04_engineering/04_05_sandbox.ipynb>) | 04_05 沙箱：把"执行能力"关进笼子 | 10+7 |
| [04_06_long_running_tasks](<04_engineering/04_06_long_running_tasks.ipynb>) | 04_06 长任务：队列、Worker 与崩溃恢复 | 11+7 |
| [04_07_observability](<04_engineering/04_07_observability.ipynb>) | 04_07 可观测性：Trace、日志、指标 | 10+7 |
| [04_08_performance](<04_engineering/04_08_performance.ipynb>) | 04_08 性能：并发、背压、缓存与容量估算 | 11+5 |
| [04_09_deployment](<04_engineering/04_09_deployment.ipynb>) | 04_09 部署：Dockerfile、K8s、CI 与灰度发布 | 10+8 |

## 05 企业业务系统集成

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [05_01_rest_webhook](<05_integration/05_01_rest_webhook.ipynb>) | 05_01 REST 接口与 Webhook：把「能调通」做成「敢上线」 | 9+8 |
| [05_02_mcp_integration](<05_integration/05_02_mcp_integration.ipynb>) | 05_02 MCP 集成：把 ERP 能力做成「标准插座」 | 7+10 |
| [05_03_database_transactions](<05_integration/05_03_database_transactions.ipynb>) | 05_03 数据库事务：让「扣库存 + 写订单 + 写审计」同生共死 | 9+8 |
| [05_04_identity_authz](<05_integration/05_04_identity_authz.ipynb>) | 05_04 身份与授权：JWT 校验、Token 交换、租户隔离 | 9+9 |
| [05_05_file_object_storage](<05_integration/05_05_file_object_storage.ipynb>) | 05_05 文件与对象存储：沙箱、去重、预签名、断点续传 | 6+8 |
| [05_06_business_systems](<05_integration/05_06_business_systems.ipynb>) | 05_06 业务系统适配器：邮件 / IM / OA / CRM 的统一接口 | 7+8 |
| [05_07_workflow_approval](<05_integration/05_07_workflow_approval.ipynb>) | 05_07 审批流对接：建单 → 回调 → 状态同步 → 超时升级 → 补偿 | 8+9 |
| [05_08_end_to_end_order_exception](<05_integration/05_08_end_to_end_order_exception.ipynb>) | 05_08 端到端：电商订单异常处理（ERP → WMS → MES → SOP → 分析 → 建议 → 审批 → 写回） | 8+12 |

## 06 Agent 评测体系

| Notebook | 说明 | cell（md+code） |
| --- | --- | --- |
| [06_01_task_success](<06_eval/06_01_task_success.ipynb>) | 06_01 任务成功率：从「跑一遍」到「CI 门禁」 | 9+9 |
| [06_02_tool_calling_accuracy](<06_eval/06_02_tool_calling_accuracy.ipynb>) | 06_02 工具调用准确率：选对工具 ≠ 用对工具 | 8+8 |
| [06_03_rag_eval](<06_eval/06_03_rag_eval.ipynb>) | 06_03 RAG 评测：召回、排序、忠实度，一条链路三个关卡 | 9+9 |
| [06_04_model_quality](<06_eval/06_04_model_quality.ipynb>) | 06_04 模型质量：准确率只是起点，校准才是终点 | 7+7 |
| [06_05_cost_eval](<06_eval/06_05_cost_eval.ipynb>) | 06_05 成本评测：每个任务到底烧了多少钱 | 8+6 |
| [06_06_performance_latency](<06_eval/06_06_performance_latency.ipynb>) | 06_06 性能与延迟：p95 才是用户体感 | 8+8 |
| [06_07_stability_recovery](<06_eval/06_07_stability_recovery.ipynb>) | 06_07 稳定性与恢复：故障是常态，不是意外 | 8+8 |
| [06_08_regression_replay](<06_eval/06_08_regression_replay.ipynb>) | 06_08 回归与重放：把「这次改动有没有变坏」变成一条命令 | 8+9 |

## 配套材料

- [大纲逐条对照](../docs/CURRICULUM.md)
- [Notebook 编写规范](../docs/SPEC.md)
- [综合案例 API 契约](../docs/API.md)
- [项目说明](../README.md)

_自动生成，共 51 个 Notebook。_