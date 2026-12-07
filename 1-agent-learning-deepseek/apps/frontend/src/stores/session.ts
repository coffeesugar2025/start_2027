import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { DEFAULT_USER_ID, request, streamChat } from '../api/client'
import type { StreamHandlers } from '../api/client'
import type {
  ApprovalDecision,
  ApprovalRequestBody,
  ApprovalRequest,
  ChatRequestBody,
  Scenario,
  SessionDetail,
  SessionMessage,
  SessionSummary,
  UserId,
  UserProfile,
} from '../api/types'
import { errorText } from '../utils/error'
import { estimateTokens } from '../utils/format'

/* ------------------------------------------------------------------ */
/* 展示模型                                                            */
/* ------------------------------------------------------------------ */

export interface MessageItem {
  kind: 'message'
  id: string
  role: 'user' | 'assistant'
  content: string
  at?: string
  streaming?: boolean
}

export interface ToolItem {
  kind: 'tool'
  id: string
  name: string
  args: Record<string, unknown> | null
  /** null 表示来自历史记录，成功/失败未知 */
  ok: boolean | null
  resultPreview: string
  ms?: number
  at?: string
}

export type TimelineItem = MessageItem | ToolItem

export interface RunEvent {
  id: string
  node: string
  status: string
  ms?: number
  at: string
  tone: 'info' | 'warn' | 'error' | 'success'
}

export interface RunStats {
  runId: string
  status: string
  startedAt: number | null
  durationMs: number
  toolCount: number
  tokens: number
  tokensEstimated: boolean
}

export interface ScenarioMeta {
  id: Scenario
  label: string
  short: string
  description: string
}

export interface UserOption {
  id: UserId
  role: string
  roleLabel: string
  scenarios: Scenario[]
}

export const SCENARIOS: readonly ScenarioMeta[] = [
  {
    id: 'ecom',
    label: '电商履约',
    short: '履约',
    description: '订单 / 库存 / 退款 / 物流异常',
  },
  {
    id: 'ops',
    label: '企业运维',
    short: '运维',
    description: '告警 / 服务 / SLO / 故障处置',
  },
]

export const USER_OPTIONS: readonly UserOption[] = [
  { id: 'U-1001', role: 'customer_service', roleLabel: '客服', scenarios: ['ecom'] },
  { id: 'U-2001', role: 'ops_oncall', roleLabel: '运维值班', scenarios: ['ops'] },
  { id: 'U-2002', role: 'ops_admin', roleLabel: '运维主管 · 审批', scenarios: ['ops'] },
  { id: 'U-3001', role: 'finance_manager', roleLabel: '财务经理 · 退款审批', scenarios: ['ecom'] },
  { id: 'U-4001', role: 'auditor', roleLabel: '审计 · 只读', scenarios: ['ecom', 'ops'] },
]

function emptyStats(): RunStats {
  return {
    runId: '',
    status: '',
    startedAt: null,
    durationMs: 0,
    toolCount: 0,
    tokens: 0,
    tokensEstimated: false,
  }
}

function isoNow(): string {
  return new Date().toISOString()
}

let idSeq = 0
function nextId(prefix: string): string {
  idSeq += 1
  return `${prefix}-${Date.now().toString(36)}-${idSeq}`
}

function timestamp(value?: string): number {
  if (!value) return 0
  const time = new Date(value).getTime()
  return Number.isNaN(time) ? 0 : time
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/* ------------------------------------------------------------------ */
/* Store                                                              */
/* ------------------------------------------------------------------ */

export const useSessionStore = defineStore('session', () => {
  const userId = ref<UserId>(DEFAULT_USER_ID)
  const profile = ref<UserProfile | null>(null)
  const profileError = ref('')
  const scenario = ref<Scenario>('ecom')

  const sessions = ref<SessionSummary[]>([])
  const sessionsLoading = ref(false)
  const sessionsError = ref('')
  const creatingSession = ref(false)
  const deletingSessionId = ref('')
  const currentSessionId = ref('')
  const sessionLoading = ref(false)
  const sessionError = ref('')

  const timeline = ref<TimelineItem[]>([])
  const events = ref<RunEvent[]>([])
  const pendingApproval = ref<ApprovalRequest | null>(null)
  const approvalSubmitting = ref(false)
  const approvalError = ref('')

  const streaming = ref(false)
  const streamError = ref('')
  const draft = ref('')
  const lastUserMessage = ref('')
  const runStats = ref<RunStats>(emptyStats())
  const initialized = ref(false)
  /** 用户切换完成后自增；各页面 watch 它重新拉取数据 */
  const dataEpoch = ref(0)

  let streamController: AbortController | null = null
  let bootstrapPromise: Promise<void> | null = null
  /** 每次 run 自增；切换会话/用户时自增以丢弃旧流的迟到回调 */
  let streamEpoch = 0

  const currentUserOption = computed<UserOption | undefined>(() =>
    USER_OPTIONS.find((item) => item.id === userId.value),
  )

  const currentUserLabel = computed(
    () => profile.value?.name || currentUserOption.value?.roleLabel || userId.value,
  )

  const allowedScenarios = computed<Scenario[]>(() => {
    const permissions = profile.value?.permissions
    if (!permissions || permissions.length === 0) return ['ecom', 'ops']
    const has = (permission: string) => permissions.includes(permission)
    const all = has('*') || has('read:all') || has('admin')
    const result: Scenario[] = []
    if (all || has('chat:ecom') || has('ecom') || has('refund:approve')) result.push('ecom')
    if (all || has('chat:ops') || has('ops')) result.push('ops')
    return result.length > 0 ? result : ['ecom', 'ops']
  })

  function hasPermission(permission: string): boolean {
    return profile.value?.permissions.includes(permission) ?? false
  }

  const visibleSessions = computed<SessionSummary[]>(() =>
    sessions.value
      .filter((item) => item.scenario === scenario.value)
      .slice()
      .sort(
        (a, b) =>
          timestamp(b.updated_at ?? b.created_at) - timestamp(a.updated_at ?? a.created_at),
      ),
  )

  const currentSession = computed<SessionSummary | undefined>(() =>
    sessions.value.find((item) => item.session_id === currentSessionId.value),
  )

  const scenarioMeta = computed<ScenarioMeta>(
    () => SCENARIOS.find((item) => item.id === scenario.value) ?? SCENARIOS[0]!,
  )

  const canSend = computed(() => Boolean(currentSessionId.value) && !streaming.value)

  const isPendingApproval = computed(() => pendingApproval.value !== null)

  const runStatusLabel = computed(() => {
    if (streaming.value) return '运行中'
    if (pendingApproval.value) return '待审批'
    const status = runStats.value.status
    if (status === 'DONE') return '已完成'
    if (status === 'FAILED') return '失败'
    if (status === 'WAITING_APPROVAL') return '待审批'
    return '空闲'
  })

  /* ---------------------------- 基础加载 ---------------------------- */

  async function loadProfile(): Promise<void> {
    profileError.value = ''
    const requestUser = userId.value
    try {
      const data = await request<UserProfile>('/api/me', {
        userId: requestUser,
        timeoutMs: 10_000,
      })
      if (requestUser !== userId.value) return
      profile.value = data && typeof data === 'object' ? data : null
    } catch (error) {
      if (requestUser !== userId.value) return
      profile.value = null
      profileError.value = errorText(error, '用户信息加载失败')
    }
  }

  async function loadSessions(options: { silent?: boolean } = {}): Promise<void> {
    if (!options.silent) sessionsLoading.value = true
    sessionsError.value = ''
    const requestUser = userId.value
    try {
      const list = await request<SessionSummary[]>('/api/sessions', {
        userId: requestUser,
        timeoutMs: 15_000,
      })
      if (requestUser !== userId.value) return
      sessions.value = Array.isArray(list) ? list : []
    } catch (error) {
      if (requestUser !== userId.value) return
      sessionsError.value = errorText(error, '会话列表加载失败')
    } finally {
      if (requestUser === userId.value) sessionsLoading.value = false
    }
  }

  async function bootstrap(): Promise<void> {
    if (initialized.value) return
    if (!bootstrapPromise) {
      bootstrapPromise = (async () => {
        await Promise.all([loadProfile(), loadSessions()])
        initialized.value = true
      })().finally(() => {
        bootstrapPromise = null
      })
    }
    return bootstrapPromise
  }

  /* ---------------------------- 会话操作 ---------------------------- */

  function clearConversationState(): void {
    timeline.value = []
    events.value = []
    pendingApproval.value = null
    approvalError.value = ''
    streamError.value = ''
    runStats.value = emptyStats()
  }

  function adoptEmptySession(summary: SessionSummary): void {
    currentSessionId.value = summary.session_id
    clearConversationState()
    sessionError.value = ''
    sessionLoading.value = false
  }

  async function createSession(title?: string): Promise<void> {
    if (creatingSession.value) return
    if (streaming.value) invalidateStream()
    creatingSession.value = true
    sessionsError.value = ''
    const requestUser = userId.value
    const requestScenario = scenario.value
    try {
      const created = await request<SessionSummary>('/api/sessions', {
        method: 'POST',
        userId: requestUser,
        body: { scenario: requestScenario, title: title ?? '新会话' },
      })
      if (requestUser !== userId.value || requestScenario !== scenario.value) return
      const now = isoNow()
      const summary: SessionSummary = {
        session_id: created.session_id,
        title: created.title || title || '新会话',
        scenario: created.scenario || requestScenario,
        status: created.status || 'ACTIVE',
        updated_at: created.updated_at || created.created_at || now,
        created_at: created.created_at || now,
      }
      sessions.value = [summary, ...sessions.value.filter((item) => item.session_id !== summary.session_id)]
      adoptEmptySession(summary)
    } catch (error) {
      if (requestUser === userId.value) {
        sessionsError.value = errorText(error, '新建会话失败')
      }
    } finally {
      creatingSession.value = false
    }
  }

  function mapHistory(messages: SessionMessage[]): TimelineItem[] {
    const items: TimelineItem[] = []
    for (const message of messages) {
      if (message.role === 'tool') {
        const call = message.tool_calls?.[0]
        items.push({
          kind: 'tool',
          id: nextId('tool'),
          name: message.tool_name || call?.name || 'tool',
          args: call?.args ?? null,
          ok: null,
          resultPreview: message.content || '',
          at: message.at,
        })
        continue
      }
      if (message.role === 'user' || message.role === 'assistant') {
        items.push({
          kind: 'message',
          id: nextId('msg'),
          role: message.role,
          content: message.content || '',
          at: message.at,
        })
      }
    }
    return items
  }

  function normalizePendingApproval(
    raw: SessionDetail['pending_approval'],
  ): ApprovalRequest | null {
    if (!raw || typeof raw !== 'object') return null
    const record = raw as Record<string, unknown>
    const approvalId = typeof record.approval_id === 'string' ? record.approval_id : ''
    if (!approvalId) return null

    // 在线 approval 事件已是扁平结构
    if (typeof record.tool === 'string') {
      return {
        approval_id: approvalId,
        tool: record.tool,
        args: isRecord(record.args) ? record.args : {},
        approver_role:
          typeof record.approver_role === 'string' ? record.approver_role : 'unknown',
        reason: typeof record.reason === 'string' ? record.reason : '',
        can_approve: typeof record.can_approve === 'boolean' ? record.can_approve : undefined,
      }
    }

    // GET /api/sessions/{id} 返回的是原始记录：payload.action_requests[0]
    const payload = isRecord(record.payload) ? record.payload : {}
    const requests = Array.isArray(payload.action_requests) ? payload.action_requests : []
    const first = isRecord(requests[0]) ? requests[0] : {}
    return {
      approval_id: approvalId,
      tool: typeof first.name === 'string' ? first.name : 'unknown',
      args: isRecord(first.args) ? first.args : {},
      approver_role: 'unknown',
      reason:
        typeof first.description === 'string' && first.description
          ? first.description
          : '从会话恢复的待审批操作，请确认工具参数后处理。',
      can_approve: hasPermission('approval:act'),
    }
  }

  function applySessionDetail(detail: SessionDetail): void {
    const pending = normalizePendingApproval(detail.pending_approval)
    timeline.value = mapHistory(Array.isArray(detail.messages) ? detail.messages : [])
    events.value = []
    pendingApproval.value = pending
    approvalError.value = ''
    streamError.value = ''
    runStats.value = emptyStats()
    runStats.value.runId = detail.run_id ?? ''
    runStats.value.status = pending ? 'WAITING_APPROVAL' : ''

    const summary = sessions.value.find((item) => item.session_id === detail.session_id)
    if (summary) {
      summary.title = detail.title || summary.title
      summary.status = detail.status || summary.status
      if (pending) summary.status = 'WAITING_APPROVAL'
    }
  }

  async function selectSession(sessionId: string): Promise<void> {
    if (!sessionId) return
    if (streaming.value) invalidateStream()
    currentSessionId.value = sessionId
    sessionLoading.value = true
    sessionError.value = ''
    const requestUser = userId.value
    try {
      const detail = await request<SessionDetail>(
        `/api/sessions/${encodeURIComponent(sessionId)}`,
        { userId: requestUser, timeoutMs: 15_000 },
      )
      if (requestUser !== userId.value || currentSessionId.value !== sessionId) return
      applySessionDetail(detail)
    } catch (error) {
      if (requestUser === userId.value && currentSessionId.value === sessionId) {
        sessionError.value = errorText(error, '会话详情加载失败')
      }
    } finally {
      if (currentSessionId.value === sessionId) sessionLoading.value = false
    }
  }

  async function ensureSessionForCurrentScenario(): Promise<void> {
    if (sessionsError.value) return
    const candidates = visibleSessions.value
    if (candidates.length > 0) {
      await selectSession(candidates[0]!.session_id)
      return
    }
    await createSession()
  }

  async function ensureChatReady(preferredScenario?: Scenario, prompt?: string): Promise<void> {
    await bootstrap()
    if (preferredScenario && preferredScenario !== scenario.value) {
      await switchScenario(preferredScenario)
    } else if (!currentSessionId.value && !sessionsError.value) {
      await ensureSessionForCurrentScenario()
    }
    if (prompt) draft.value = prompt
  }

  async function switchScenario(next: Scenario): Promise<void> {
    if (next === scenario.value) return
    if (streaming.value) invalidateStream()
    scenario.value = next
    currentSessionId.value = ''
    clearConversationState()
    sessionError.value = ''
    if (sessionsError.value) return
    await createSession()
  }

  async function deleteSession(sessionId: string): Promise<void> {
    if (!sessionId || deletingSessionId.value) return
    if (streaming.value && sessionId === currentSessionId.value) invalidateStream()
    deletingSessionId.value = sessionId
    const requestUser = userId.value
    try {
      await request<{ deleted: boolean }>(`/api/sessions/${encodeURIComponent(sessionId)}`, {
        method: 'DELETE',
        userId: requestUser,
      })
      if (requestUser !== userId.value) return
      sessions.value = sessions.value.filter((item) => item.session_id !== sessionId)
      if (currentSessionId.value === sessionId) {
        currentSessionId.value = ''
        clearConversationState()
        const next = visibleSessions.value[0]
        if (next) await selectSession(next.session_id)
      }
    } catch (error) {
      if (requestUser === userId.value) {
        sessionsError.value = errorText(error, '删除会话失败')
      }
    } finally {
      deletingSessionId.value = ''
    }
  }

  /* ---------------------------- 发送 / 流式 ---------------------------- */

  function appendDelta(delta: string, assistantId: { value: string }): void {
    if (!delta) return
    if (!assistantId.value) {
      const item: MessageItem = {
        kind: 'message',
        id: nextId('msg'),
        role: 'assistant',
        content: '',
        at: isoNow(),
        streaming: true,
      }
      timeline.value.push(item)
      assistantId.value = item.id
    }
    const target = timeline.value.find((entry) => entry.id === assistantId.value)
    if (target && target.kind === 'message') target.content += delta
  }

  function finishAssistant(assistantId: { value: string }): void {
    if (!assistantId.value) return
    const target = timeline.value.find((entry) => entry.id === assistantId.value)
    if (target && target.kind === 'message') target.streaming = false
    assistantId.value = ''
  }

  /** 作废当前流：切换会话 / 用户 / 场景时调用，避免旧回调污染新状态 */
  function invalidateStream(): void {
    streamEpoch += 1
    if (streamController) {
      streamController.abort()
      streamController = null
    }
    streaming.value = false
  }

  function estimateRunTokens(startIndex = 0): number {
    const text = timeline.value
      .slice(startIndex)
      .map((item) =>
        item.kind === 'message'
          ? item.content
          : `${item.name}\n${item.resultPreview}`,
      )
      .join('\n')
    return estimateTokens(text)
  }

  async function runStream(
    url: string,
    body: ChatRequestBody | ApprovalRequestBody,
    options: { userText?: string; resetLog?: boolean } = {},
  ): Promise<void> {
    streamError.value = ''
    approvalError.value = ''
    if (options.resetLog !== false) events.value = []
    runStats.value = emptyStats()
    runStats.value.startedAt = Date.now()
    const estimateStart = timeline.value.length

    if (options.userText) {
      timeline.value.push({
        kind: 'message',
        id: nextId('msg'),
        role: 'user',
        content: options.userText,
        at: isoNow(),
      })
    }

    streaming.value = true
    const runEpoch = ++streamEpoch
    const active = () => runEpoch === streamEpoch
    const controller = new AbortController()
    streamController = controller
    const assistantId = { value: '' }
    let terminal = false
    let serverDuration = false

    const handlers: StreamHandlers = {
      userId: userId.value,
      signal: controller.signal,
      onMeta: (meta) => {
        if (!active()) return
        if (meta.run_id) runStats.value.runId = meta.run_id
        if (meta.session_id && meta.session_id !== currentSessionId.value) {
          currentSessionId.value = meta.session_id
        }
      },
      onNode: (node) => {
        if (!active()) return
        const tone: RunEvent['tone'] =
          /fail|error/i.test(node.status)
            ? 'error'
            : /wait|pause/i.test(node.status)
              ? 'warn'
              : /end|done|ok/i.test(node.status)
                ? 'success'
                : 'info'
        events.value.push({
          id: nextId('evt'),
          node: node.node,
          status: node.status,
          ms: node.ms,
          at: isoNow(),
          tone,
        })
        if (events.value.length > 300) events.value.splice(0, events.value.length - 300)
      },
      onTool: (tool) => {
        if (!active()) return
        runStats.value.toolCount += 1
        timeline.value.push({
          kind: 'tool',
          id: nextId('tool'),
          name: tool.name,
          args: tool.args,
          ok: tool.ok,
          resultPreview: tool.result_preview ?? '',
          ms: tool.ms,
          at: isoNow(),
        })
      },
      onMessage: (message) => {
        if (!active()) return
        appendDelta(message.delta, assistantId)
      },
      onApproval: (approval) => {
        if (!active()) return
        terminal = true
        finishAssistant(assistantId)
        pendingApproval.value = approval
        runStats.value.status = 'WAITING_APPROVAL'
        events.value.push({
          id: nextId('evt'),
          node: 'human_approval',
          status: `WAITING · ${approval.approver_role}`,
          at: isoNow(),
          tone: 'warn',
        })
      },
      onDone: (done) => {
        if (!active()) return
        terminal = true
        finishAssistant(assistantId)
        runStats.value.status = done.status || 'DONE'
        if (done.run_id) runStats.value.runId = done.run_id
        const duration = done.duration_ms ?? done.ms
        if (typeof duration === 'number' && duration >= 0) {
          runStats.value.durationMs = duration
          serverDuration = true
        }
        const tokens = done.tokens ?? done.usage?.total_tokens ?? done.usage?.tokens
        if (typeof tokens === 'number' && Number.isFinite(tokens)) {
          runStats.value.tokens = tokens
          runStats.value.tokensEstimated = false
        }
      },
      onError: (error) => {
        if (!active()) return
        terminal = true
        finishAssistant(assistantId)
        runStats.value.status = 'FAILED'
        streamError.value = error.message || '后端返回错误'
      },
      onUnknown: (event, data) => {
        if (!active()) return
        events.value.push({
          id: nextId('evt'),
          node: `sse:${event}`,
          status: typeof data === 'string' ? data.slice(0, 80) : 'ignored',
          at: isoNow(),
          tone: 'info',
        })
      },
    }

    try {
      await streamChat(url, body, handlers)
      if (!active()) return
      if (!terminal && !controller.signal.aborted) {
        streamError.value =
          'SSE 连接在收到结束事件前中断，当前显示已接收到的内容。可点击“重试”重新同步会话。'
      }
      if (runStats.value.status === 'FAILED' && !streamError.value) {
        streamError.value = '本次运行失败（FAILED），可重试或打开 Trace 查看详情。'
      }
    } catch (error) {
      if (!active()) return
      if (controller.signal.aborted) {
        events.value.push({
          id: nextId('evt'),
          node: 'stream',
          status: '已手动停止',
          at: isoNow(),
          tone: 'warn',
        })
      } else {
        streamError.value = errorText(error, '流式连接失败')
        runStats.value.status = 'FAILED'
      }
    } finally {
      if (!active()) {
        if (streamController === controller) streamController = null
        return
      }
      finishAssistant(assistantId)
      if (!serverDuration && runStats.value.startedAt) {
        runStats.value.durationMs = Date.now() - runStats.value.startedAt
      }
      if (runStats.value.tokens === 0) {
        runStats.value.tokens = estimateRunTokens(estimateStart)
        runStats.value.tokensEstimated = true
      }
      streaming.value = false
      if (streamController === controller) streamController = null

      const summary = sessions.value.find((item) => item.session_id === currentSessionId.value)
      if (summary) {
        summary.updated_at = isoNow()
        if (runStats.value.status) summary.status = runStats.value.status
      }
      void loadSessions({ silent: true })
    }
  }

  async function sendMessage(text: string): Promise<void> {
    const content = text.trim()
    if (!content || streaming.value || pendingApproval.value) return
    if (!currentSessionId.value) {
      await createSession()
      if (!currentSessionId.value) return
    }
    draft.value = ''
    lastUserMessage.value = content
    pendingApproval.value = null
    await runStream('/api/chat', { session_id: currentSessionId.value, message: content }, {
      userText: content,
      resetLog: true,
    })
  }

  async function submitApproval(
    decision: ApprovalDecision,
    args?: Record<string, unknown>,
  ): Promise<void> {
    const approval = pendingApproval.value
    if (!approval || approvalSubmitting.value || streaming.value) return
    approvalSubmitting.value = true
    approvalError.value = ''
    const body: ApprovalRequestBody = { decision }
    if (decision === 'edit') {
      body.args = args ?? approval.args
      body.note = '审批人编辑参数后批准'
    } else if (decision === 'reject') {
      body.note = '审批人拒绝'
    } else {
      body.note = '审批人批准'
    }

    const beforeRunId = runStats.value.runId
    pendingApproval.value = null
    try {
      await runStream(
        `/api/approvals/${encodeURIComponent(approval.approval_id)}`,
        body,
        { resetLog: false },
      )
      const runAdvanced = runStats.value.runId !== '' && runStats.value.runId !== beforeRunId
      if (!runAdvanced && streamError.value) {
        pendingApproval.value = approval
        approvalError.value = streamError.value
        streamError.value = ''
      }
    } finally {
      approvalSubmitting.value = false
    }
  }

  function stopStream(): void {
    if (streamController) streamController.abort()
  }

  async function retry(): Promise<void> {
    streamError.value = ''
    if (runStats.value.runId && currentSessionId.value) {
      await selectSession(currentSessionId.value)
      return
    }
    const message = lastUserMessage.value
    if (!message) return
    const last = timeline.value[timeline.value.length - 1]
    if (last && last.kind === 'message' && last.role === 'user' && last.content === message) {
      timeline.value.pop()
    }
    await sendMessage(message)
  }

  function dismissStreamError(): void {
    streamError.value = ''
  }

  /* ---------------------------- 用户 ---------------------------- */

  async function switchUser(nextUserId: UserId): Promise<void> {
    if (nextUserId === userId.value) return
    // 低权限角色触发审批后，切到审批角色时尝试续接该待审批会话（后端允许 approval:act 访问）
    const handoff =
      pendingApproval.value &&
      pendingApproval.value.can_approve === false &&
      currentSessionId.value
        ? {
            sessionId: currentSessionId.value,
            scenario: scenario.value,
            title: currentSession.value?.title || '待审批会话',
          }
        : null
    invalidateStream()
    userId.value = nextUserId
    profile.value = null
    profileError.value = ''
    sessions.value = []
    sessionsError.value = ''
    sessionsLoading.value = false
    creatingSession.value = false
    deletingSessionId.value = ''
    currentSessionId.value = ''
    sessionLoading.value = false
    approvalSubmitting.value = false
    clearConversationState()
    draft.value = ''
    lastUserMessage.value = ''
    await loadProfile()
    const canAct = hasPermission('approval:act')
    if (handoff && canAct) {
      scenario.value = handoff.scenario
      await loadSessions()
      if (!sessions.value.some((item) => item.session_id === handoff.sessionId)) {
        sessions.value = [
          {
            session_id: handoff.sessionId,
            title: handoff.title,
            scenario: handoff.scenario,
            status: 'WAITING_APPROVAL',
            updated_at: isoNow(),
          },
          ...sessions.value,
        ]
      }
      await selectSession(handoff.sessionId)
      dataEpoch.value += 1
      return
    }
    const allowed = allowedScenarios.value
    if (allowed.length > 0 && !allowed.includes(scenario.value)) {
      scenario.value = allowed[0]!
    }
    await loadSessions()
    dataEpoch.value += 1
  }

  return {
    // state
    userId,
    profile,
    profileError,
    scenario,
    sessions,
    sessionsLoading,
    sessionsError,
    creatingSession,
    deletingSessionId,
    currentSessionId,
    sessionLoading,
    sessionError,
    timeline,
    events,
    pendingApproval,
    approvalSubmitting,
    approvalError,
    streaming,
    streamError,
    draft,
    lastUserMessage,
    runStats,
    initialized,
    dataEpoch,
    // computed
    currentUserOption,
    currentUserLabel,
    allowedScenarios,
    visibleSessions,
    currentSession,
    scenarioMeta,
    canSend,
    isPendingApproval,
    runStatusLabel,
    // actions
    bootstrap,
    loadProfile,
    loadSessions,
    ensureChatReady,
    createSession,
    selectSession,
    switchScenario,
    deleteSession,
    sendMessage,
    submitApproval,
    stopStream,
    retry,
    dismissStreamError,
    switchUser,
  }
})
