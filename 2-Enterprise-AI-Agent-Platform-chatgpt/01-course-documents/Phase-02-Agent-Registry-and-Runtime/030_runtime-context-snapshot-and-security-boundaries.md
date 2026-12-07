# 030｜Runtime Context Snapshot 与安全边界

## 1. 学习目标

设计可审计、可恢复的 RuntimeContext Snapshot。Snapshot 不是把整个 Python 对象 pickle 后存数据库，而是选择性保存可序列化、非敏感、可版本化的运行元数据。

## 2. 可以保存的内容

- tenant_id、task_id、execution_id、attempt_id；
- agent_id、agent_version_id；
- config schema version；
- model provider/model name（不含密钥）；
- 已授权工具 ID 与版本；
- knowledge base/document scope 的引用；
- policy version；
- 创建时间、correlation ID；
- 可用于恢复的稳定资源引用。

## 3. 禁止保存的内容

- API Key、密码、Access Token 明文；
- 活跃 Model Client；
- HTTP Client、数据库 AsyncSession；
- asyncio.Event、Task、Lock；
- 文件句柄、Socket；
- 未经筛选的完整用户敏感输入；
- 任意 Python 对象 pickle。

## 4. Snapshot Schema

```python
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict


class RuntimeContextSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int
    tenant_id: UUID
    task_id: UUID
    execution_id: UUID
    attempt_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    model_name: str
    policy_version: str
    created_at: datetime
```

生产版本应为工具、知识引用和执行预算增加专门的类型字段，并为不同 schema_version 定义迁移策略。

## 5. 恢复不是反序列化运行时对象

恢复流程：
1. 读取 Snapshot。
2. 验证 schema_version。
3. 重新验证 Task、Attempt 和租户归属。
4. 重新获取当前授权与 Secret。
5. 根据固定 AgentVersion 重新构建 RuntimeContext。
6. 结合 State Manager 的 Checkpoint 决定从何处继续。

不能把 Snapshot 当成绕过当前安全策略的通行证。用户权限或工具权限已撤销时，恢复过程必须重新执行授权判断。

## 6. 数据保留与隐私

Snapshot 可能包含业务标识和访问范围，应纳入数据分类、保留期限、租户隔离和删除策略。日志、Checkpoint、Snapshot 三者是不同的数据资产，不能因为“只是内部数据”就忽略治理。

## 7. 与 Checkpoint 的边界

- Runtime Snapshot：描述当时的运行环境与配置引用。
- Graph Checkpoint：描述工作流状态。
- Task/Execution/Attempt：描述业务执行生命周期。

三者通过稳定 ID 关联，但不应混为一张大 JSON 表。

## 8. 验收标准

- [ ] Snapshot 使用显式、版本化 Schema。
- [ ] 不含 Secret 明文和活跃资源对象。
- [ ] 恢复时重新验证租户与权限。
- [ ] AgentVersion 固定绑定可追溯。
- [ ] Snapshot、Checkpoint、业务状态分层保存。
- [ ] 有数据保留与删除策略。

## 9. Phase 2 中段小结

编号 016–030 已覆盖 Registry、Agent Definition/Version、Task/Execution/Attempt、幂等并发、Worker Lease、Heartbeat/Fencing Token，以及 RuntimeContext 的模型、构建和 Snapshot。

下一批 031–042 将进入 Execution Engine、LangGraph State、Tool Gateway、Streaming、Timeout/Cancellation、State Manager，以及 Scheduler 与 Audit 的集成验收。
