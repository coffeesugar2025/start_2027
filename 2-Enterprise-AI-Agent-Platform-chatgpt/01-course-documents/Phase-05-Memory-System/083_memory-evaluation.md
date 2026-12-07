# 083 Memory Evaluation、测试与综合实战

## 1. 学习目标

本节完成 Memory System 的评估和综合集成。

完成后应能够：

- 建立 Memory Evaluation Dataset；
- 评估记忆提取质量；
- 评估检索效果；
- 测试冲突和过期场景；
- 验证安全隔离；
- 完成 Memory 与 Agent Runtime 集成。

## 2. 评估维度

| 维度 | 指标 |
|---|---|
| Extraction | Precision、Recall |
| Retrieval | Recall@K、MRR、NDCG |
| Relevance | 相关性评分 |
| Freshness | 过期记忆命中率 |
| Conflict | 冲突识别准确率 |
| Security | 越权访问率 |
| Cost | Token、Embedding 和存储成本 |
| Reliability | 写入失败率、检索延迟 |

## 3. Evaluation Dataset

建议每个测试样本包含：

```json
{
  "case_id": "memory-001",
  "conversation": "用户明确说明项目使用 PostgreSQL",
  "expected_memories": [
    {
      "type": "PROJECT_CONTEXT",
      "content": "项目使用 PostgreSQL"
    }
  ],
  "expected_retrieval_queries": [
    {
      "query": "项目使用什么数据库",
      "expected_memory_ids": ["memory-001"]
    }
  ]
}
```

测试集必须包含正例、负例、冲突、过期和跨租户场景。

## 4. Extraction Metrics

Precision：

```text
正确提取的记忆数量
--------------------
系统提取的记忆总数量
```

Recall：

```text
正确提取的记忆数量
--------------------
应该提取的记忆总数量
```

Precision 过低意味着噪声过多。

Recall 过低意味着重要信息容易遗漏。

## 5. Retrieval Metrics

Recall@K：

```text
Top K 检索结果中相关记忆数量
----------------------------
全部相关记忆数量
```

MRR：

```text
1 / 第一个相关结果的排名
```

NDCG 用于评估排序质量，适合存在不同相关性等级的检索数据集。

## 6. Security Metrics

安全测试不能只统计正常检索成功率。

必须关注：

- Cross Tenant Leakage；
- Unauthorized Retrieval；
- Unauthorized Deletion；
- Sensitive Data Persistence；
- Prompt Injection Success；
- Permission Revocation Failure。

安全指标的目标是将越权访问降为零。

## 7. 综合架构

```text
Conversation
     |
     v
Memory Extraction
     |
     v
Candidate Validation
     |
     v
Write Policy
     |
     v
Memory Repository
     |
     v
Memory Retrieval
     |
     v
Ranking
     |
     v
Context Assembly
     |
     v
LangGraph Runtime
```

## 8. 推荐测试目录

```text
tests/
  memory/
    unit/
      test_extraction.py
      test_write_policy.py
      test_deduplication.py
      test_conflict_detection.py
      test_retrieval_ranking.py
      test_lifecycle.py

    integration/
      test_memory_repository.py
      test_vector_retrieval.py
      test_memory_rag_integration.py
      test_langgraph_memory_node.py

    security/
      test_tenant_isolation.py
      test_owner_authorization.py
      test_prompt_injection.py
      test_sensitive_data.py

    evaluation/
      test_extraction_metrics.py
      test_recall_at_k.py
      test_memory_freshness.py
```

## 9. 综合验收清单

- [ ] Memory Candidate 与 Memory Record 分离；
- [ ] Extraction Pipeline 完整；
- [ ] Write Policy 可配置；
- [ ] 去重和冲突检测独立；
- [ ] Hybrid Retrieval 可用；
- [ ] Ranking 可解释；
- [ ] Token Budget 生效；
- [ ] 生命周期管理完整；
- [ ] Tenant Isolation 完整；
- [ ] 用户删除请求可传播；
- [ ] Memory 与 RAG 边界明确；
- [ ] LangGraph 集成不污染 Graph State；
- [ ] Checkpoint 恢复后重新授权；
- [ ] Memory Evaluation Dataset 建立；
- [ ] 关键安全测试覆盖。

## 10. 本节总结

Memory 系统的质量不能只通过“能否保存和读取”来判断。

还必须评估提取准确性、检索效果、时效性、权限隔离和系统成本。

至此，Phase 5 的 Memory System 核心内容完成。

## 9. 测试设计（Testing）

### 9.1 Unit Tests

验证以下能力：

- Memory 写入和读取。
- Memory Retrieval 相关性排序。
- Memory Consolidation 摘要压缩。
- Memory Lifecycle 过期处理。
- Tenant Isolation 数据隔离。
- Memory 与 RAG 协同检索。

### 9.2 Integration Tests

验证完整 Memory 工作流：

1. 创建 Tenant。
2. 写入多条 Memory。
3. 执行 Memory Retrieval。
4. 执行相关性排序。
5. 执行 Memory Consolidation。
6. 验证过期 Memory 不再参与检索。
7. 验证不同 Tenant 之间的数据隔离。

### 9.3 Failure Tests

验证：

- Memory 写入失败。
- Embedding 服务不可用。
- Retrieval 超时。
- 数据库事务回滚。
- 重复写入。
- 并发更新。
- Tenant 越权访问。

## 10. 验收标准（Acceptance Criteria）

课程完成后，应满足以下验收条件：

- [ ] Memory 写入和提取功能正常。
- [ ] Retrieval 能够按照相关性排序。
- [ ] Consolidation 能够压缩和合并记忆。
- [ ] Lifecycle 能够处理过期记忆。
- [ ] Tenant Isolation 测试通过。
- [ ] Memory 与 RAG 能够协同工作。
- [ ] LangGraph Runtime 集成测试通过。
- [ ] 单元测试和集成测试全部通过。
- [ ] 不同 Tenant 的 Memory 不会发生数据泄漏。
- [ ] 能够完成 Memory 综合实战。
