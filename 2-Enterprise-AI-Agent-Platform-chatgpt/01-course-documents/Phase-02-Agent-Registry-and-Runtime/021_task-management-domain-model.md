# 021｜Task Management：任务领域模型

## 1. 学习目标

定义 AgentTask：它代表用户提交的一项业务工作，而不是一次底层执行尝试。Task 需要保留输入、租户、请求主体、幂等信息和固定 Agent Version。

## 2. Task 核心字段

- `id`
- `tenant_id`
- `agent_id`
- `agent_version_id`
- `created_by`
- `input_payload` JSONB
- `status`
- `idempotency_key`
- `request_hash`
- `correlation_id`
- `created_at`、`updated_at`

对多租户系统，`agent_id` 与 `agent_version_id` 的关联必须验证属于同一个 tenant 和 Agent。

## 3. 状态机

```text
PENDING -> QUEUED -> RUNNING -> SUCCEEDED
                       |       FAILED
                       |
                       v
                CANCEL_REQUESTED -> CANCELLED
```

实际实现可允许 FAILED 后通过新 Execution 重试，也可以由策略决定是否重新排队。状态迁移必须集中管理，不允许任意字段更新。

## 4. 状态语义

- PENDING：已创建，尚未排队。
- QUEUED：已进入调度队列。
- RUNNING：存在活跃执行。
- SUCCEEDED：业务任务成功完成。
- FAILED：任务最终失败。
- CANCEL_REQUESTED：已提出取消请求，尚未确认停止。
- CANCELLED：执行已停止并完成取消状态落库。

取消请求不是取消完成。外部工具调用可能无法被瞬间中断，系统必须记录实际结果。

## 5. 输入与输出

`input_payload` 应经 Agent Version 对应的输入 Schema 校验。不要直接把任意 JSON 作为 Prompt 或 Tool 参数。输出可单独保存，或通过 Execution/Artifact 关联，避免一个巨大 JSON 字段承担所有运行记录。

## 6. 数据库约束

- tenant_id 非空。
- agent_version_id 非空。
- 状态 CHECK。
- `(tenant_id, idempotency_key)` 部分唯一索引（仅当 key 非空）。
- created_at、tenant_id、status 等查询索引。
- 组合外键确保 Agent、Version 和 Task 租户一致。

## 7. 验收标准

- [ ] Task 与 Execution/Attempt 概念分离。
- [ ] Task 固定 Agent Version。
- [ ] 状态转换有明确规则。
- [ ] 输入经过版本化 Schema 校验。
- [ ] 幂等键按租户作用域唯一。
- [ ] 取消请求与取消完成区分。

## 8. 下一节

下一节设计 TaskExecution 和 TaskAttempt，表达完整执行与单次尝试的关系。
