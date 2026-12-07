---
doc_id: RB-CERT-EXPIRE
title: TLS 证书过期处理手册
version: 2.1
updated_at: 2024-03-15
owner: 安全组
severity: P2
acl: [ops, security, agent]
---

# TLS 证书过期处理手册（RB-CERT-EXPIRE）

## 1. 典型现象

- 监控提示域名证书 `days_to_expiry < 15`。
- 客户端报 `certificate has expired` 或握手失败。
- 告警 ALERT-9006。

## 2. 判定

```
openssl s_client -connect pay.example.com:443 -servername pay.example.com </dev/null 2>/dev/null | openssl x509 -noout -dates -subject
```

## 3. 处置步骤

1. 确认证书类型：DV（自动签发）还是 OV/EV（需人工材料）。
2. DV 证书：走 ACME 自动续期，检查 cert-manager 是否正常。
3. OV/EV 证书：提前 30 天提交材料，预留审批时间。
4. 续期后 `reload` 网关（禁止重启整个网关集群）。
5. 验证：`days_to_expiry > 60`，且灰度域名握手正常。

## 4. 禁止操作

- 禁止使用自签证书替换生产证书。
- 禁止跳过灰度直接全量替换。

## 5. 关联

- 证书清单：`pay.example.com`、`api.example.com`、`m.example.com`。
- 责任人：安全组 + 支付组。
