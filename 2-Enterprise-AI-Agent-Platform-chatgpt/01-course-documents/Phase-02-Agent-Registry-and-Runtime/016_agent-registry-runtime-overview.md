# 016｜Agent Registry + Runtime 总体架构

## 1. 学习目标

本节开启 Phase 2。目标是建立 Agent 从“被定义、被发布、被注册”到“被任务引用、被 Worker 加载、被 Runtime 执行”的完整概念模型。

核心原则：**Registry 管理 Agent 是什么以及哪个版本可用；Runtime 负责某次执行如何运行。** 二者通过不可变的 Agent Version 关联，而不是直接共享可变配置。

## 2. 核心对象

| 对象 | 职责 | 生命周期 |
|---|---|---|
| AgentDefinition | Agent 的逻辑身份与元数据 | 长期 |
| AgentVersion | 一份可追溯、不可变的配置快照 | 发布后不可变 |
| AgentRegistry | 注册、查询、发布和默认版本管理 | 平台级服务 |
| AgentTask | 用户提交的业务任务 | 业务生命周期 |
| TaskExecution | 一次完整执行生命周期 | 可包含多个 Attempt |
| TaskAttempt | 一次具体执行尝试 | 单次运行 |
| RuntimeContext | Attempt 的运行身份、配置和资源 | 单次 Attempt |
| ExecutionEngine | 执行具体 Graph/Workflow | Worker 内部 |

## 3. 主流程

```text
Create Agent Definition
        |
        v
Create Agent Version
        |
        v
Validate -> Publish
        |
        v
Registry resolves version
        |
        v
Create Task (pin agent_version_id)
        |
        v
Scheduler -> Worker
        |
        v
Build RuntimeContext
        |
        v
ExecutionEngine -> Graph
        |
        v
Persist Attempt / Execution / Task
```

Task 创建时必须固定 `agent_version_id`。如果只保存 `agent_id`，后续默认版本变更会导致同一 Task 在重试时运行不同配置，破坏可复现性。

## 4. Registry 与 Runtime 边界

Registry 不负责：
- 调用模型；
- 执行工具；
- 管理一次运行的 AsyncSession；
- 保存某个 Worker 的临时对象。

Runtime 不负责：
- 修改 Agent 发布版本；
- 决定 Registry 的默认版本；
- 直接信任客户端传入的任意模型或工具配置。

Registry 返回版本化、已验证的定义；Runtime 将其与可信 Identity、模型 Secret、授权工具和资源装配成执行上下文。

## 5. 数据关系建议

```text
Tenant 1---N AgentDefinition
AgentDefinition 1---N AgentVersion
AgentDefinition 1---N AgentTask
AgentVersion 1---N AgentTask
AgentTask 1---N TaskExecution
TaskExecution 1---N TaskAttempt
```

跨租户归属应由外键或组合约束、Repository tenant scope 和授权策略共同保护。仅在 API 层过滤不够。

## 6. 推荐模块结构

```text
app/
├── registry/
│   ├── models.py
│   ├── schemas.py
│   ├── repository.py
│   ├── service.py
│   └── versioning.py
├── task_management/
├── execution/
├── runtime/
└── worker/
```

## 7. 关键设计决策

1. AgentDefinition 是逻辑身份；AgentVersion 是发布快照。
2. 已发布版本不可原地修改；变更创建新版本。
3. Task 固定绑定版本。
4. RuntimeContext 按 Attempt 构建，不跨 Attempt 复用。
5. 数据库保存可恢复的业务状态；内存对象不作为持久化事实。
6. Registry 的读取结果应有明确 schema_version，便于未来迁移。

## 8. 验收标准

- [ ] 能解释 Definition 与 Version 的区别。
- [ ] 能解释 Registry 与 Runtime 的职责边界。
- [ ] 能画出 Task 到 Attempt 的执行链路。
- [ ] 能说明为什么 Task 必须固定版本。
- [ ] 能指出哪些对象不应被序列化进数据库。

## 9. 下一节

下一节设计 AgentDefinition 的字段、状态与约束。
