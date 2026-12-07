# 081 Memory 与 RAG 的边界及协作

## 1. 学习目标

本节明确 Agent Memory 与 RAG Knowledge Base 的边界。

完成后应能够：

- 区分 Memory 和 RAG；
- 设计统一检索入口；
- 明确数据归属；
- 设计联合上下文；
- 处理冲突来源；
- 控制 Token Budget。

## 2. 核心区别

| 维度 | Memory | RAG |
|---|---|---|
| 数据来源 | 对话、决策、Agent 经验 | 文档、网页、知识库 |
| 所有者 | User、Project、Agent | Tenant、Knowledge Source |
| 生命周期 | 用户或项目生命周期 | 文档版本和知识治理 |
| 更新方式 | 提取、合并、用户修改 | Ingestion、Reindex |
| 目标 | 历史上下文 | 外部知识依据 |
| 权限 | Owner、Scope、Tenant | ACL、Document Permission |

二者都可能使用 Embedding 和 Vector Database，但业务模型不能混为一体。

## 3. 数据归属判断

例如：

```text
用户当前项目使用 PostgreSQL。
```

更适合 Project Memory。

```text
企业 SOP 规定数据库恢复必须先执行备份验证。
```

更适合 Knowledge Base。

```text
当前任务执行到第三步。
```

通常属于 Task Runtime State。

不要把所有信息都写入 Memory。

## 4. Context Assembly 架构

```text
Current Request
      |
      v
Context Planner
      |
      +----------------+
      |                |
      v                v
Memory Retrieval   RAG Retrieval
      |                |
      v                v
Memory Results     Knowledge Results
      |                |
      +--------+-------+
               |
               v
       Permission Validation
               |
               v
       Source / Conflict Analysis
               |
               v
       Context Ranking
               |
               v
       Token Budget
               |
               v
       Final Agent Context
```

Memory 和 RAG 的授权必须保持各自独立。

## 5. 冲突处理

Memory：

```text
项目当前使用 PostgreSQL。
```

旧版 RAG 文档：

```text
项目使用 SQLite。
```

不能让模型随机选择。

需要结合：

- 文档版本；
- Memory 更新时间；
- 来源可信度；
- 项目状态；
- 生效时间；
- 决策记录。

最终上下文应保留来源和冲突信息。

## 6. Context Request

```python
from dataclasses import dataclass


@dataclass
class ContextRequest:
    query: str
    tenant_id: str
    user_id: str
    project_id: str | None

    include_memory: bool = True
    include_knowledge: bool = True


@dataclass
class ContextSource:
    source_type: str
    source_id: str
    content: str
    score: float
    metadata: dict
```

## 7. Context Assembly Service

```python
class ContextAssemblyService:

    def __init__(
        self,
        memory_retriever,
        knowledge_retriever,
        permission_service,
        budget_manager,
    ):
        self.memory_retriever = memory_retriever
        self.knowledge_retriever = knowledge_retriever
        self.permission_service = permission_service
        self.budget_manager = budget_manager

    async def assemble(self, request):

        memory_results = []
        knowledge_results = []

        if request.include_memory:
            memory_results = await self.memory_retriever.retrieve(
                request
            )

        if request.include_knowledge:
            knowledge_results = await self.knowledge_retriever.retrieve(
                request
            )

        authorized_memory = await self.permission_service.filter_memory(
            memory_results,
            request,
        )

        authorized_knowledge = await self.permission_service.filter_knowledge(
            knowledge_results,
            request,
        )

        return self.budget_manager.allocate(
            memory=authorized_memory,
            knowledge=authorized_knowledge,
        )
```

## 8. Token Budget

预算应由任务类型决定。

| 任务 | Memory | RAG |
|---|---|---|
| 延续历史项目 | 高 | 中 |
| 查询企业制度 | 低 | 高 |
| 用户偏好问答 | 高 | 低 |
| 故障调查 | 中 | 高 |
| 新任务 | 低 | 中 |

必须保留系统指令和当前用户输入空间。

## 9. 测试设计

- 历史项目问题能够使用 Memory；
- 企业知识问题能够使用 RAG；
- 两类结果可以组合；
- 冲突来源得到保留；
- 无权限知识不会进入上下文；
- Token Budget 生效；
- Memory 失败时按策略降级；
- RAG 失败时不会伪造引用。

## 10. 验收标准

- Memory 和 RAG 职责清晰；
- 检索服务保持独立；
- Context Assembly 统一组合；
- 来源信息可追踪；
- 冲突不被静默覆盖。
