# 安全、隐私与治理

## 1. 身份认证

当前 Header principal 仅为开发演示。生产接入企业 IdP（OIDC/OAuth2/SAML），校验 JWT 签名、issuer、audience、expiry、nonce，并把可信 claims 转换为 Principal。

## 2. RBAC 与 ABAC

- RBAC：Employee、Manager、HR、HR Admin、System Admin。
- ABAC：tenant_id、department_id、manager relationship、employment status、data classification、purpose。
- 默认拒绝；服务端每次读写都校验资源范围。
- 敏感字段使用字段级授权、加密和脱敏展示。

## 3. AI 安全

- Prompt Injection：将检索文档视为不可信数据；不执行文档内指令。
- Tool Injection：工具 allowlist、参数 schema、权限二次校验、超时和审计。
- Data Exfiltration：租户隔离、检索 ACL、PII 最小化、日志脱敏。
- Hallucination：回答必须有证据；无证据明确说明并转 HR。
- Model risk：招聘/绩效/薪酬/晋升不得自动作最终决策。

## 4. 人工审批策略

以下动作必须人工审批：发送录用通知、创建/关闭员工账户、最终录用/淘汰、绩效定级、薪酬变更、晋升、解雇、敏感员工信息导出。审批人不得是请求人（生产版本应强制分离职责）。

## 5. 数据生命周期

定义数据分类、用途、保留期限、删除流程、访问审计和数据主体请求流程。长期记忆必须可查看、纠正、删除；不得默认存储员工健康、身份证件、薪酬等敏感内容。

## 6. 上线前安全清单

- [ ] 替换演示身份为 OIDC/JWT
- [ ] Secret Manager 管理密钥，禁用默认密钥
- [ ] TLS、数据库加密、备份和恢复演练
- [ ] tenant_id 强制过滤 / RLS
- [ ] MCP server allowlist 和工具权限策略
- [ ] Prompt/PII 日志策略审查
- [ ] 依赖漏洞扫描、镜像扫描、SBOM
- [ ] 渗透测试与权限矩阵测试
- [ ] 审批分离职责与审计防篡改
