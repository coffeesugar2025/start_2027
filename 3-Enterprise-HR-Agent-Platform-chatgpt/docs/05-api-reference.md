# API Reference

Base URL：`/api/v1`。Swagger：`/docs`。

> 当前演示身份由 `X-User-Id`、`X-Tenant-Id`、`X-Roles` Header 模拟，绝不能直接用于生产。

| Method | Path | 说明 | 典型权限 |
|---|---|---|---|
| GET | `/dashboard` | 工作台统计 | 已认证用户 |
| GET | `/employees` | 员工列表 | HR/HR Admin/Manager |
| POST | `/employees` | 新增员工 | HR/HR Admin |
| GET | `/leaves` | 请假列表 | HR/Manager |
| POST | `/leaves` | 创建请假 | 本人/HR |
| POST | `/leaves/{id}/decision` | 审批请假 | Manager/HR |
| POST | `/chat` | HR Agent 对话 | 已认证用户 |
| POST | `/recruitment/plan` | 招聘计划草案 | HR/Manager |
| POST | `/onboarding/checklist` | 入职任务清单 | HR/Manager |
| POST | `/learning/plan` | 培训计划 | 已认证用户 |
| POST | `/performance/prepare` | 绩效材料整理 | HR/Manager |
| GET | `/knowledge/search?q=` | 知识检索 | 已认证用户 |
| GET | `/agents` | Agent 目录 | 已认证用户 |
| GET | `/mcp/servers` | MCP Server 目录 | 已认证用户 |
| GET | `/mcp/tools` | Tool 目录 | 已认证用户 |
| GET | `/skills` | Skill 目录 | 已认证用户 |
| GET | `/approvals` | 审批列表 | HR/Manager |
| POST | `/approvals/{id}/decision` | 审批决策 | HR/Manager |
| GET | `/audit` | 审计事件 | HR Admin/System Admin |
| GET | `/observability/traces` | Agent 轨迹 | HR/管理员 |

## Chat Request

```json
{"message":"公司的年假政策是什么？","conversation_id":null}
```

## Chat Response

```json
{"conversation_id":"uuid","answer":"...","agent":"attendance","requires_approval":false,"trace_id":"uuid"}
```

## Leave Request

```json
{"employee_id":"E1001","leave_type":"annual","start_date":"2026-12-20","end_date":"2026-12-21","reason":"Personal plans"}
```

## Error convention

- 400：业务规则错误
- 401：生产身份认证失败（生产接入后）
- 403：角色/数据范围不足
- 404：资源不存在
- 409：重复资源或状态冲突
- 422：请求 schema 校验失败
- 500：未预期服务异常
