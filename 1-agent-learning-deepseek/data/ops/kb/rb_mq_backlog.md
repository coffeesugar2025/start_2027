---
doc_id: RB-MQ-BACKLOG
title: 消息队列积压处理手册
version: 1.8
updated_at: 2024-04-02
owner: 中间件组
severity: P1
acl: [ops, middleware, agent]
---

# 消息队列积压处理手册（RB-MQ-BACKLOG）

## 1. 典型现象

- Topic `order-events` 消费延迟持续增长，`consumer_lag > 10 分钟`。
- 下游订单状态不更新，客服看到「已支付未发货」。
- 告警 ALERT-9005。

## 2. 判定

```
mqadmin consumerProgress -g order-consumer -t order-events
mqadmin topicStatus -t order-events
```

- 消费 TPS 远低于生产 TPS → 消费能力不足。
- 单条消息反复重试（`retry_topic` 堆积）→ 毒消息。

## 3. 处置步骤

1. **扩消费者**：分区数允许时，消费者实例从 4 扩到 12（不超过分区数）。
2. **降生产**：对非核心事件（物流轨迹）临时降级，优先保订单状态事件。
3. **隔离毒消息**：把反复失败的消息转入死信队列，记录 messageId。
4. **补偿**：积压清空后，对受影响订单执行状态补偿任务。
5. **验证**：`consumer_lag < 1 分钟` 且不再增长。

## 4. 禁止操作

- 禁止直接清空 Topic 或跳过消息，会造成订单状态丢失。
- 禁止调整消费位点（offset）除非确认已补偿。

## 5. 关联

- 死信队列：`order-events-dlq`，保留 7 天。
- 补偿任务：`order-status-reconcile`，每 10 分钟跑一次。
