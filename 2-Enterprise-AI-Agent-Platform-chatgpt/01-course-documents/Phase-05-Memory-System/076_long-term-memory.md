# 076 Long-term Memory 写入与提取

## 1. 学习目标

本节建立 Agent Long-term Memory 的写入和提取机制。

完成本节后，应能够：

- 区分对话历史、候选记忆和正式记忆；
- 设计长期记忆提取流程；
- 建立候选记忆验证机制；
- 实现记忆去重和冲突检测；
- 设计可配置的记忆写入策略；
- 防止不可信内容污染长期记忆。

## 2. Memory 的核心职责

Conversation History 不等于 Long-term Memory。

对话历史记录用户与 Agent 之间发生过什么，而长期记忆负责保留未来任务可能再次使用的信息。

例如：

| 信息 | 是否建议写入 |
|---|---|
| 用户长期偏好 Markdown | 是 |
| 用户正在建设 Agent 平台 | 是 |
| 当前一次性查询参数 | 通常否 |
| 当前任务执行到哪一步 | 通常否 |
| API Key 和 Password | 禁止 |
| 已确认的项目架构决策 | 是 |

记忆写入必须经过提取、验证和策略判断，不能直接把整段对话永久保存。

## 3. Memory Extraction Pipeline

```text
Conversation
     |
     v
Candidate Extraction
     |
     v
Schema Validation
     |
     v
Sensitive Data Detection
     |
     v
Confidence / Importance Scoring
     |
     v
Deduplication
     |
     v
Conflict Detection
     |
     v
Write Policy
     |
     v
Memory Repository
```

候选记忆与正式记忆必须是两个不同的业务概念。

## 4. Domain Model

建议路径：

`src/memory/domain/models.py`

```python
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID
from typing import Any


@dataclass
class MemoryCandidate:
    candidate_id: UUID
    tenant_id: UUID
    owner_id: UUID

    memory_type: str
    content: str

    source_conversation_id: UUID
    source_message_id: UUID

    confidence: float
    importance: float

    evidence: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    created_at: datetime | None = None


@dataclass
class MemoryRecord:
    memory_id: UUID
    tenant_id: UUID
    owner_id: UUID

    memory_type: str
    content: str

    source_reference: str
    confidence: float
    importance: float

    version: int = 1
    status: str = "ACTIVE"
```

实际工程中应使用 Pydantic Schema 或 SQLAlchemy ORM，并进行 UUID、长度和分数范围校验。

## 5. 提取器接口

`src/memory/application/extractor.py`

```python
from typing import Protocol


class MemoryExtractor(Protocol):

    async def extract(
        self,
        conversation_text: str,
        *,
        tenant_id: str,
        owner_id: str,
    ) -> list[dict]:
        ...
```

Extractor 只负责生成候选信息，不直接写数据库。

这样可以把模型调用与数据库持久化隔离。

## 6. 写入策略

`src/memory/application/write_policy.py`

```python
from dataclasses import dataclass


@dataclass
class MemoryWriteDecision:
    accepted: bool
    reason: str


class MemoryWritePolicy:

    def __init__(
        self,
        min_confidence: float = 0.75,
        min_importance: float = 0.50,
    ):
        self.min_confidence = min_confidence
        self.min_importance = min_importance

    def evaluate(self, candidate):

        if not candidate.content.strip():
            return MemoryWriteDecision(
                False,
                "empty_content",
            )

        if candidate.confidence < self.min_confidence:
            return MemoryWriteDecision(
                False,
                "confidence_too_low",
            )

        if candidate.importance < self.min_importance:
            return MemoryWriteDecision(
                False,
                "importance_too_low",
            )

        return MemoryWriteDecision(
            True,
            "accepted",
        )
```

注意：模型输出的 confidence 不能直接作为可信度证明。

还应结合来源可信度、证据、信息稳定性、用户授权和数据分类。

## 7. 去重与冲突检测

去重和冲突检测不是同一个问题。

例如：

- “用户使用 Python”
- “用户正在学习 Python”

二者相似，但不一定重复。

又例如：

- “项目数据库使用 SQLite”
- “项目数据库已经迁移到 PostgreSQL”

这属于状态变化，需要保留时间关系。

建议分别实现：

```text
MemoryDeduplicator
MemoryConflictDetector
MemoryWritePolicy
```

不要把所有逻辑塞进一个 LLM Prompt。

## 8. Application Service

```python
class MemoryExtractionService:

    def __init__(
        self,
        extractor,
        validator,
        deduplicator,
        conflict_detector,
        write_policy,
        repository,
    ):
        self.extractor = extractor
        self.validator = validator
        self.deduplicator = deduplicator
        self.conflict_detector = conflict_detector
        self.write_policy = write_policy
        self.repository = repository

    async def process(
        self,
        conversation_text,
        *,
        tenant_id,
        owner_id,
    ):

        candidates = await self.extractor.extract(
            conversation_text,
            tenant_id=tenant_id,
            owner_id=owner_id,
        )

        saved = []

        for candidate in candidates:

            if not self.validator.validate(candidate):
                continue

            if await self.deduplicator.is_duplicate(
                candidate,
                tenant_id=tenant_id,
                owner_id=owner_id,
            ):
                continue

            conflicts = await self.conflict_detector.detect(
                candidate,
                tenant_id=tenant_id,
                owner_id=owner_id,
            )

            if conflicts.requires_review:
                continue

            decision = self.write_policy.evaluate(candidate)

            if not decision.accepted:
                continue

            record = await self.repository.create(
                candidate
            )

            saved.append(record)

        return saved
```

该示例展示业务流程。生产实现还需要事务、并发保护、审计和幂等控制。

## 9. 安全设计

- 所有记忆必须绑定 tenant_id；
- 用户级记忆必须绑定 owner_id；
- 不允许模型决定跨租户写入；
- API Key、密码和访问令牌禁止写入普通 Memory；
- 对高风险记忆设置人工确认；
- 保存来源信息；
- 限制内容长度；
- 防止 Prompt Injection 污染记忆。

## 10. 测试设计

建议测试：

1. 正常对话能够提取候选记忆；
2. 空内容被拒绝；
3. 低可信度候选被拒绝；
4. 低重要性候选被拒绝；
5. 重复候选不会重复保存；
6. 不同 Tenant 的记忆不会被混合；
7. 模型异常不会影响主对话；
8. 敏感凭据不会进入 Memory；
9. 冲突候选进入人工审核流程；
10. 写入失败能够记录审计信息。

## 11. 验收标准

- 候选记忆与正式记忆分离；
- 提取器不直接持有数据库连接；
- 写入策略独立；
- 去重和冲突检测独立；
- 来源可追踪；
- Tenant 和 Owner 隔离；
- 写入操作具备幂等能力。

## 12. 本节总结

长期记忆不是对话历史的简单复制。

它是一个包含候选提取、校验、去重、冲突检测和写入策略的独立业务流程。
