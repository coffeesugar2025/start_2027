import type {
  ApprovalRequestBody,
  ChatApprovalEvent,
  ChatDoneEvent,
  ChatErrorEvent,
  ChatMessageEvent,
  ChatMetaEvent,
  ChatNodeEvent,
  ChatRequestBody,
  ChatToolEvent,
  UserId,
} from './types'

const RAW_BASE = (import.meta.env.VITE_API_BASE ?? '').trim()

/** 去掉尾部斜杠；为空时使用相对路径（由 Vite 代理 / 同源反向代理转发）。 */
export const API_BASE = RAW_BASE.replace(/\/+$/, '')

export const DEFAULT_USER_ID: UserId = 'U-1001'

export class ApiError extends Error {
  readonly status: number
  readonly detail: string

  constructor(message: string, status = 0, detail = '') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

function buildUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path
  return `${API_BASE}${path}`
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function extractMessage(payload: unknown): string {
  if (typeof payload === 'string') return payload.trim()
  if (!isRecord(payload)) return ''
  const detail = payload.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === 'string') return item
        if (isRecord(item) && typeof item.msg === 'string') return item.msg
        return ''
      })
      .filter(Boolean)
      .join('；')
  }
  if (typeof payload.message === 'string') return payload.message
  if (typeof payload.error === 'string') return payload.error
  return ''
}

async function readErrorResponse(response: Response): Promise<string> {
  let text = ''
  try {
    text = await response.text()
  } catch {
    text = ''
  }
  if (!text) return `请求失败（HTTP ${response.status}）`
  try {
    const message = extractMessage(JSON.parse(text) as unknown)
    if (message) return message
  } catch {
    // 非 JSON 错误体，直接截断展示
  }
  return `${text.replace(/\s+/g, ' ').trim().slice(0, 240)}（HTTP ${response.status}）`
}

export interface RequestOptions
  extends Omit<RequestInit, 'body' | 'method' | 'headers' | 'signal'> {
  method?: string
  body?: unknown
  headers?: HeadersInit
  /** 身份头 X-User-Id；默认 U-1001 */
  userId?: string
  /** 超时（毫秒），默认 25s；传 0 关闭 */
  timeoutMs?: number
  signal?: AbortSignal
}

/**
 * 统一 JSON 请求封装：自动带 X-User-Id、超时、错误归一化。
 */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = 'GET',
    body,
    headers,
    userId = DEFAULT_USER_ID,
    timeoutMs = 25_000,
    signal: externalSignal,
    ...rest
  } = options

  const controller = new AbortController()
  let timedOut = false
  let timer: number | undefined

  if (externalSignal) {
    if (externalSignal.aborted) controller.abort()
    else externalSignal.addEventListener('abort', () => controller.abort(), { once: true })
  }
  if (timeoutMs > 0) {
    timer = window.setTimeout(() => {
      timedOut = true
      controller.abort()
    }, timeoutMs)
  }

  const finalHeaders = new Headers(headers)
  finalHeaders.set('Accept', 'application/json')
  finalHeaders.set('X-User-Id', userId)
  if (body !== undefined && !finalHeaders.has('Content-Type')) {
    finalHeaders.set('Content-Type', 'application/json')
  }

  try {
    const response = await fetch(buildUrl(path), {
      ...rest,
      method,
      headers: finalHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    })

    if (!response.ok) {
      throw new ApiError(await readErrorResponse(response), response.status)
    }

    if (response.status === 204) return undefined as T
    const text = await response.text()
    if (!text.trim()) return undefined as T
    try {
      return JSON.parse(text) as T
    } catch {
      throw new ApiError('后端响应不是合法 JSON', response.status, text.slice(0, 200))
    }
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error instanceof DOMException && error.name === 'AbortError') {
      if (timedOut) throw new ApiError(`请求超时（${Math.round(timeoutMs / 1000)}s）`)
      throw new ApiError('请求已取消')
    }
    const reason = error instanceof Error ? error.message : String(error)
    throw new ApiError(`无法连接后端（${reason}）`)
  } finally {
    if (timer !== undefined) window.clearTimeout(timer)
  }
}

/* ------------------------------------------------------------------ */
/* SSE                                                                 */
/* ------------------------------------------------------------------ */

export type ChatStreamEvent =
  | { event: 'meta'; data: ChatMetaEvent }
  | { event: 'node'; data: ChatNodeEvent }
  | { event: 'tool'; data: ChatToolEvent }
  | { event: 'message'; data: ChatMessageEvent }
  | { event: 'approval'; data: ChatApprovalEvent }
  | { event: 'done'; data: ChatDoneEvent }
  | { event: 'error'; data: ChatErrorEvent }

export interface StreamHandlers {
  userId?: string
  signal?: AbortSignal
  onOpen?: () => void
  onMeta?: (data: ChatMetaEvent) => void
  onNode?: (data: ChatNodeEvent) => void
  onTool?: (data: ChatToolEvent) => void
  onMessage?: (data: ChatMessageEvent) => void
  onApproval?: (data: ChatApprovalEvent) => void
  onDone?: (data: ChatDoneEvent) => void
  onError?: (data: ChatErrorEvent) => void
  /** 每个成功解析的 SSE 事件都会回调（调试/扩展用） */
  onEvent?: (event: ChatStreamEvent) => void
  /** 未知事件或非 JSON data */
  onUnknown?: (event: string, data: unknown) => void
  onClose?: () => void
}

interface RawSseEvent {
  event: string
  data: string
}

/**
 * 手写 SSE 解析器：支持 event / data / 多行 data / 空行分隔 / CRLF / 注释行。
 * 返回时流一定已结束（正常结束、后端 error 事件、HTTP 错误或中断抛错）。
 */
export async function streamChat(
  url: string,
  body: ChatRequestBody | ApprovalRequestBody,
  handlers: StreamHandlers = {},
): Promise<void> {
  const headers = new Headers({
    Accept: 'text/event-stream',
    'Content-Type': 'application/json',
    'Cache-Control': 'no-cache',
    'X-User-Id': handlers.userId ?? DEFAULT_USER_ID,
  })

  let response: Response
  try {
    response = await fetch(buildUrl(url), {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal: handlers.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    const reason = error instanceof Error ? error.message : String(error)
    throw new ApiError(`无法建立连接（${reason}）`)
  }

  if (!response.ok) {
    throw new ApiError(await readErrorResponse(response), response.status)
  }
  if (!response.body) {
    throw new ApiError('当前浏览器不支持流式响应（ReadableStream 不可用）')
  }

  handlers.onOpen?.()

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = (raw: string) => {
    const parsed = parseSseEvent(raw)
    if (!parsed) return
    handleSseEvent(parsed, handlers)
  }

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      if (buffer.charCodeAt(0) === 0xfeff) buffer = buffer.slice(1)

      const { events, rest } = takeSseEvents(buffer)
      buffer = rest
      for (const raw of events) dispatch(raw)
    }
    buffer += decoder.decode()
    if (buffer.trim()) dispatch(buffer)
  } finally {
    reader.releaseLock()
    handlers.onClose?.()
  }
}

const SSE_SEPARATOR = /\r\n\r\n|\n\n|\r\r/g

function takeSseEvents(buffer: string): { events: string[]; rest: string } {
  const events: string[] = []
  let lastIndex = 0
  SSE_SEPARATOR.lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = SSE_SEPARATOR.exec(buffer)) !== null) {
    events.push(buffer.slice(lastIndex, match.index))
    lastIndex = match.index + match[0].length
  }
  return { events, rest: lastIndex > 0 ? buffer.slice(lastIndex) : buffer }
}

function parseSseEvent(raw: string): RawSseEvent | null {
  if (!raw.trim()) return null
  let event = 'message'
  const dataLines: string[] = []

  for (const line of raw.split(/\r\n|\n|\r/)) {
    if (!line || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') event = value || 'message'
    else if (field === 'data') dataLines.push(value)
  }

  if (dataLines.length === 0) return null
  return { event, data: dataLines.join('\n') }
}

function handleSseEvent(raw: RawSseEvent, handlers: StreamHandlers): void {
  let payload: unknown = raw.data
  try {
    payload = JSON.parse(raw.data) as unknown
  } catch {
    // 非 JSON data：交给 unknown 回调；error 事件用纯文本兜底
  }

  switch (raw.event) {
    case 'meta':
      if (isRecord(payload)) {
        const meta: ChatMetaEvent = {
          run_id: typeof payload.run_id === 'string' ? payload.run_id : '',
          session_id: typeof payload.session_id === 'string' ? payload.session_id : '',
        }
        handlers.onMeta?.(meta)
        handlers.onEvent?.({ event: 'meta', data: meta })
      }
      break
    case 'node':
      if (isRecord(payload)) {
        const node: ChatNodeEvent = {
          node: typeof payload.node === 'string' ? payload.node : 'node',
          status: typeof payload.status === 'string' ? payload.status : '',
          ms: typeof payload.ms === 'number' ? payload.ms : undefined,
        }
        handlers.onNode?.(node)
        handlers.onEvent?.({ event: 'node', data: node })
      }
      break
    case 'tool':
      if (isRecord(payload)) {
        const tool: ChatToolEvent = {
          name: typeof payload.name === 'string' ? payload.name : 'tool',
          args: isRecord(payload.args) ? payload.args : null,
          ok: payload.ok !== false,
          result_preview:
            typeof payload.result_preview === 'string' ? payload.result_preview : '',
          ms: typeof payload.ms === 'number' ? payload.ms : undefined,
        }
        handlers.onTool?.(tool)
        handlers.onEvent?.({ event: 'tool', data: tool })
      }
      break
    case 'message':
      if (isRecord(payload)) {
        const message: ChatMessageEvent = {
          role: typeof payload.role === 'string' ? payload.role : 'assistant',
          delta: typeof payload.delta === 'string' ? payload.delta : '',
        }
        handlers.onMessage?.(message)
        handlers.onEvent?.({ event: 'message', data: message })
      }
      break
    case 'approval':
      if (isRecord(payload)) {
        const approval: ChatApprovalEvent = {
          approval_id: typeof payload.approval_id === 'string' ? payload.approval_id : '',
          tool: typeof payload.tool === 'string' ? payload.tool : 'tool',
          args: isRecord(payload.args) ? payload.args : {},
          approver_role:
            typeof payload.approver_role === 'string' ? payload.approver_role : 'unknown',
          reason: typeof payload.reason === 'string' ? payload.reason : '',
          can_approve: typeof payload.can_approve === 'boolean' ? payload.can_approve : undefined,
        }
        handlers.onApproval?.(approval)
        handlers.onEvent?.({ event: 'approval', data: approval })
      }
      break
    case 'done':
      if (isRecord(payload)) {
        const usage = isRecord(payload.usage)
          ? {
              input_tokens:
                typeof payload.usage.input_tokens === 'number'
                  ? payload.usage.input_tokens
                  : undefined,
              output_tokens:
                typeof payload.usage.output_tokens === 'number'
                  ? payload.usage.output_tokens
                  : undefined,
              total_tokens:
                typeof payload.usage.total_tokens === 'number'
                  ? payload.usage.total_tokens
                  : undefined,
              tokens:
                typeof payload.usage.tokens === 'number' ? payload.usage.tokens : undefined,
            }
          : undefined
        const done: ChatDoneEvent = {
          run_id: typeof payload.run_id === 'string' ? payload.run_id : '',
          session_id: typeof payload.session_id === 'string' ? payload.session_id : '',
          status: typeof payload.status === 'string' ? payload.status : 'DONE',
          duration_ms: typeof payload.duration_ms === 'number' ? payload.duration_ms : undefined,
          ms: typeof payload.ms === 'number' ? payload.ms : undefined,
          tools: typeof payload.tools === 'number' ? payload.tools : undefined,
          tokens: typeof payload.tokens === 'number' ? payload.tokens : undefined,
          usage,
        }
        handlers.onDone?.(done)
        handlers.onEvent?.({ event: 'done', data: done })
      }
      break
    case 'error': {
      const message = extractMessage(payload) || '后端返回未知错误'
      const error: ChatErrorEvent = { message }
      handlers.onError?.(error)
      handlers.onEvent?.({ event: 'error', data: error })
      break
    }
    default:
      handlers.onUnknown?.(raw.event, payload)
  }
}

/** 供测试/调试：把 SSE 头信息与身份拼成 headers 对象 */
export function chatHeaders(userId: string = DEFAULT_USER_ID): Record<string, string> {
  return {
    Accept: 'text/event-stream',
    'Content-Type': 'application/json',
    'X-User-Id': userId,
  }
}
