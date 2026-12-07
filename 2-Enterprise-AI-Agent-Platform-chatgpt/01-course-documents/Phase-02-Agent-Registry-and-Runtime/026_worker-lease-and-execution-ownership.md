# 026｜Worker Lease 与执行所有权基础

## 1. 学习目标

理解 Worker Lease：一个 Worker 在有限时间内持有某个 Attempt 的执行所有权。Lease 允许系统识别失联执行，并在确认过期后安排恢复。

## 2. 为什么需要 Lease

Worker 可能因进程崩溃、节点断电、网络分区或长时间暂停而无法继续工作。若数据库只记录 `RUNNING`，系统无法判断该 Worker 是否仍然活跃。

Lease 提供有期限的所有权声明：
- `worker_id`
- `lease_expires_at`
- `heartbeat_at`
- `fencing_token`
- `attempt_id`

## 3. 表结构示意

可在 TaskAttempt 上保存 Lease 字段，或建立独立 `worker_leases` 表。选择取决于是否需要独立租约实体和历史记录。

```sql
CREATE TABLE worker_leases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    attempt_id UUID NOT NULL UNIQUE,
    worker_id VARCHAR(200) NOT NULL,
    lease_expires_at TIMESTAMPTZ NOT NULL,
    heartbeat_at TIMESTAMPTZ NOT NULL,
    fencing_token BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (fencing_token > 0)
);
```

真实 DDL 还应添加指向 Attempt 的外键、tenant 一致性约束和过期扫描索引。

## 4. Acquire Lease

领取必须是原子操作。不能先 SELECT 检查空闲，再单独 UPDATE；两个 Worker 可能同时通过检查。

可使用事务、行锁和条件更新：

```sql
UPDATE task_attempts
SET worker_id = :worker_id,
    lease_expires_at = NOW() + INTERVAL '30 seconds'
WHERE id = :attempt_id
  AND status = 'CREATED'
RETURNING id;
```

该语句仅演示条件更新。正式实现还需生成并递增 fencing token，校验 Execution 状态和租户归属，并处理返回零行的竞争结果。

## 5. Renew Lease

Worker 定期续租。续租必须确认：
- attempt 仍处于可运行状态；
- worker_id 仍匹配；
- fencing token 仍是当前 token；
- 旧 Lease 尚未被新 Worker 接管。

续租失败时，Worker 应停止提交新的业务状态写入，并进入安全退出/结果核查流程。

## 6. Lease 与消息队列的区别

Redis Pending 表示消息已被消费组投递但尚未 ACK；Worker Lease 表示数据库中的业务执行所有权。Pending 超时不等于 Worker Lease 过期，不能仅凭 Redis Pending 就重新执行同一个 Attempt。

## 7. 验收标准

- [ ] Lease 有明确 Owner 和过期时间。
- [ ] Claim/Acquire 是原子操作。
- [ ] Worker 定期续租。
- [ ] 续租检查当前 Owner。
- [ ] Lease 过期不直接等于业务失败。
- [ ] Redis Pending 与 Worker Lease 分开处理。

## 8. 下一节

下一节实现 Heartbeat 与 Fencing Token，阻止失联 Worker 在新 Worker 接管后继续写入。
