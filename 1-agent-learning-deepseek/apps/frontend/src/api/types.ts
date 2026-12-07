/**
 * 后端 API 契约类型定义。
 * 严格对应 docs/API.md；对契约中未固定的原始字段使用可选/宽松类型，
 * 便于后端字段扩展而不破坏前端类型检查。
 */

export type UserId = 'U-1001' | 'U-2001' | 'U-2002' | 'U-3001' | 'U-4001'

export type Scenario = 'ecom' | 'ops'

export type ChatRole = 'user' | 'assistant' | 'tool'

export type RunStatus = 'DONE' | 'WAITING_APPROVAL' | 'FAILED'

/* ------------------------------------------------------------------ */
/* 基础 / 身份                                                         */
/* ------------------------------------------------------------------ */

export interface VersionMap {
  langchain?: string
  langgraph?: string
  deepagents?: string
  [name: string]: string | undefined
}

export interface HealthResponse {
  status: string
  mode: string
  versions: VersionMap
  time?: string
}

export interface UserProfile {
  user_id: string
  name: string
  role: string
  tenant: string
  permissions: string[]
}

/* ------------------------------------------------------------------ */
/* 会话与消息                                                          */
/* ------------------------------------------------------------------ */

export interface ToolCall {
  name: string
  args: Record<string, unknown> | null
}

export interface SessionMessage {
  role: ChatRole
  content: string
  tool_calls?: ToolCall[] | null
  tool_name?: string | null
  at?: string
}

export interface ApprovalRequest {
  approval_id: string
  tool: string
  args: Record<string, unknown>
  approver_role: string
  reason: string
  /** 后端会返回当前身份是否有审批权限 */
  can_approve?: boolean
}

/** GET /api/sessions/{id} 恢复出来的审批记录（原始存储结构） */
export interface PendingApprovalRecord {
  approval_id: string
  scenario?: string
  status?: string
  payload?: {
    action_requests?: Array<{
      name?: string
      args?: Record<string, unknown> | null
      description?: string
    }>
  } | null
  [field: string]: unknown
}

export interface SessionSummary {
  session_id: string
  title: string
  scenario: Scenario | string
  status?: string
  updated_at?: string
  created_at?: string
}

export interface SessionDetail {
  session_id: string
  scenario: Scenario | string
  title: string
  status?: string
  run_id?: string | null
  pending_approval?: ApprovalRequest | PendingApprovalRecord | null
  messages?: SessionMessage[]
}

export interface CreateSessionRequest {
  scenario: Scenario
  title: string
}

export interface ChatRequestBody {
  session_id: string
  message: string
}

export type ApprovalDecision = 'approve' | 'reject' | 'edit'

export interface ApprovalRequestBody {
  decision: ApprovalDecision
  note?: string
  args?: Record<string, unknown>
}

/* ------------------------------------------------------------------ */
/* SSE 事件                                                            */
/* ------------------------------------------------------------------ */

export interface ChatMetaEvent {
  run_id: string
  session_id: string
}

export interface ChatNodeEvent {
  node: string
  status: string
  ms?: number
}

export interface ChatToolEvent {
  name: string
  args: Record<string, unknown> | null
  ok: boolean
  result_preview?: string
  ms?: number
}

export interface ChatMessageEvent {
  role: string
  delta: string
}

export interface ChatApprovalEvent extends ApprovalRequest {}

export interface ChatUsage {
  input_tokens?: number
  output_tokens?: number
  total_tokens?: number
  tokens?: number
}

export interface ChatDoneEvent {
  run_id: string
  session_id: string
  status: RunStatus | string
  /** 契约未固定，后端若返回则优先使用 */
  duration_ms?: number
  /** 后端实际字段：本次 run 耗时（ms） */
  ms?: number
  tools?: number
  tokens?: number
  usage?: ChatUsage
}

export interface ChatErrorEvent {
  message: string
}

/* ------------------------------------------------------------------ */
/* 可观测 Trace                                                        */
/* ------------------------------------------------------------------ */

export interface TraceSpan {
  id: string
  parent_id: string | null
  name: string
  kind: string
  start_ms: number
  duration_ms: number
  attributes?: Record<string, unknown> | null
  error?: string | null
}

export interface TraceSummary {
  spans: number
  duration_ms: number
  errors: string[]
}

export interface TraceResponse {
  run_id: string
  summary: TraceSummary
  spans: TraceSpan[]
}

/* ------------------------------------------------------------------ */
/* 评测                                                                */
/* ------------------------------------------------------------------ */

export interface EvalSuite {
  name: string
  cases: number
  description?: string
}

export interface EvalCase {
  case_id: string
  passed: boolean
  score: number
  ms: number
  tokens?: number
  /** 契约是 string[]；兼容 report.table() 的逗号分隔字符串 */
  tools?: string[] | string | null
  failures?: string[] | string | null
  /** 兼容后端 report.table() 的别名字段 */
  case?: string
  pass?: string | boolean
  tools_called?: string[] | null
}

export interface EvalLatency {
  p50: number
  p95: number
  p99: number
}

export interface EvalCost {
  cost_usd: number
  cost_per_task: number
  tokens: number
}

export interface EvalRunResult {
  suite: string
  created_at: string
  total: number
  passed: number
  pass_rate: number
  latency: EvalLatency
  cost: EvalCost
  cases: EvalCase[]
}

export interface EvalRunRequest {
  suite: string
}

/* ------------------------------------------------------------------ */
/* 知识库                                                              */
/* ------------------------------------------------------------------ */

export interface KbSearchHit {
  doc_id: string
  title: string
  version: string
  snippet: string
  score: number
}

export interface KbSearchResponse {
  query: string
  results: KbSearchHit[]
}

export interface KbDoc {
  doc_id: string
  title: string
  version: string
  owner: string
  acl: string[]
  scope: string
  chars: number
}

export interface KbStats {
  docs: number
  chunks: number
  avg_chunk_chars: number
  built_at: string
}

/* ------------------------------------------------------------------ */
/* 运维                                                                */
/* ------------------------------------------------------------------ */

export interface OpsAlert {
  alert_id: string
  service: string
  title: string
  severity: string
  fired_at: string
  status: string
  metric?: Record<string, number | string> | null
  labels?: Record<string, string> | null
  [field: string]: unknown
}

export interface OpsAlertsResponse {
  count: number
  alerts: OpsAlert[]
}

export interface OpsSlo {
  availability?: number
  p99_latency_ms?: number
  [field: string]: unknown
}

export interface OpsService {
  name: string
  tier: string
  owner: string
  slo?: OpsSlo | string | null
  status?: string
  /** 契约未固定，后端返回时展示依赖数 */
  dependencies?: string[]
  language?: string
  replicas?: number
}

/* ------------------------------------------------------------------ */
/* 通用错误                                                            */
/* ------------------------------------------------------------------ */

export interface ApiErrorBody {
  detail?: string | Array<{ msg?: string; loc?: unknown }>
}
