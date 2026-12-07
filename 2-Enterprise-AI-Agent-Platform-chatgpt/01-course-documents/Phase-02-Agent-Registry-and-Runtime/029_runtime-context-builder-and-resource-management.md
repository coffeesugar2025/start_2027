# 029｜Runtime Context Builder 与资源管理

## 1. 学习目标

把 Registry Version、可信 Identity、Secret、Tool Authorization、Knowledge Scope 和资源客户端装配成 RuntimeContext。Builder 是装配层，不执行 Agent Graph。

## 2. Builder 输入

建议 `RuntimeContextBuildRequest` 包含：
- 已持久化的 Task/Execution/Attempt 标识；
- 可信 IdentityContext；
- 固定的 `agent_version_id`；
- 执行策略（timeout、budget 等）；
- Trace/Correlation Context。

不要只传一个 task_id 后让 Builder 随意读取客户端传入的租户或 Agent 配置。

## 3. 构建步骤

1. 从数据库加载 Task、Execution、Attempt。
2. 验证三者 tenant 归属和状态。
3. 根据 Task 固定的 version ID 加载 AgentVersion。
4. 校验版本状态和配置 schema。
5. 解析 Secret Reference（不持久化明文）。
6. 根据 Identity 和 Policy 构建 ToolContext。
7. 构建 KnowledgeContext 与 ACL scope。
8. 创建 HTTP/Model/Tool Client。
9. 以 AsyncExitStack 管理资源。
10. 返回 RuntimeContext 和资源管理句柄。

## 4. AsyncExitStack 示例

```python
from contextlib import AsyncExitStack
from dataclasses import dataclass


@dataclass
class BuiltRuntime:
    context: object
    stack: AsyncExitStack


async def build_runtime(request) -> BuiltRuntime:
    stack = AsyncExitStack()
    await stack.__aenter__()

    try:
        http_client = await stack.enter_async_context(
            create_http_client()
        )
        model_client = await stack.enter_async_context(
            create_model_client(request, http_client)
        )

        context = assemble_runtime_context(
            request=request,
            http_client=http_client,
            model_client=model_client,
        )
        return BuiltRuntime(context=context, stack=stack)
    except Exception:
        await stack.aclose()
        raise
```

`create_http_client()` 等为项目适配器接口示意。真实实现需定义 Protocol、超时、连接池、关闭语义和异常分类。

## 5. Secret Resolver

```python
from typing import Protocol


class SecretResolver(Protocol):
    async def resolve(self, reference: str) -> str: ...
```

Secret 只在需要使用的运行时组件中短暂存在。不要写入 RuntimeContext Snapshot、日志、Trace、异常详情或 Graph State。

## 6. 资源管理规则

- 每个 Attempt 拥有独立资源生命周期。
- 构建失败时关闭已创建资源。
- 正常执行结束、超时、取消、异常时都要关闭资源。
- 不把 AsyncSession 放进 RuntimeResources 长时间持有。
- 数据库 Session 在短事务边界内创建和关闭。
- 连接池大小要结合 Worker 并发数计算，避免 Worker 扩容后耗尽 DB。

## 7. 验收标准

- [ ] Builder 加载 Task 固定版本。
- [ ] Builder 验证 tenant/attempt 状态。
- [ ] SecretResolver 返回值不被持久化。
- [ ] ToolContext 根据授权策略构建。
- [ ] 资源构建失败会清理已创建资源。
- [ ] 正常、异常、取消路径都释放资源。

## 8. 下一节

下一节定义 RuntimeContext Snapshot，明确哪些信息可持久化用于审计和恢复。
