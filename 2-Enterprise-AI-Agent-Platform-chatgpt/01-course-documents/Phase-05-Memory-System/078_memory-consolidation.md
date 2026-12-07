# 078 Memory Consolidation 与摘要压缩

## 1. 学习目标

本节学习长期记忆的归并、冲突处理和摘要压缩。

完成后应能够：

- 识别重复记忆；
- 区分重复与事实变化；
- 设计 Consolidation Pipeline；
- 处理新旧记忆冲突；
- 保留摘要来源；
- 实现版本保护和并发控制。

## 2. 为什么需要 Consolidation

长期记忆持续写入后，容易出现：

- 重复记录；
- 相似表达；
- 过时事实；
- 互相矛盾的信息；
- 过长的项目背景；
- 检索噪声。

例如：

```text
项目使用 Python 开发 Agent。
项目正在建设企业级 Agent 平台。
Agent 项目主要使用 Python。
```

这几条可能可以归并。

但：

```text
项目最初使用 SQLite。
项目后来迁移到 PostgreSQL。
```

这是状态变化，不能简单当作重复删除。

## 3. Consolidation Pipeline

```text
Existing Memories
       |
       v
Candidate Grouping
       |
       v
Similarity Analysis
       |
       v
Conflict Detection
       |
       v
Merge / Supersede / Keep / Archive
       |
       v
Summary Generation
       |
       v
Evidence Validation
       |
       v
Persist New Version
```

## 4. 归并操作类型

| 操作 | 说明 |
|---|---|
| MERGE | 合并多条记忆 |
| SUPERSEDE | 新事实取代旧状态 |
| KEEP | 保留独立记忆 |
| ARCHIVE | 归档历史记忆 |
| REJECT | 拒绝不可信候选 |
| REVIEW | 需要人工审核 |

LLM 可以提出归并建议，但不能独立决定删除数据库历史记录。

## 5. 冲突模型

```python
from dataclasses import dataclass


@dataclass
class MemoryConflict:
    memory_a_id: str
    memory_b_id: str

    conflict_type: str
    explanation: str

    requires_review: bool
```

冲突类型：

- TEMPORAL：时间变化；
- LOGICAL：逻辑矛盾；
- SOURCE：来源冲突；
- OWNERSHIP：归属不一致；
- VERSION：版本不一致。

## 6. 摘要压缩

摘要必须保留：

- 核心事实；
- 重要约束；
- 时间信息；
- 来源；
- 不确定性；
- 决策状态；
- 生效条件。

原始信息：

```text
项目最初考虑 SQLite。
后来发现多租户并发访问和事务需求较高。
最终决定采用 PostgreSQL。
```

不合格摘要：

```text
项目使用数据库。
```

合格摘要：

```text
项目最终选用 PostgreSQL。
此前考虑过 SQLite，但由于多租户并发和事务需求调整方案。
```

## 7. Consolidation Service

```python
class MemoryConsolidationService:

    def __init__(
        self,
        grouping_service,
        conflict_detector,
        merge_planner,
        repository,
    ):
        self.grouping_service = grouping_service
        self.conflict_detector = conflict_detector
        self.merge_planner = merge_planner
        self.repository = repository

    async def create_plans(
        self,
        *,
        tenant_id,
        owner_id,
    ):

        groups = await self.grouping_service.find_groups(
            tenant_id=tenant_id,
            owner_id=owner_id,
        )

        plans = []

        for group in groups:

            conflicts = await self.conflict_detector.detect(
                group
            )

            plan = await self.merge_planner.create_plan(
                group=group,
                conflicts=conflicts,
            )

            plans.append(plan)

        return plans
```

这里先生成计划，不直接修改数据库。

## 8. 并发控制

两个 Worker 可能同时处理同一组记忆。

建议使用：

- 乐观锁 version；
- 数据库行锁；
- 幂等操作 ID；
- 唯一约束；
- 归并前后快照。

推荐流程：

```text
短事务：读取记录和版本
        |
        v
事务外：执行模型摘要和冲突分析
        |
        v
短事务：检查版本并提交
```

不要在模型调用期间持有数据库事务。

如果版本已经变化，应重新计算，而不是覆盖新数据。

## 9. 摘要版本管理

建议保存：

- summary_version；
- source_memory_ids；
- generated_at；
- model_name；
- prompt_version；
- source_hash；
- validation_status。

摘要应能够追溯到原始记忆。

## 10. 测试设计

- 重复记忆能够归并；
- 时间变化不会被错误合并；
- 冲突能够识别；
- 摘要保留关键约束；
- 摘要保留来源；
- 并发归并不会覆盖新数据；
- 模型失败不会删除原始记忆；
- 旧版本不能覆盖新版本；
- 归并操作具备幂等性。

## 11. 验收标准

- 归并操作类型明确；
- 冲突处理可审计；
- 摘要可以追溯；
- 原始记忆不会因模型失败而丢失；
- 并发归并具备版本保护。
