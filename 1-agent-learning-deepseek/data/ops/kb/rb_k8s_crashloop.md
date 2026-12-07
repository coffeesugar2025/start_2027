---
doc_id: RB-K8S-CRASHLOOP
title: Kubernetes CrashLoopBackOff 应急手册
version: 3.6
updated_at: 2024-05-25
owner: SRE 组
severity: P0
acl: [ops, sre, agent]
---

# Kubernetes CrashLoopBackOff 应急手册（RB-K8S-CRASHLOOP）

## 1. 典型现象

- Pod `RESTARTS` 持续增长，`STATUS=CrashLoopBackOff`。
- 可用副本数低于期望值，服务容量下降。
- 告警 ALERT-9004。

## 2. 诊断命令（只读）

```
kubectl -n supply get pods
kubectl -n supply describe pod <pod>
kubectl -n supply logs <pod> --previous --tail=200
kubectl -n supply get events --sort-by=.lastTimestamp | tail -30
```

## 3. 常见根因与判定

| 现象 | 根因 | 处置 |
| --- | --- | --- |
| `Last State: OOMKilled` | 内存超 limits | 提高 limits 或修内存泄漏 |
| 日志 `connection refused` 到 DB | 依赖未就绪 / 配置错误 | 检查 ConfigMap 与依赖健康 |
| `ImagePullBackOff` 混入 | 镜像 tag 不存在 | 回滚到上个版本 |
| 启动即 panic | 代码缺陷 | 回滚发布 |

## 4. 处置步骤

1. 先 `describe` + `logs --previous`，确认根因，禁止盲目重启。
2. 若是发布引入：`kubectl rollout undo deployment/<svc> -n supply`，回滚需 ops_admin 审批。
3. 若是资源不足：调整 requests/limits，滚动重启。
4. 若是依赖故障：先恢复依赖，再恢复副本。
5. 验证：`ready_replicas == desired_replicas` 且持续 10 分钟稳定。

## 5. 禁止操作

- 禁止 `kubectl delete pod --all`，会造成全量不可用。
- 禁止在未确认根因前连续 `rollout restart`，会掩盖问题。
