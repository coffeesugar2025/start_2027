# 023｜任务幂等与并发安全

## 1. 学习目标

保证客户端因网络超时而重复提交时，不会无意创建多条业务任务；同时处理两个并发请求使用同一幂等键的竞争。

## 2. Idempotency Key

客户端为一次逻辑提交提供稳定 key。服务端以 `(tenant_id, idempotency_key)` 作为作用域。相同 key 的请求：
- 请求内容一致：返回已有 Task。
- 请求内容不同：返回幂等冲突。
- 不同 tenant：彼此隔离。

幂等 key 不应被当作授权凭证。

## 3. Request Hash

对经过规范化的客户端业务输入计算 SHA-256：
- JSON key 排序；
- 明确日期、Decimal、UUID 的序列化规则；
- 统一 Unicode 规范化策略；
- 排除服务端自动选择的当前默认 Agent Version；
- 纳入会改变业务语义的客户端输入。

为什么不把默认版本放入 request hash？因为请求内容相同，但 Registry 默认版本可能在重试期间改变。幂等请求应返回第一次创建的 Task 及其固定版本，而不是制造冲突。

## 4. 数据库唯一约束

```sql
CREATE UNIQUE INDEX uq_tasks_tenant_idempotency
ON agent_tasks (tenant_id, idempotency_key)
WHERE idempotency_key IS NOT NULL;
```

应用层“先查再插”不能防止并发竞争，唯一索引才是最终保障。

## 5. 处理流程

1. 校验可信 tenant 和用户权限。
2. 规范化请求并计算 request_hash。
3. 尝试创建 Task。
4. 成功则创建 Execution/Outbox 并提交。
5. 若唯一约束冲突，回滚当前事务。
6. 使用新的 Session/事务读取已有 Task。
7. 比较 request_hash：相同返回原 Task，不同返回 409 冲突。

捕获 IntegrityError 后应先回滚失败事务，不能直接在失败 Session 上继续查询。

## 6. 行锁与并发更新

对状态转换使用 `SELECT ... FOR UPDATE`，锁定相关记录并验证当前状态。所有写路径遵循统一锁顺序。数据库锁只在短事务内持有，不要在持锁期间调用模型 API 或外部 HTTP 服务。

## 7. 验收标准

- [ ] 幂等键按 tenant 隔离。
- [ ] Request Hash 有确定性规范化算法。
- [ ] 相同 key、相同请求返回原 Task。
- [ ] 相同 key、不同请求返回冲突。
- [ ] 并发场景由 PostgreSQL 唯一约束兜底。
- [ ] 锁持有期间不执行外部网络调用。

## 8. 下一节

下一节把 Task API、Application Service 和 Repository 串联起来，形成可调用的任务创建与查询用例。
