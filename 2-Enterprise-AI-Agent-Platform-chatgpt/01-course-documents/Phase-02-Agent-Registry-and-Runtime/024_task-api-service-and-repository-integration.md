# 024｜Task API、Service 与 Repository 集成

## 1. 学习目标

完成 Task Management 的应用链路：API 接收请求，Service 执行业务校验，Repository 持久化，事务中写入 Execution 和 Outbox 事件。

## 2. API 草案

```text
POST /api/v1/tasks
GET  /api/v1/tasks/{task_id}
GET  /api/v1/tasks
POST /api/v1/tasks/{task_id}/cancel
```

创建接口返回 `202 Accepted`，表示任务已被系统接受，不代表 Agent 已完成。

## 3. CreateTask 流程

```text
HTTP Request
   |
Authenticate + Authorize
   |
Validate Agent Input Schema
   |
Resolve Published Agent Version
   |
Compute Idempotency Hash
   |
BEGIN DB TRANSACTION
   |-- INSERT AgentTask
   |-- INSERT TaskExecution
   |-- INSERT OutboxEvent
   |
COMMIT
   |
202 Accepted
```

Task、Execution、OutboxEvent 必须在同一个 PostgreSQL 事务中提交。消息由 Dispatcher 在事务提交后异步发布。

## 4. Service 伪代码

```python
async def create_task(command, identity, uow):
    agent = await registry.resolve_for_new_task(
        tenant_id=identity.tenant_id,
        agent_key=command.agent_key,
    )
    validated_input = agent.input_schema.model_validate(command.input)

    request_hash = hash_canonical_request(
        agent_key=command.agent_key,
        payload=validated_input.model_dump(mode="json"),
    )

    async with uow:
        existing = await uow.tasks.find_by_idempotency_key(
            identity.tenant_id, command.idempotency_key
        )
        if existing:
            ensure_same_hash(existing.request_hash, request_hash)
            return existing

        task = build_task(
            identity=identity,
            agent_version_id=agent.version_id,
            request_hash=request_hash,
            payload=validated_input,
        )
        await uow.tasks.add(task)
        execution = build_initial_execution(task)
        await uow.executions.add(execution)
        await uow.outbox.add(build_execution_requested_event(task, execution))
        await uow.commit()

    return task
```

此代码是流程示意。真实实现还必须正确处理并发唯一冲突、事务回滚、审计事件和 Outbox payload schema。

## 5. Tenant Scope

查询 Task 时必须同时匹配 task ID 和可信 tenant ID。不要仅凭 UUID 不易猜测就认为不需要授权过滤。管理员跨租户访问应走单独授权路径并审计。

## 6. 取消 API

取消接口只记录 `CANCEL_REQUESTED` 或相应控制信号，不应在 HTTP 请求里强行终止 Worker 线程。Worker/Execution Engine 在安全检查点观察取消信号后停止，并最终持久化 `CANCELLED`。

## 7. 验收标准

- [ ] Task 创建返回 202 和 task_id。
- [ ] Task/Execution/Outbox 同事务提交。
- [ ] 查询按可信 tenant scope 过滤。
- [ ] 幂等冲突按规则返回已有 Task 或 409。
- [ ] 取消请求与实际停止分离。
- [ ] API 不直接执行长时间 Agent 工作。

## 8. 下一节

下一节设计 Execution Management Service，管理执行生命周期、Attempt 和重试边界。
