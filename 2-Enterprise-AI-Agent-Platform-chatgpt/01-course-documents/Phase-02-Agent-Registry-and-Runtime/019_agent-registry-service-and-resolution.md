# 019｜Agent Registry：注册与查询服务

## 1. 学习目标

实现 Registry 的核心应用能力：创建 Definition、管理 Version、查询 Agent、发布版本、解析默认版本。Registry 是管理面服务，不是 Agent 执行引擎。

## 2. 核心接口

```python
from typing import Protocol
import uuid


class AgentRegistry(Protocol):
    async def get_definition(
        self, tenant_id: uuid.UUID, agent_id: uuid.UUID
    ): ...

    async def get_version(
        self, tenant_id: uuid.UUID, version_id: uuid.UUID
    ): ...

    async def resolve_published_version(
        self, tenant_id: uuid.UUID, agent_key: str
    ): ...
```

接口应显式包含 tenant scope。不要提供不带租户上下文的 `get_agent(id)` 给普通业务路径使用。

## 3. 默认版本解析

解析流程：

1. 根据可信 tenant scope 和 `agent_key` 查 Definition。
2. 验证 Definition 为 ACTIVE。
3. 读取 Registry 当前默认 Version ID。
4. 验证 Version 属于该 Definition 和租户。
5. 验证 Version 状态允许新任务引用。
6. 返回包含 Definition、Version 和配置快照的 DTO。

Task 创建成功后，保存解析出的 `agent_version_id`。不要在 Worker 执行时重新解析默认版本。

## 4. 默认版本指针

可以在 Definition 上保存 `default_version_id`，也可以单独使用版本指针表。无论哪种设计，都要确保指针只能指向同一个 Agent、同一租户且已发布的 Version。

并发发布时使用事务和锁控制指针更新，避免两个发布请求互相覆盖。

## 5. 缓存策略

Registry 读多写少，可考虑缓存已发布的不可变 Version 快照：
- Cache key 必须包含 tenant 与 version ID。
- 发布/撤销时失效相关缓存。
- 缓存未命中回源数据库。
- 撤销版本时要考虑缓存传播延迟和执行安全。
- 高风险场景应在任务创建或执行边界重新校验版本状态。

缓存不能成为版本真实性的唯一来源。

## 6. 错误模型

建议区分：
- AgentNotFound
- AgentInactive
- VersionNotFound
- VersionNotPublished
- VersionRevoked
- TenantScopeViolation
- InvalidAgentConfiguration

对外 API 再映射为稳定错误码，不暴露内部 SQL。

## 7. 验收标准

- [ ] Registry 查询显式接受 tenant scope。
- [ ] 默认版本解析只返回允许引用的版本。
- [ ] 发布和默认指针更新具有事务边界。
- [ ] Task 创建后固定 version ID。
- [ ] 缓存 key 和失效策略包含租户边界。

## 8. 下一节

下一节将 Registry Service 暴露为 API，并处理输入输出 Schema、权限和审计。
