# 018｜Agent Version：版本管理与不可变快照

## 1. 学习目标

建立可追溯的 Agent 发布版本。Version 解决“某个任务究竟使用了哪套 Prompt、模型参数、工具清单和 Graph 配置”的问题。

## 2. Version 字段

建议字段：

- `id`：UUID。
- `tenant_id`、`agent_id`：归属。
- `version`：如 `1.0.0` 或租户内单调版本号。
- `config_snapshot`：JSONB，保存已校验的配置快照。
- `schema_version`：配置结构版本。
- `status`：DRAFT、PUBLISHED、DEPRECATED、REVOKED。
- `published_at`、`created_at`。

约束建议：`UNIQUE(tenant_id, agent_id, version)`；对 Agent 的外键应确保 tenant 一致。

## 3. 不可变原则

- DRAFT 可以编辑。
- PUBLISHED 不允许原地修改配置快照。
- 修改 Prompt、模型参数、工具声明或 Graph 版本时，创建新 Version。
- DEPRECATED 通常禁止新任务引用，但历史执行仍可查询。
- REVOKED 用于安全撤销；是否允许重试旧任务必须由明确策略决定。

不要把“当前默认版本”直接写进历史 Task 的查询逻辑。

## 4. 配置快照示例

```json
{
  "schema_version": 1,
  "model": {
    "provider": "example-provider",
    "model_name": "reasoning-model",
    "temperature": 0.1
  },
  "prompt": {
    "system_prompt_ref": "prompts/incident-supervisor/v3"
  },
  "tools": [
    {"tool_key": "incident.lookup", "version": "2"}
  ],
  "graph": {
    "graph_key": "incident_supervisor",
    "graph_version": "1"
  }
}
```

快照中可以存 Secret 引用标识，但不能存 Secret 明文。工具引用应锁定到明确版本或兼容策略，避免工具升级悄悄改变旧 Agent 的行为。

## 5. 发布校验

发布前至少验证：
1. Schema 可解析。
2. Prompt 引用存在且可读取。
3. 模型配置在允许列表内。
4. 工具存在且授权策略有效。
5. Graph Builder 能解析对应 Graph 版本。
6. 配置不存在明文密钥。
7. 必需的输入输出契约完整。

发布操作应写审计事件，并在事务中更新版本状态及必要的 Registry 指针。

## 6. 版本回滚

回滚不应覆盖旧版本内容。通常将默认版本指针重新指向一个已发布的历史版本，并记录操作者、原因和时间。若旧版本已被安全撤销，则不可简单恢复。

## 7. 验收标准

- [ ] 已发布版本不可修改。
- [ ] 每个版本保存配置快照及 schema_version。
- [ ] Secret 明文不会进入快照。
- [ ] 发布前执行完整配置校验。
- [ ] Task 可追溯到精确 AgentVersion。
- [ ] 回滚是指针/发布策略变化，不覆盖历史版本。

## 8. 下一节

下一节实现 Agent Registry 的注册、查询和默认版本解析。
