---
doc_id: RB-REDIS-EVICT
title: Redis 内存驱逐应急手册
version: 2.4
updated_at: 2024-04-11
owner: 中间件组
severity: P1
acl: [ops, middleware, agent]
---

# Redis 内存驱逐应急手册（RB-REDIS-EVICT）

## 1. 典型现象

- `used_memory / maxmemory > 90%`，`evicted_keys` 持续增长。
- 缓存命中率从 95% 掉到 70% 以下，回源压力打到 MySQL。
- 告警 ALERT-9003。

## 2. 判定

```
info memory
info stats
redis-cli --bigkeys
```

- 若 `evicted_keys` 增长且 `maxmemory-policy=allkeys-lru`，说明容量不足。
- 若存在单个 > 50MB 的大 key，先查大 key 来源（多为误用 hash 存列表）。

## 3. 处置步骤

1. **查大 key**：`redis-cli --bigkeys`，记录 key 模式与业务方。
2. **清理**：删除过期未清理的临时 key（必须有业务方确认，禁止 `flushall`）。
3. **调策略**：热点数据场景改 `volatile-lru`，并给 key 设置 TTL。
4. **扩容**：内存使用率持续 > 85% 时扩到 32GB，或增加分片。
5. **验证**：命中率恢复到 90% 以上，`evicted_keys` 增速归零。

## 4. 禁止操作

- 禁止 `flushall` / `flushdb`，会导致缓存雪崩。
- 禁止在业务高峰期做集群扩缩容。

## 5. 关联

- 缓存 key 规范：`{业务}:{对象}:{id}`，TTL 不超过 24 小时。
- 相关服务：inventory-service、order-service。
