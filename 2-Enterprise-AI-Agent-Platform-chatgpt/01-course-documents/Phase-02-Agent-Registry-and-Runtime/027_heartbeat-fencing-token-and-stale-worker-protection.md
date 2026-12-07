# 027｜Heartbeat、Fencing Token 与执行安全

## 1. 学习目标

Heartbeat 用于报告 Worker 活跃状态；Fencing Token 用于阻止旧 Worker 在 Lease 被新 Worker 接管后继续修改业务状态。二者解决不同问题，需要配合使用。

## 2. Heartbeat

Worker 按固定间隔更新 `heartbeat_at` 并续租。建议续租间隔明显短于 Lease 时长，例如 Lease 30 秒、每 10 秒续租一次。实际参数应结合调度抖动、数据库延迟和 Worker 暂停时间压测决定。

Heartbeat 记录：
- worker_id
- attempt_id
- heartbeat_at
- lease_expires_at
- fencing_token
- worker_status

不要只用进程级 Heartbeat 推断某个 Attempt 正常；应有 Attempt/Lease 维度的状态。

## 3. Fencing Token

假设 Worker A 获得 token=41。A 暂停后 Lease 过期，Worker B 接管并获得 token=42。即使 A 恢复，它持有的 token=41 已过期。

所有关键写入必须要求提交的 token 等于数据库当前 token：

```sql
UPDATE task_attempts
SET heartbeat_at = NOW()
WHERE id = :attempt_id
  AND worker_id = :worker_id
  AND fencing_token = :token
  AND lease_expires_at > NOW();
```

如果更新行数为 0，说明 Worker 已失去所有权或状态不再允许续租。

## 4. 单调递增

Fencing Token 必须在同一执行所有权序列中单调递增。不要用随机 UUID 代替有序 token。可通过数据库原子递增字段或独立序列实现。

## 5. 外部副作用的特殊问题

数据库 fencing 只能保护数据库写入。如果旧 Worker 已向外部系统发送重启命令，数据库 token 无法撤回这个命令。外部副作用需要：
- 将 fencing token 或 operation id 传给支持该机制的下游；
- 使用幂等 operation key；
- 记录副作用状态并核查结果；
- 对不支持幂等的外部操作采用审批、串行化和补偿策略。

## 6. 时间与时钟

Lease 判断优先使用数据库时间，减少不同 Worker 主机时钟漂移导致的误判。不要依赖 Worker 本地时间作为最终权威。

## 7. 失联恢复

Recovery 流程应：
1. 找出 Lease 过期的 Attempt。
2. 使用锁或条件更新重新确认 Lease 仍过期。
3. 标记旧所有权失效并递增 fencing token。
4. 判断 Attempt 是否可恢复、是否有 Checkpoint。
5. 决定创建新 Attempt 或按恢复策略继续。
6. 记录 Audit/Recovery Event。

不要仅因为 Heartbeat 暂时延迟就无条件启动第二个并行执行。

## 8. 验收标准

- [ ] Heartbeat 与 Lease 续期关联。
- [ ] Fencing Token 单调递增。
- [ ] 关键写入验证当前 token。
- [ ] Lease 使用权威时间源判断。
- [ ] 外部副作用另有幂等/核查机制。
- [ ] 旧 Worker 无法覆盖新 Worker 的状态。

## 9. 下一节

下一节构建 RuntimeContext，明确一次 Attempt 运行所需的身份、配置、工具和资源。
