<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ApprovalCard from '../components/ApprovalCard.vue'
import MessageBubble from '../components/MessageBubble.vue'
import ToolCallCard from '../components/ToolCallCard.vue'
import { SCENARIOS, useSessionStore } from '../stores/session'
import type { Scenario } from '../api/types'
import {
  formatClock,
  formatDuration,
  formatRelative,
  formatTokens,
} from '../utils/format'

const store = useSessionStore()
const route = useRoute()
const router = useRouter()

const scenarioTabs = SCENARIOS
const quickPrompts = [
  '查订单 SO20240512001',
  '退款 12000 需要谁审批',
  'ALERT-9002 怎么处理',
] as const

const streamEl = ref<HTMLElement | null>(null)
const textareaEl = ref<HTMLTextAreaElement | null>(null)
const stick = ref(true)
const railOpen = ref(false)
const confirmingDelete = ref('')
const now = ref(Date.now())

let clockTimer: number | undefined
let confirmTimer: number | undefined

const liveDuration = computed(() => {
  if (store.streaming && store.runStats.startedAt) {
    return Math.max(0, now.value - store.runStats.startedAt)
  }
  return store.runStats.durationMs
})

const hasRun = computed(() => Boolean(store.runStats.runId) || store.streaming)
const durationText = computed(() => {
  if (!hasRun.value) return '—'
  if (!store.streaming && liveDuration.value === 0) return '—'
  return formatDuration(liveDuration.value)
})
const toolCountText = computed(() => (hasRun.value ? String(store.runStats.toolCount) : '—'))
const tokensText = computed(() => {
  if (!hasRun.value || store.runStats.tokens === 0) return '—'
  return `${store.runStats.tokensEstimated ? '≈' : ''}${formatTokens(store.runStats.tokens)}`
})

const contentLength = computed(() =>
  store.timeline.reduce(
    (sum, item) =>
      sum + (item.kind === 'message' ? item.content.length : item.resultPreview.length),
    0,
  ),
)

const scrollSignal = computed(
  () =>
    `${store.timeline.length}:${contentLength.value}:${store.streaming}:${Boolean(
      store.pendingApproval,
    )}`,
)

const thinking = computed(
  () =>
    store.streaming &&
    !store.timeline.some((item) => item.kind === 'message' && item.streaming),
)

const canSubmit = computed(
  () =>
    !store.streaming &&
    !store.creatingSession &&
    !store.pendingApproval &&
    store.draft.trim().length > 0,
)

const latestEvent = computed(() => store.events[store.events.length - 1])

const runStatusTone = computed(() => {
  if (store.streaming) return 'tone-blue'
  if (store.pendingApproval) return 'tone-orange'
  if (store.runStats.status === 'DONE') return 'tone-green'
  if (store.runStats.status === 'FAILED') return 'tone-red'
  return 'tone-gray'
})

function statusLabel(status?: string): string {
  const value = (status || '').toUpperCase()
  if (value.includes('WAITING')) return '待审批'
  if (value === 'ACTIVE' || value === 'RUNNING' || value === 'PENDING') return '进行中'
  if (value === 'DONE' || value === 'COMPLETED' || value === 'SUCCESS') return '已完成'
  if (value === 'FAILED' || value === 'ERROR') return '失败'
  return status || '—'
}

function statusTone(status?: string): string {
  const value = (status || '').toUpperCase()
  if (value.includes('WAITING')) return 'tone-orange'
  if (value === 'ACTIVE' || value === 'RUNNING' || value === 'PENDING') return 'tone-blue'
  if (value === 'DONE' || value === 'COMPLETED' || value === 'SUCCESS') return 'tone-green'
  if (value === 'FAILED' || value === 'ERROR') return 'tone-red'
  return 'tone-gray'
}

function queryString(key: string): string {
  const value = route.query[key]
  return typeof value === 'string' ? value : ''
}

function queryScenario(): Scenario | undefined {
  const value = route.query.scenario
  return value === 'ecom' || value === 'ops' ? value : undefined
}

async function scrollToBottom(force = false): Promise<void> {
  if (!force && !stick.value) return
  await nextTick()
  const el = streamEl.value
  if (!el) return
  el.scrollTop = el.scrollHeight
}

function onStreamScroll(): void {
  const el = streamEl.value
  if (!el) return
  stick.value = el.scrollHeight - el.scrollTop - el.clientHeight < 100
}

function autoResize(): void {
  const el = textareaEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 168)}px`
}

async function focusComposer(): Promise<void> {
  await nextTick()
  textareaEl.value?.focus()
}

async function applyRouteIntent(): Promise<boolean> {
  const prompt = queryString('prompt')
  const preferred = queryScenario()
  if (!prompt && !preferred) return false
  await store.ensureChatReady(preferred, prompt || undefined)
  if (prompt) {
    store.draft = prompt
    await focusComposer()
  }
  await router.replace({ name: 'chat', query: {} })
  return true
}

async function bootstrap(): Promise<void> {
  const prompt = queryString('prompt')
  const preferred = queryScenario()
  await store.ensureChatReady(preferred, prompt || undefined)
  if (prompt) {
    store.draft = prompt
    await focusComposer()
  }
  if (prompt || preferred) {
    await router.replace({ name: 'chat', query: {} })
  }
  stick.value = true
  await scrollToBottom(true)
  autoResize()
}

async function submit(): Promise<void> {
  if (store.streaming || store.pendingApproval) return
  const text = store.draft.trim()
  if (!text) return
  await store.sendMessage(text)
  await scrollToBottom(true)
}

async function sendQuick(prompt: string): Promise<void> {
  if (store.streaming || store.pendingApproval) return
  store.draft = prompt
  await submit()
}

async function switchScenario(next: Scenario): Promise<void> {
  if (next === store.scenario || store.streaming) return
  railOpen.value = false
  await store.switchScenario(next)
  stick.value = true
  await scrollToBottom(true)
  await focusComposer()
}

async function pickSession(sessionId: string): Promise<void> {
  railOpen.value = false
  stick.value = true
  await store.selectSession(sessionId)
  await scrollToBottom(true)
}

async function createSession(): Promise<void> {
  railOpen.value = false
  await store.createSession()
  stick.value = true
  await focusComposer()
}

function onDeleteClick(sessionId: string): void {
  if (confirmingDelete.value === sessionId) {
    confirmingDelete.value = ''
    if (confirmTimer !== undefined) window.clearTimeout(confirmTimer)
    void store.deleteSession(sessionId)
    return
  }
  confirmingDelete.value = sessionId
  if (confirmTimer !== undefined) window.clearTimeout(confirmTimer)
  confirmTimer = window.setTimeout(() => {
    confirmingDelete.value = ''
  }, 3200)
}

function onComposerKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey) return
  if (event.isComposing) return
  event.preventDefault()
  void submit()
}

async function approve(): Promise<void> {
  await store.submitApproval('approve')
  await scrollToBottom(true)
}

async function reject(): Promise<void> {
  await store.submitApproval('reject')
  await scrollToBottom(true)
}

async function editAndApprove(args: Record<string, unknown>): Promise<void> {
  await store.submitApproval('edit', args)
  await scrollToBottom(true)
}

async function retryStream(): Promise<void> {
  await store.retry()
  await scrollToBottom(true)
}

function startClock(): void {
  stopClock()
  now.value = Date.now()
  clockTimer = window.setInterval(() => {
    now.value = Date.now()
  }, 250)
}

function stopClock(): void {
  if (clockTimer !== undefined) {
    window.clearInterval(clockTimer)
    clockTimer = undefined
  }
}

watch(
  () => store.streaming,
  (value) => {
    if (value) startClock()
    else stopClock()
  },
  { immediate: true },
)

watch(
  () => scrollSignal.value,
  () => {
    void scrollToBottom()
  },
)

watch(
  () => store.currentSessionId,
  () => {
    stick.value = true
    void scrollToBottom(true)
  },
)

watch(
  () => store.draft,
  () => {
    void nextTick(autoResize)
  },
)

watch(
  () => store.dataEpoch,
  async () => {
    await store.ensureChatReady()
    stick.value = true
    await scrollToBottom(true)
  },
)

watch(
  () => [route.query.prompt, route.query.scenario],
  () => {
    if (route.name === 'chat') void applyRouteIntent()
  },
)

onMounted(() => {
  void bootstrap()
})

onBeforeUnmount(() => {
  stopClock()
  if (confirmTimer !== undefined) window.clearTimeout(confirmTimer)
})
</script>

<template>
  <div class="chat-view">
    <header class="chat-toolbar">
      <div class="scenario-switch segmented" role="tablist" aria-label="场景切换">
        <button
          v-for="tab in scenarioTabs"
          :key="tab.id"
          type="button"
          role="tab"
          :aria-selected="store.scenario === tab.id"
          :class="{ active: store.scenario === tab.id }"
          :disabled="store.streaming"
          :title="store.streaming ? '运行中无法切换场景' : tab.description"
          @click="switchScenario(tab.id)"
        >
          <span class="scenario-mark" :class="tab.id" />
          {{ tab.label }}
          <small>{{ tab.short }}</small>
        </button>
      </div>

      <div class="run-stats">
        <span class="run-status badge" :class="runStatusTone">
          <span class="dot" :class="{ live: store.streaming }" />
          {{ store.runStatusLabel }}
        </span>
        <span class="stat">
          <em>耗时</em>
          <strong class="num">{{ durationText }}</strong>
        </span>
        <span class="stat">
          <em>工具</em>
          <strong class="num">{{ toolCountText }}</strong>
        </span>
        <span
          class="stat"
          :title="
            store.runStats.tokensEstimated
              ? 'done 事件未返回 usage，此处按字符本地估算'
              : '来自 done 事件 usage'
          "
        >
          <em>tokens</em>
          <strong class="num">{{ tokensText }}</strong>
        </span>
        <RouterLink
          v-if="store.runStats.runId"
          class="trace-link"
          :to="`/trace/${store.runStats.runId}`"
          title="打开本次 run 的 Trace"
        >
          Trace
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M7 17 17 7M9 7h8v8" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </RouterLink>
      </div>

      <button
        type="button"
        class="btn btn-sm rail-toggle"
        :class="{ active: railOpen }"
        @click="railOpen = !railOpen"
      >
        会话
        <span class="badge tone-gray">{{ store.visibleSessions.length }}</span>
      </button>
    </header>

    <div class="chat-grid">
      <aside class="session-rail" :class="{ open: railOpen }">
        <div class="rail-head">
          <span class="rail-title">
            会话
            <em>{{ store.visibleSessions.length }}</em>
          </span>
          <div class="row">
            <button
              type="button"
              class="icon-btn"
              title="刷新会话列表"
              :disabled="store.sessionsLoading"
              @click="store.loadSessions()"
            >
              <span v-if="store.sessionsLoading" class="spinner" />
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                <path
                  d="M20 11a8 8 0 1 0-2.3 6.2M20 5v6h-6"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
            <button
              type="button"
              class="btn btn-sm"
              :disabled="store.creatingSession || store.streaming"
              @click="createSession"
            >
              <span v-if="store.creatingSession" class="spinner" />
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
                <path d="M12 5v14M5 12h14" stroke-linecap="round" />
              </svg>
              新建
            </button>
          </div>
        </div>

        <div v-if="store.sessionsError" class="rail-error">
          <p>{{ store.sessionsError }}</p>
          <button type="button" class="btn btn-sm" @click="store.loadSessions()">重试</button>
        </div>

        <div v-else-if="store.sessionsLoading" class="rail-skeleton">
          <div v-for="n in 4" :key="n" class="skeleton rail-skeleton-row" />
        </div>

        <div v-else-if="store.visibleSessions.length === 0" class="rail-empty">
          <p>暂无会话</p>
          <button type="button" class="btn btn-sm" @click="createSession">新建第一个会话</button>
        </div>

        <ul v-else class="session-list">
          <li v-for="item in store.visibleSessions" :key="item.session_id">
            <div
              class="session-item"
              :class="{ active: item.session_id === store.currentSessionId }"
            >
              <button type="button" class="session-pick" @click="pickSession(item.session_id)">
                <span class="session-title">{{ item.title || '未命名会话' }}</span>
                <span class="session-meta">
                  <span class="badge" :class="statusTone(item.status)">
                    {{ statusLabel(item.status) }}
                  </span>
                  <span class="session-time">{{ formatRelative(item.updated_at) }}</span>
                </span>
              </button>
              <button
                type="button"
                class="session-del"
                :class="{ confirming: confirmingDelete === item.session_id }"
                :title="
                  confirmingDelete === item.session_id ? '再次点击确认删除' : '删除会话'
                "
                :aria-label="`删除会话 ${item.title}`"
                @click.stop="onDeleteClick(item.session_id)"
              >
                <span v-if="confirmingDelete === item.session_id" class="del-confirm">确认?</span>
                <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
                  <path
                    d="M4 7h16M9 7V5h6v2M6.5 7l.8 12h9.4l.8-12M10 11v4.5M14 11v4.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
          </li>
        </ul>

        <div class="rail-foot">
          <span>{{ store.scenarioMeta.label }}</span>
          <span class="mono">{{ store.currentSessionId || '无会话' }}</span>
        </div>
      </aside>

      <section class="stream-panel">
        <div ref="streamEl" class="stream" @scroll="onStreamScroll">
          <div v-if="store.profileError" class="banner warn">
            <span class="banner-icon">!</span>
            <div class="banner-text">
              <strong>用户信息加载失败</strong>
              <p>{{ store.profileError }}</p>
            </div>
            <button type="button" class="btn btn-sm" @click="store.loadProfile()">重试</button>
          </div>

          <div v-if="store.sessionError" class="error-state session-error">
            <div class="empty-icon">!</div>
            <h3>会话详情加载失败</h3>
            <p>{{ store.sessionError }}</p>
            <button
              type="button"
              class="btn btn-sm"
              @click="store.selectSession(store.currentSessionId)"
            >
              重试加载
            </button>
          </div>

          <div v-else-if="store.sessionLoading" class="stream-loading">
            <div class="skeleton" style="width: 42%; height: 12px" />
            <div class="skeleton" style="width: 72%; height: 12px" />
            <div class="skeleton" style="width: 58%; height: 12px" />
            <p>读取会话消息…</p>
          </div>

          <template v-else>
            <div
              v-if="store.timeline.length === 0 && !store.streaming && !store.pendingApproval"
              class="chat-empty"
            >
              <div class="empty-logo">
                <svg viewBox="0 0 24 24" fill="none">
                  <path
                    d="M12 2.6 20 7.2v9.6L12 21.4 4 16.8V7.2Z"
                    stroke="#7cc0ff"
                    stroke-width="1.2"
                    stroke-linejoin="round"
                  />
                  <circle cx="12" cy="12" r="2.2" fill="#7cc0ff" />
                </svg>
              </div>
              <h2>开始一次 {{ store.scenarioMeta.label }} Agent 会话</h2>
              <p>
                {{ store.scenarioMeta.description }}。<br />
                工具调用、人工审批与 Trace 会在同一条消息流里完整呈现。
              </p>
              <div class="empty-prompts">
                <button
                  v-for="prompt in quickPrompts"
                  :key="prompt"
                  type="button"
                  class="prompt-card"
                  @click="sendQuick(prompt)"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                    <path d="M5 12h13M13 6l6 6-6 6" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                  {{ prompt }}
                </button>
              </div>
              <p class="empty-note">
                当前身份 <span class="mono">{{ store.userId }}</span> ·
                {{ store.currentUserLabel }} ·
                {{ store.currentSessionId ? 'Enter 发送' : '发送时自动创建会话' }}
              </p>
            </div>

            <details v-if="store.events.length > 0" class="event-panel">
              <summary>
                <span class="event-badge">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                    <path d="M4 6h16M4 12h16M4 18h10" stroke-linecap="round" />
                  </svg>
                </span>
                <span class="event-title">系统 / 节点事件</span>
                <span class="badge tone-gray">{{ store.events.length }}</span>
                <span v-if="latestEvent" class="event-latest mono">
                  {{ latestEvent.node }} · {{ latestEvent.status }}
                </span>
                <svg
                  class="event-chevron"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                >
                  <path d="m6 9 6 6 6-6" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </summary>
              <ol class="event-list">
                <li v-for="event in store.events" :key="event.id">
                  <span class="event-time mono">{{ formatClock(event.at) }}</span>
                  <span class="event-dot" :class="`tone-${event.tone}`" />
                  <span class="event-node mono">{{ event.node }}</span>
                  <span class="event-status">{{ event.status }}</span>
                  <span class="event-ms num">{{
                    event.ms !== undefined ? formatDuration(event.ms) : ''
                  }}</span>
                </li>
              </ol>
            </details>

            <div
              v-for="item in store.timeline"
              :key="item.id"
              class="timeline-item"
              :class="`is-${item.kind}`"
            >
              <MessageBubble
                v-if="item.kind === 'message'"
                :role="item.role"
                :content="item.content"
                :at="item.at"
                :streaming="item.streaming"
              />
              <ToolCallCard
                v-else
                :name="item.name"
                :args="item.args"
                :result-preview="item.resultPreview"
                :ms="item.ms"
                :ok="item.ok"
              />
            </div>

            <div v-if="thinking" class="thinking-row">
              <span class="thinking-avatar">A</span>
              <div class="thinking-bubble">
                <span class="dot" />
                <span class="dot" />
                <span class="dot" />
                Agent 正在调用工具 / 生成回答…
              </div>
            </div>

            <ApprovalCard
              v-if="store.pendingApproval"
              :approval="store.pendingApproval"
              :submitting="store.approvalSubmitting"
              :error="store.approvalError"
              @approve="approve"
              @reject="reject"
              @edit="editAndApprove"
            />

            <div v-if="store.streamError" class="stream-error" role="alert">
              <span class="stream-error-icon">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path
                    d="M12 3.5 21 19.5H3Z"
                    stroke-linejoin="round"
                  />
                  <path d="M12 9v4.5M12 16.8h.01" stroke-linecap="round" />
                </svg>
              </span>
              <div class="stream-error-text">
                <strong>连接 / 运行异常</strong>
                <p>{{ store.streamError }}</p>
              </div>
              <div class="row">
                <button type="button" class="btn btn-sm" @click="retryStream">重试</button>
                <button
                  type="button"
                  class="btn btn-sm btn-ghost"
                  @click="store.dismissStreamError()"
                >
                  关闭
                </button>
              </div>
            </div>
          </template>
        </div>

        <div class="composer">
          <div class="chips" aria-label="快捷提问">
            <button
              v-for="prompt in quickPrompts"
              :key="prompt"
              type="button"
              class="chip"
              :disabled="store.streaming || Boolean(store.pendingApproval)"
              @click="sendQuick(prompt)"
            >
              {{ prompt }}
            </button>
          </div>

          <div class="composer-box" :class="{ busy: store.streaming }">
            <textarea
              ref="textareaEl"
              v-model="store.draft"
              class="composer-input"
              rows="1"
              placeholder="描述业务问题，例如：查订单 SO20240512001 / 退款 12000 需要谁审批"
              :disabled="store.streaming"
              @keydown="onComposerKeydown"
            />
            <div class="composer-foot">
              <span class="composer-hint">
                <template v-if="store.streaming">Agent 运行中，可停止后继续输入</template>
                <template v-else-if="store.pendingApproval">
                  请先处理上方的待审批操作，再继续提问
                </template>
                <template v-else>
                  <span class="kbd">Enter</span> 发送
                  <span class="kbd">Shift + Enter</span> 换行
                </template>
              </span>
              <div class="row">
                <button
                  v-if="store.streaming"
                  type="button"
                  class="btn btn-sm"
                  @click="store.stopStream()"
                >
                  <span class="stop-mark" />
                  停止
                </button>
                <button
                  v-else
                  type="button"
                  class="btn btn-primary send-btn"
                  :disabled="!canSubmit"
                  @click="submit"
                >
                  <span v-if="store.creatingSession" class="spinner light" />
                  <template v-else>
                    发送
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9">
                      <path d="M4 12h14M12 6l6 6-6 6" stroke-linecap="round" stroke-linejoin="round" />
                    </svg>
                  </template>
                </button>
              </div>
            </div>
          </div>
          <p class="composer-note">
            SSE 流式输出 · 审批与工具调用实时回传 · 身份
            <span class="mono">{{ store.userId }}</span>
          </p>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.chat-view {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: calc(100dvh - var(--topbar-h) - 50px);
  min-height: 560px;
}

.chat-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  flex-shrink: 0;
}

.scenario-mark {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-3);
}

.scenario-mark.ecom {
  background: var(--cyan);
  box-shadow: 0 0 8px rgba(69, 200, 216, 0.5);
}

.scenario-mark.ops {
  background: var(--orange);
  box-shadow: 0 0 8px rgba(240, 160, 60, 0.5);
}

.run-stats {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-left: auto;
  padding: 4px 10px 4px 6px;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: rgba(10, 16, 23, 0.6);
  flex-wrap: wrap;
}

.run-status {
  height: 22px;
}

.stat {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  white-space: nowrap;
}

.stat em {
  font-style: normal;
  font-size: 9.5px;
  color: var(--text-4);
  letter-spacing: 0.04em;
}

.stat strong {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-2);
}

.trace-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 22px;
  padding: 0 7px;
  border-radius: 5px;
  border: 1px solid rgba(77, 159, 255, 0.22);
  background: var(--accent-dim);
  color: #8cc4ff;
  font-size: 10px;
  font-weight: 600;
}

.trace-link svg {
  width: 11px;
  height: 11px;
}

.trace-link:hover {
  color: #b9dcff;
  border-color: rgba(77, 159, 255, 0.42);
}

.rail-toggle {
  display: none;
}

.chat-grid {
  position: relative;
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 256px minmax(0, 1fr);
  gap: 12px;
}

/* --------------------------- Session rail -------------------------- */

.session-rail {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--bg-panel);
  overflow: hidden;
}

.rail-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border-soft);
  flex-shrink: 0;
}

.rail-title {
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--text-2);
  display: flex;
  align-items: center;
  gap: 6px;
}

.rail-title em {
  font-style: normal;
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--text-4);
  padding: 0 4px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.04);
}

.rail-head .spacer {
  flex: 1;
}

.rail-head .icon-btn {
  width: 27px;
  height: 27px;
}

.rail-head .row {
  margin-left: auto;
}

.rail-error {
  margin: 10px;
  padding: 10px;
  border: 1px solid rgba(240, 97, 90, 0.28);
  border-radius: 8px;
  background: var(--red-dim);
  color: #ffb3ae;
  font-size: 10.5px;
  line-height: 1.55;
}

.rail-error p {
  margin-bottom: 8px;
  word-break: break-word;
}

.rail-error .btn {
  width: 100%;
}

.rail-skeleton {
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rail-skeleton-row {
  height: 42px;
  border-radius: 7px;
}

.rail-empty {
  padding: 26px 16px;
  text-align: center;
  color: var(--text-3);
  font-size: 11px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.session-list {
  list-style: none;
  margin: 0;
  padding: 6px;
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}

.session-item {
  position: relative;
  display: flex;
  align-items: stretch;
  border-radius: 8px;
  border: 1px solid transparent;
  transition: background var(--t), border-color var(--t);
}

.session-item:hover {
  background: var(--bg-hover);
}

.session-item.active {
  background: var(--bg-active);
  border-color: rgba(77, 159, 255, 0.2);
}

.session-pick {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
  padding: 9px 8px 9px 10px;
  border: none;
  background: transparent;
  color: var(--text-2);
  text-align: left;
}

.session-title {
  width: 100%;
  font-size: 11.5px;
  font-weight: 500;
  color: var(--text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-item.active .session-title {
  color: #d8ebff;
}

.session-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.session-meta .badge {
  height: 17px;
  font-size: 9px;
  padding: 0 5px;
}

.session-time {
  font-size: 9.5px;
  color: var(--text-4);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-del {
  width: 29px;
  flex-shrink: 0;
  border: none;
  background: transparent;
  color: var(--text-4);
  display: grid;
  place-items: center;
  border-radius: 0 7px 7px 0;
  opacity: 0;
  transition: opacity var(--t), background var(--t), color var(--t);
}

.session-item:hover .session-del,
.session-del:focus-visible,
.session-del.confirming {
  opacity: 1;
}

.session-del svg {
  width: 13px;
  height: 13px;
}

.session-del:hover {
  color: #ff9b95;
  background: rgba(240, 97, 90, 0.1);
}

.session-del.confirming {
  width: 52px;
  color: #ffb3ae;
  background: var(--red-dim);
}

@media (hover: none) {
  .session-del {
    opacity: 0.75;
  }
}

.del-confirm {
  font-size: 9.5px;
  font-weight: 600;
}

.rail-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--border-soft);
  font-size: 9px;
  color: var(--text-4);
  flex-shrink: 0;
}

.rail-foot .mono {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ----------------------------- Stream ------------------------------ */

.stream-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid var(--border);
  border-radius: 12px;
  background:
    radial-gradient(900px 300px at 50% -10%, rgba(67, 118, 175, 0.05), transparent 65%),
    var(--bg-app);
  overflow: hidden;
}

.stream {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 13px;
  scroll-behavior: auto;
}

.timeline-item {
  display: flex;
  flex-direction: column;
}

.timeline-item.is-tool {
  padding-left: 38px;
}

.banner {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 9px 11px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.02);
  font-size: 10.5px;
}

.banner.warn {
  border-color: rgba(240, 160, 60, 0.28);
  background: var(--orange-dim);
}

.banner-icon {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 50%;
  border: 1px solid rgba(240, 160, 60, 0.5);
  color: #ffc072;
  font-size: 10px;
  font-weight: 700;
}

.banner-text {
  flex: 1;
  min-width: 0;
}

.banner-text strong {
  display: block;
  font-size: 10.5px;
  color: #ffd9a6;
}

.banner-text p {
  margin-top: 1px;
  font-size: 10px;
  color: var(--text-3);
  word-break: break-word;
}

.banner .btn {
  flex-shrink: 0;
}

.session-error {
  margin: auto;
  width: min(460px, 100%);
}

.stream-loading {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 18px 4px;
}

.stream-loading p {
  font-size: 11px;
  color: var(--text-3);
}

/* ----------------------------- Empty ------------------------------- */

.chat-empty {
  margin: auto;
  text-align: center;
  max-width: 620px;
  padding: 20px 0;
}

.empty-logo {
  width: 46px;
  height: 46px;
  margin: 0 auto 14px;
  display: grid;
  place-items: center;
  border-radius: 13px;
  border: 1px solid #28425e;
  background: radial-gradient(circle at 32% 24%, #1d456e, #0d1722 74%);
  box-shadow: 0 0 0 8px rgba(77, 159, 255, 0.04);
}

.empty-logo svg {
  width: 24px;
  height: 24px;
}

.chat-empty h2 {
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.01em;
}

.chat-empty > p {
  margin-top: 7px;
  font-size: 11.5px;
  line-height: 1.8;
  color: var(--text-3);
}

.empty-prompts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 20px 0 14px;
}

.prompt-card {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 10px 11px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.018);
  color: var(--text-2);
  font-size: 11px;
  text-align: left;
  line-height: 1.45;
  transition: background var(--t), border-color var(--t), color var(--t);
}

.prompt-card:hover {
  background: var(--bg-active);
  border-color: rgba(77, 159, 255, 0.28);
  color: #cfe6ff;
}

.prompt-card svg {
  width: 13px;
  height: 13px;
  flex-shrink: 0;
  color: var(--accent);
}

.empty-note {
  font-size: 10px;
  color: var(--text-4);
}

.empty-note .mono {
  color: var(--text-3);
}

/* ---------------------------- Events ------------------------------- */

.event-panel {
  align-self: flex-start;
  width: min(100%, 760px);
  border: 1px solid var(--border);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.012);
  overflow: hidden;
}

.event-panel summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  cursor: pointer;
  list-style: none;
  user-select: none;
}

.event-panel summary::-webkit-details-marker {
  display: none;
}

.event-badge {
  width: 17px;
  height: 17px;
  display: grid;
  place-items: center;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-3);
}

.event-badge svg {
  width: 11px;
  height: 11px;
}

.event-title {
  font-size: 10.5px;
  font-weight: 600;
  color: var(--text-2);
}

.event-latest {
  margin-left: auto;
  font-size: 9.5px;
  color: var(--text-4);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 45%;
}

.event-chevron {
  width: 12px;
  height: 12px;
  color: var(--text-4);
  transition: transform var(--t);
}

.event-panel[open] .event-chevron {
  transform: rotate(180deg);
}

.event-list {
  list-style: none;
  margin: 0;
  padding: 3px 10px 9px;
  border-top: 1px solid var(--border-soft);
  max-height: 200px;
  overflow-y: auto;
}

.event-list li {
  display: grid;
  grid-template-columns: 54px 7px minmax(80px, 0.8fr) minmax(100px, 1.4fr) 48px;
  align-items: center;
  gap: 8px;
  padding: 3px 0;
  font-size: 10px;
}

.event-time {
  color: var(--text-4);
  font-size: 9px;
}

.event-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--text-4);
}

.event-dot.tone-success {
  background: var(--green);
}

.event-dot.tone-warn {
  background: var(--orange);
}

.event-dot.tone-error {
  background: var(--red);
}

.event-dot.tone-info {
  background: var(--accent);
}

.event-node {
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.event-status {
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.event-ms {
  text-align: right;
  color: var(--text-4);
  font-size: 9px;
}

/* ---------------------------- Thinking ----------------------------- */

.thinking-row {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.thinking-avatar {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 8px;
  border: 1px solid #2f5580;
  background: linear-gradient(150deg, #1d446d, #122334);
  color: #b7dcff;
  font-size: 11px;
  font-weight: 600;
}

.thinking-bubble {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 10px 13px;
  border: 1px solid var(--border);
  border-radius: 3px 11px 11px 11px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 11px;
}

.thinking-bubble .dot {
  width: 5px;
  height: 5px;
  background: var(--accent);
  animation: dot-pulse 1.2s ease-in-out infinite;
}

.thinking-bubble .dot:nth-child(2) {
  animation-delay: 0.15s;
}

.thinking-bubble .dot:nth-child(3) {
  animation-delay: 0.3s;
  margin-right: 4px;
}

/* ----------------------------- Errors ------------------------------ */

.stream-error {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid rgba(240, 97, 90, 0.3);
  border-radius: 9px;
  background: rgba(240, 97, 90, 0.07);
}

.stream-error-icon {
  width: 22px;
  height: 22px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 6px;
  background: var(--red-dim);
  color: #ff928b;
}

.stream-error-icon svg {
  width: 14px;
  height: 14px;
}

.stream-error-text {
  flex: 1;
  min-width: 0;
}

.stream-error-text strong {
  display: block;
  font-size: 11px;
  color: #ffb3ae;
}

.stream-error-text p {
  margin-top: 2px;
  font-size: 10.5px;
  color: #d99a96;
  line-height: 1.6;
  word-break: break-word;
}

/* ---------------------------- Composer ----------------------------- */

.composer {
  flex-shrink: 0;
  padding: 9px 14px 10px;
  border-top: 1px solid var(--border);
  background: rgba(10, 16, 23, 0.7);
}

.chips {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.chip {
  height: 23px;
  padding: 0 9px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.018);
  color: var(--text-3);
  font-size: 10px;
  white-space: nowrap;
  transition: background var(--t), color var(--t), border-color var(--t);
}

.chip:hover:not(:disabled) {
  background: var(--accent-dim);
  border-color: rgba(77, 159, 255, 0.3);
  color: #a9d2ff;
}

.chip:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.composer-box {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border-strong);
  border-radius: 10px;
  background: var(--bg-input);
  transition: border-color var(--t), box-shadow var(--t);
}

.composer-box:focus-within {
  border-color: #3f7fc4;
  box-shadow: 0 0 0 3px rgba(77, 159, 255, 0.1);
}

.composer-box.busy {
  opacity: 0.8;
}

.composer-input {
  width: 100%;
  min-height: 40px;
  max-height: 168px;
  resize: none;
  border: none;
  background: transparent;
  padding: 10px 12px 4px;
  color: var(--text-1);
  font-size: 12.5px;
  line-height: 1.6;
  outline: none;
}

.composer-input::placeholder {
  color: var(--text-4);
}

.composer-input:disabled {
  cursor: not-allowed;
}

.composer-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 5px 8px 8px 12px;
}

.composer-hint {
  font-size: 9.5px;
  color: var(--text-4);
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

.composer-hint .kbd {
  margin-right: 1px;
}

.composer-foot .row {
  margin-left: auto;
}

.send-btn {
  height: 29px;
  padding: 0 13px;
}

.send-btn svg {
  width: 14px;
  height: 14px;
}

.stop-mark {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  background: currentColor;
}

.composer-note {
  margin-top: 5px;
  font-size: 9px;
  color: var(--text-4);
  text-align: right;
}

.composer-note .mono {
  color: var(--text-3);
}

/* --------------------------- Responsive ---------------------------- */

@media (max-width: 1180px) {
  .chat-grid {
    grid-template-columns: 1fr;
  }

  .session-rail {
    display: none;
  }

  .session-rail.open {
    display: flex;
    position: absolute;
    inset: 0 auto 0 0;
    width: 272px;
    z-index: 30;
    box-shadow: var(--shadow-2);
  }

  .rail-toggle {
    display: inline-flex;
  }
}

@media (max-width: 900px) {
  .chat-view {
    height: calc(100dvh - var(--topbar-h) - 34px);
    min-height: 480px;
  }

  .stream {
    padding: 14px;
  }

  .run-stats {
    order: 3;
    width: 100%;
    margin-left: 0;
    justify-content: space-between;
  }

  .empty-prompts {
    grid-template-columns: 1fr;
  }

  .timeline-item.is-tool {
    padding-left: 0;
  }
}

@media (max-width: 640px) {
  .chat-toolbar {
    gap: 8px;
  }

  .scenario-switch {
    flex: 1;
  }

  .scenario-switch button {
    flex: 1;
    justify-content: center;
    padding: 0 8px;
  }

  .stream {
    padding: 12px 10px;
  }

  .composer {
    padding: 8px 10px;
  }

  .composer-hint {
    display: none;
  }

  .composer-note {
    display: none;
  }

  .stream-error {
    flex-direction: column;
  }

  .event-list li {
    grid-template-columns: 46px 7px minmax(70px, 1fr) minmax(80px, 1.2fr);
  }

  .event-ms {
    display: none;
  }
}
</style>
