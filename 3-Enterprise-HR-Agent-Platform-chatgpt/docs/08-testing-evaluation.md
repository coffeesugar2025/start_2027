# 测试与评估方案

## 1. 自动化测试

- Unit：Supervisor 路由、状态机、权限策略、脱敏、工具注册。
- API：健康检查、Chat、Dashboard、业务 API。
- Integration：PostgreSQL、Redis、向量数据库、MCP Server 和外部 HRIS adapter。
- E2E：Vue 登录、查询、提交申请、审批、审计。
- Security：越权访问、跨租户访问、Prompt Injection、敏感数据泄露。

## 2. 当前自动化测试

`backend/tests` 覆盖业务仓库、Agent 路由、LangGraph 调用（未安装 LangGraph 时使用 fallback）、权限、状态机和 FastAPI API。运行 `pytest -q`。

## 3. Agent 质量指标

| 指标 | 定义 |
|---|---|
| Intent Accuracy | 意图路由准确率 |
| Groundedness | 回答是否由检索证据支持 |
| Citation Precision | 引用是否真正支持结论 |
| Tool Selection Accuracy | 工具选择准确率 |
| Tool Success Rate | 工具成功执行比例 |
| Approval Compliance | 敏感动作是否进入人工审批 |
| PII Leakage Rate | 输出中敏感数据泄漏比例 |
| Task Completion | 任务完成率 |
| Latency / Cost | 响应耗时和模型成本 |

## 4. Golden Dataset

每个 HR 业务域至少准备 50–100 条经 HR 专家审核的问题、标准答案、允许引用、拒答条件和预期路由。每次 prompt、模型、检索器或工具变更都运行回归评估。

## 5. 上线门槛

- 所有关键权限与审批测试通过。
- 无跨租户检索泄漏。
- 敏感人事决策强制人工审批。
- 关键制度回答具备来源和版本。
- 回归评估达到 HR 业务 owner 定义的阈值。
- 失败可回滚，日志可追踪，备份可恢复。
