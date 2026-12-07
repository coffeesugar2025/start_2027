# 022｜Task Execution：执行记录模型

## 1. 学习目标

将业务任务与实际运行过程分离。一个 AgentTask 可以有一个或多个 TaskExecution；一个 TaskExecution 可以有多个 TaskAttempt。

## 2. 三层对象关系

| 对象 | 表达的问题 | 示例 |
|---|---|---|
| AgentTask | 用户要求系统做什么？ | 调查 INC-1001 |
| TaskExecution | 这项任务的一轮完整执行是什么？ | 第一次执行周期 |
| TaskAttempt | 这轮执行中的第几次具体尝试？ | 第 1 次 Worker 运行 |

例如 Attempt 1 因模型服务暂时不可用失败，Scheduler 可在同一 Execution 下创建 Attempt 2。若用户明确重新提交一个新的业务执行周期，则可创建新的 Execution，具体策略应统一定义。

## 3. TaskExecution 字段

- `id`
- `tenant_id`
- `task_id`
- `sequence_no`
- `status`
- `started_at`
- `completed_at`
- `result_payload`
- `last_error_code`
- `created_at`

约束：`UNIQUE(task_id, sequence_no)`，并确保 tenant 与 Task 归属一致。

## 4. TaskAttempt 字段

- `id`
- `tenant_id`
- `execution_id`
- `attempt_no`
- `status`
- `worker_id`
- `lease_token` 或 fencing token
- `started_at`
- `heartbeat_at`
- `finished_at`
- `error_code`
- `error_message`（脱敏）
- `checkpoint_ref`

约束：`UNIQUE(execution_id, attempt_no)`。不要覆盖失败 Attempt 的记录；每次重新运行创建新的 Attempt。

## 5. 状态与事务

Execution 状态表达整轮生命周期，Attempt 状态表达单次尝试。Attempt 失败不一定意味着 Execution 最终失败；只有重试策略耗尽或不可重试错误才将 Execution 标记为最终失败。

更新 Task、Execution、Attempt 时应遵循固定锁顺序，避免不同代码路径形成死锁。Phase 2 项目约定锁顺序为：

`AgentTask -> TaskExecution -> TaskAttempt`

## 6. 事务边界

创建 Task、Execution 和 OutboxEvent 的场景应在同一个数据库事务中完成。实际执行 Graph、模型调用和工具网络请求不能放在该事务里。Attempt 的开始和结束状态用短事务持久化。

## 7. 验收标准

- [ ] Task、Execution、Attempt 分表或明确分层。
- [ ] Attempt 历史不被覆盖。
- [ ] attempt_no 与 sequence_no 有唯一约束。
- [ ] Attempt 失败与 Execution 最终失败区分。
- [ ] 锁顺序固定且写入事务短小。

## 8. 下一节

下一节处理客户端重复提交和并发创建，建立幂等与请求指纹。
