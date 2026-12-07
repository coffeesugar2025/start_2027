# 077 Memory Retrieval 与相关性排序

## 1. 学习目标

本节建立长期记忆检索系统。

完成后应能够：

- 设计 Memory Retrieval Pipeline；
- 理解语义检索与关键词检索；
- 设计 Hybrid Retrieval；
- 实现多维度相关性排序；
- 设计时间衰减；
- 控制检索数量和 Token 消耗。

## 2. 检索流程

```text
Current Query
     |
     v
Query Understanding
     |
     v
Scope Resolution
     |
     v
Semantic Search
     |
     +------ Keyword Search
     |
     v
Candidate Merge
     |
     v
Deduplication
     |
     v
Authorization
     |
     v
Reranking
     |
     v
Token Budget
     |
     v
Memory Context
```

## 3. 检索 Scope

常见 Scope：

| Scope | 含义 |
|---|---|
| USER | 用户级 |
| PROJECT | 项目级 |
| AGENT | Agent 级 |
| CONVERSATION | 会话级 |
| TENANT | 租户共享级 |

检索前必须明确 tenant_id、owner_id、Agent 身份和允许的 Scope。

不能只因为记忆与问题相关，就默认允许访问。

## 4. 检索接口

`src/memory/domain/retrieval.py`

```python
from dataclasses import dataclass
from typing import Protocol


@dataclass
class MemorySearchQuery:
    text: str
    tenant_id: str
    owner_id: str
    scope: str
    limit: int = 20


@dataclass
class MemorySearchResult:
    memory_id: str
    content: str

    semantic_score: float
    keyword_score: float
    importance_score: float
    confidence_score: float

    created_at: str


class MemoryRetriever(Protocol):

    async def search(
        self,
        query: MemorySearchQuery,
    ) -> list[MemorySearchResult]:
        ...
```

## 5. Semantic Search

语义检索使用 Embedding 表示查询和记忆。

优点：

- 支持不同表达方式；
- 适合自然语言查询；
- 可以发现概念相关内容。

缺点：

- 可能返回语义相近但事实不同的信息；
- 对精确编号和专有名词不一定理想。

## 6. Keyword Search

关键词检索可使用 PostgreSQL Full Text Search、BM25 或倒排索引。

优点：

- 专有名词匹配准确；
- 适合项目名称、错误码和技术组件；
- 结果相对容易解释。

缺点：

- 同义表达能力有限；
- 复杂语义理解能力不足。

## 7. Hybrid Retrieval

推荐将语义召回与关键词召回合并。

```text
Semantic Results
       |
       +------ Candidate Merge
       |              |
Keyword Results       v
                  Deduplicate
                       |
                       v
                    Rerank
```

候选合并可以使用 Reciprocal Rank Fusion。

```python
def reciprocal_rank_fusion(
    ranked_lists,
    k=60,
):
    scores = {}

    for results in ranked_lists:
        for rank, item in enumerate(results, start=1):
            item_id = item.memory_id

            scores[item_id] = (
                scores.get(item_id, 0.0)
                + 1.0 / (k + rank)
            )

    return sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )
```

## 8. 相关性评分

教学阶段可以使用：

```python
def calculate_score(
    semantic,
    keyword,
    importance,
    confidence,
    recency,
):
    return (
        semantic * 0.35
        + keyword * 0.20
        + importance * 0.20
        + confidence * 0.15
        + recency * 0.10
    )
```

权重不是固定标准，应使用真实查询数据进行调优。

特别注意：权限不能作为普通评分项。

无权限的记忆必须直接排除，不能因为相关性高而返回。

## 9. 时间衰减

```python
import math


def recency_score(
    age_days: float,
    half_life_days: float,
) -> float:

    age_days = max(age_days, 0)

    return math.exp(
        -math.log(2)
        * age_days
        / half_life_days
    )
```

不同 Memory Type 应使用不同生命周期策略。

稳定偏好不应该和临时任务状态使用相同的衰减规则。

## 10. Retrieval Service

```python
class MemoryRetrievalService:

    def __init__(
        self,
        retriever,
        permission_service,
        reranker,
    ):
        self.retriever = retriever
        self.permission_service = permission_service
        self.reranker = reranker

    async def retrieve(
        self,
        query,
        *,
        tenant_id,
        owner_id,
        scope,
        limit=5,
    ):

        candidates = await self.retriever.search(
            MemorySearchQuery(
                text=query,
                tenant_id=tenant_id,
                owner_id=owner_id,
                scope=scope,
                limit=limit * 4,
            )
        )

        authorized = []

        for item in candidates:

            allowed = await self.permission_service.can_read(
                tenant_id=tenant_id,
                owner_id=owner_id,
                memory=item,
            )

            if allowed:
                authorized.append(item)

        ranked = await self.reranker.rank(
            query=query,
            candidates=authorized,
        )

        return ranked[:limit]
```

正式项目应使用明确的 Request Schema 和服务端身份上下文。

## 11. Token Budget

Memory Context 必须有独立预算。

需要控制：

- 最大返回条数；
- 最大字符数；
- 最大 Token 数；
- 单条记忆最大长度；
- 优先级；
- 截断策略。

不能让历史记忆挤占当前任务必须使用的上下文。

## 12. 测试设计

- 语义检索能够找到相关记忆；
- 关键词检索命中专有名词；
- Hybrid Retrieval 能合并结果；
- 重复候选能够去重；
- 时间衰减计算正确；
- 无权限记忆不会返回；
- Token Budget 生效；
- 不同 Scope 严格隔离；
- 排序结果可解释；
- 空查询和异常查询受到正确处理。

## 13. 验收标准

- 检索接口与具体向量数据库解耦；
- 支持多路召回；
- 支持可解释排序；
- 权限过滤位于最终返回之前；
- 检索数量和 Token 可控。
