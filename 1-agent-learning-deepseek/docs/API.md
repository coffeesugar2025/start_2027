# 综合案例 API 契约（前端 / 后端共同遵守）

- Base URL：`http://127.0.0.1:8000`
- 所有请求带 `X-User-Id`（缺省 `U-1001`）；后端据此做 RBAC。
- 错误统一：`{"detail": "..."}` + 4xx/5xx。
- SSE 事件格式：`event: <name>\ndata: <json>\n\n`。

## 身份

| user_id | 角色 | 可用场景 |
| --- | --- | --- |
| U-1001 | customer_service | ecom |
| U-2001 | ops_oncall | ops |
| U-2002 | ops_admin | ops + 审批 |
| U-3001 | finance_manager | ecom（退款审批） |
| U-4001 | auditor | 只读全部 |

## 端点

### 基础

`GET /api/health` → `{"status":"ok","mode":"offline","versions":{"langchain":"1.5.2","langgraph":"1.2.25","deepagents":"0.7.44"},"time":"..."}`

`GET /api/me` → `{"user_id":"U-1001","name":"林客服","role":"customer_service","tenant":"ecom","permissions":["chat:ecom","kb:read","eval:read"]}`

### 会话与对话

`POST /api/sessions` body `{"scenario":"ecom","title":"订单异常排查"}` →
`{"session_id":"S-xxx","thread_id":"T-xxx","scenario":"ecom","title":"...","created_at":"..."}`

`GET /api/sessions` → `[{"session_id","title","scenario","status","updated_at"}]`

`GET /api/sessions/{id}` →
`{"session_id","scenario","title","status","run_id","pending_approval":null|{...},
  "messages":[{"role":"user|assistant|tool","content":"...","tool_calls":[{"name","args"}],"tool_name":"...","at":"..."}]}`

`DELETE /api/sessions/{id}` → `{"deleted":true}`

`POST /api/chat` body `{"session_id":"S-xxx","message":"帮我查订单 SO20240512001"}` → **SSE**：

```
event: meta      data: {"run_id":"RUN-xxx","session_id":"S-xxx"}
event: node      data: {"node":"intake","status":"end","ms":12}
event: tool      data: {"name":"query_order","args":{...},"ok":true,"result_preview":"...","ms":8}
event: message   data: {"role":"assistant","delta":"订单 SO20240512001 ..."}
event: approval  data: {"approval_id":"AP-xxx","tool":"refund_order","args":{...},"approver_role":"finance_manager","reason":"金额 12000 超过 5000"}
event: done      data: {"run_id":"RUN-xxx","session_id":"S-xxx","status":"WAITING_APPROVAL|DONE|FAILED"}
event: error     data: {"message":"..."}
```

`POST /api/approvals/{approval_id}` body `{"decision":"approve|reject|edit","note":"...","args":{...}}` → 同样返回 SSE 流（审批后继续执行）。

### 可观测

`GET /api/trace/{run_id}` →
`{"run_id","summary":{"spans":7,"duration_ms":120,"errors":[]},"spans":[{"id","parent_id","name","kind","start_ms","duration_ms","attributes":{},"error":null}]}`

### 评测

`GET /api/eval/suites` → `[{"name":"ecom_tasks","cases":8},{"name":"tool_calls","cases":12}]`

`POST /api/eval/run` body `{"suite":"ecom_tasks"}` →
`{"suite","created_at","total","passed","pass_rate","latency":{"p50","p95","p99"},"cost":{"cost_usd","cost_per_task","tokens"},"cases":[{"case_id","passed","score","ms","tokens","tools":[],"failures":[]}]}`

`GET /api/eval/latest?suite=ecom_tasks` → 同上结构或 404。

### 知识库

`GET /api/kb/search?q=退款审批&k=4` → `{"query","results":[{"doc_id","title","version","snippet","score"}]}`

`GET /api/kb/docs` → `[{"doc_id","title","version","owner","acl","scope","chars"}]`

`GET /api/kb/stats` → `{"docs":11,"chunks":86,"avg_chunk_chars":420,"built_at":"..."}`

### 运维

`GET /api/ops/alerts` → `{"count":6,"alerts":[{...原始告警字段...}]}`

`GET /api/ops/services` → `[{name,tier,owner,slo,status}]`

### 长任务

`POST /api/tasks` body `{"kind":"kb_reindex","payload":{}}` → `{"task_id":"T-xxx"}`

`GET /api/tasks` → `{"stats":{"PENDING":0,"RUNNING":1,"DONE":3,"FAILED":0},"items":[{"task_id","kind","status","attempts","result"}]}`
