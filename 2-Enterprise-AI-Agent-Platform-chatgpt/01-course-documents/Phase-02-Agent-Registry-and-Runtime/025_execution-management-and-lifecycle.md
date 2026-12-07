# 025｜Execution Management：执行生命周期

## 1. 学习目标

建立 Execution Management Service，负责一次 Task Execution 的创建、启动、Attempt 分配、完成、失败和重试决策。它管理生命周期，但不执行 Graph 本身。

## 2. 职责边界

Execution Management：
- 创建 Execution；
- 分配 Attempt 编号；
- 控制状态转换；
- 判定是否允许重试；
- 记录失败分类和下一次运行时间；
- 协调取消、超时和最终状态。

ExecutionEngine：
- 接收 RuntimeContext 和 Graph 输入；
- 执行 Graph；
- 产生结果、事件或异常；
- 不负责提交 Task 生命周期事务。

## 3. 状态模型

Attempt 可使用：

`CREATED -> CLAIMED -> RUNNING -> SUCCEEDED`

失败路径：

`RUNNING -> FAILED`

取消路径：

`RUNNING -> CANCEL_REQUESTED -> CANCELLED`

Execution 状态由其 Attempt 和重试策略推导，不应简单把某次 Attempt 的失败立即映射为最终失败。

## 4. Retry Policy

建议区分：
- retryable：临时模型服务错误、网络抖动、可恢复依赖故障。
- non-retryable：输入 Schema 错误、权限拒绝、Agent 配置非法。
- unknown：需要保守处理，不能无条件无限重试。

重试应受 `max_attempts`、任务截止时间、租户配额和错误分类约束。每次重试创建新的 Attempt，保留旧 Attempt 的诊断记录。

## 5. 状态持久化

状态更新使用短事务。执行前创建 Attempt 并提交；然后释放数据库事务，运行 Graph；执行完成后再开新事务持久化结果。不要在模型推理期间持有数据库行锁。

## 6. 错误分类

错误对象建议包含：
- stable `error_code`
- `retryable`
- `category`
- safe `message`
- `occurred_at`
- `correlation_id`

不要把 API Key、完整 Prompt 或敏感工具参数写入错误表。

## 7. 并发与状态竞争

Worker 可能重复收到同一消息；Execution Service 必须在数据库中原子验证状态和领取资格。消息队列 ACK 不能代替业务 Claim。后续 Lease 与 Fencing Token 进一步保护失联 Worker 的写入权。

## 8. 验收标准

- [ ] Execution 与 Attempt 职责清楚。
- [ ] 重试会创建新 Attempt。
- [ ] 错误有稳定分类与 retryable 标记。
- [ ] 状态变更由 Service 统一控制。
- [ ] 数据库事务不跨越 Agent 长时间执行。
- [ ] 最终失败由重试策略决定。

## 9. 下一节

下一节引入 Worker Lease，建立执行所有权与失联恢复的基础。
