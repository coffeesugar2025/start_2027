---
doc_id: RB-DB-POOL
title: MySQL 连接池耗尽应急手册
version: 3.0
updated_at: 2024-05-20
owner: DBA 组
severity: P0
acl: [ops, dba, agent]
---

# MySQL 连接池耗尽应急手册（RB-DB-POOL）

## 1. 典型现象

- 监控：`connections / max_connections > 90%`，`Threads_running` 持续 > 50。
- 应用：订单查询 P99 从 120ms 涨到 2000ms 以上，出现 `Too many connections`。
- 告警：ALERT-9002 类告警，severity P0。

## 2. 快速判定（只读诊断）

```
show global status like 'Threads_connected';
show global status like 'Threads_running';
show processlist;
```

判断依据：
- `Threads_running` 高 + 慢查询多 → 慢 SQL 打满连接。
- `Threads_connected` 高但 `Threads_running` 低 → 连接泄漏（应用未归还连接）。
- 大量 `Sleep` 连接且 Time > 600 → 连接池配置过大或泄漏。

## 3. 处置步骤

1. **止血**：kill 掉执行时间 > 60s 的查询（记录 SQL 指纹，便于复盘）。
2. **限流**：对 order-service 开启接口级限流，QPS 降到 300。
3. **扩容**：临时把 `max_connections` 从 200 调到 400（需 DBA 审批，且确认内存足够）。
4. **修复**：定位慢 SQL，补索引或改写；连接泄漏则回滚最近发布。
5. **恢复**：观察 15 分钟，`Threads_running < 20` 且 P99 < 300ms 后解除限流。

## 4. 禁止操作

- 禁止直接 `restart mysql`，会导致订单写入丢失。
- 禁止在未备份的情况下执行 `kill` 之外的会话级操作。
- 禁止把 `max_connections` 调到 1000 以上，内存会打爆。

## 5. 关联

- 应用侧连接池参数：`hikari.maximum-pool-size=50`，`connection-timeout=3000`。
- 相关服务：order-service、inventory-service、payment-gateway。
