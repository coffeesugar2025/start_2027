<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, request } from '../api/client'
import type { TraceResponse, TraceSpan } from '../api/types'
import MetricCard from '../components/MetricCard.vue'
import TraceWaterfall from '../components/TraceWaterfall.vue'
import { useSessionStore } from '../stores/session'
import { errorText } from '../utils/error'
import { formatDuration, formatNumber, prettyJson } from '../utils/format'

const session = useSessionStore()
const route = useRoute()
const router = useRouter()

const trace = ref<TraceResponse | null>(null)
const loading = ref(false)
const loadError = ref('')
const notFound = ref(false)
const loadedRunId = ref('')
const selectedId = ref('')
const runInput = ref('')

interface SpanRow {
  span: TraceSpan
  depth: number
}

const KIND_COLORS: Record<string, string> = {
  llm: '#a97bf5',
  model: '#a97bf5',
  tool: '#3fce7c',
  retriever: '#45c8d8',
  retrieval: '#45c8d8',
  chain: '#4d9fff',
  graph: '#f0a03c',
  agent: '#78b7ff',
  prompt: '#e8c44a',
  parser: '#f07bab',
  approval: '#e8c44a',
  node: '#4d9fff',
}

const spanRows = computed<SpanRow[]>(() => {
  const spans = trace.value?.spans ?? []
  if (spans.length === 0) return []
  const byId = new Map(spans.map((span) => [span.id, span]))
  const children = new Map<string | null, TraceSpan[]>()
  for (const span of spans) {
    const parentId = span.parent_id && byId.has(span.parent_id) ? span.parent_id : null
    const list = children.get(parentId) ?? []
    list.push(span)
    children.set(parentId, list)
  }

  const rows: SpanRow[] = []
  const visited = new Set<string>()
  const sortByStart = (a: TraceSpan, b: TraceSpan) => a.start_ms - b.start_ms

  const walk = (parentId: string | null, depth: number) => {
    const list = (children.get(parentId) ?? []).slice().sort(sortByStart)
    for (const span of list) {
      if (visited.has(span.id)) continue
      visited.add(span.id)
      rows.push({ span, depth })
      walk(span.id, depth + 1)
    }
  }
  walk(null, 0)

  for (const span of spans) {
    if (!visited.has(span.id)) rows.push({ span, depth: 0 })
  }
  return rows
})

const selectedSpan = computed<TraceSpan | null>(() => {
  const spans = trace.value?.spans ?? []
  return spans.find((span) => span.id === selectedId.value) ?? null
})

const spansCount = computed(() => trace.value?.summary.spans ?? trace.value?.spans.length ?? 0)
const totalDuration = computed(() => trace.value?.summary.duration_ms ?? 0)
const errors = computed(() => trace.value?.summary.errors ?? [])
const errorSpanCount = computed(
  () => (trace.value?.spans ?? []).filter((span) => Boolean(span.error)).length,
)
const attributesJson = computed(() => prettyJson(selectedSpan.value?.attributes ?? {}))
const errorTone = computed<'danger' | 'success'>(() =>
  errors.value.length || errorSpanCount.value ? 'danger' : 'success',
)
const errorHeading = computed(() =>
  loadError.value ? 'Trace 加载失败' : '未找到该 run 的 Trace',
)

function colorOf(span: TraceSpan): string {
  if (span.error) return '#f0615a'
  return KIND_COLORS[(span.kind || '').toLowerCase()] ?? '#4d9fff'
}

function kindInitial(kind: string): string {
  const value = (kind || '?').trim()
  return value.slice(0, 1).toUpperCase()
}

async function load(runId: string): Promise<void> {
  if (!runId) {
    trace.value = null
    loadedRunId.value = ''
    return
  }
  loading.value = true
  loadError.value = ''
  notFound.value = false
  selectedId.value = ''
  loadedRunId.value = runId
  const epoch = session.dataEpoch
  try {
    const data = await request<TraceResponse>(`/api/trace/${encodeURIComponent(runId)}`, {
      userId: session.userId,
      timeoutMs: 15_000,
    })
    if (epoch !== session.dataEpoch || loadedRunId.value !== runId) return
    trace.value = data
    if (Array.isArray(data.spans) && data.spans.length > 0) {
      const preferred =
        data.spans.find((span) => span.error) ??
        data.spans.find((span) => !span.parent_id) ??
        data.spans[0]
      selectedId.value = preferred?.id ?? ''
    }
  } catch (error) {
    if (epoch !== session.dataEpoch || loadedRunId.value !== runId) return
    trace.value = null
    if (error instanceof ApiError && error.status === 404) {
      notFound.value = true
    } else {
      loadError.value = errorText(error, 'Trace 加载失败')
    }
  } finally {
    if (loadedRunId.value === runId) loading.value = false
  }
}

function openRun(): void {
  const runId = runInput.value.trim()
  if (!runId) return
  if (runId === loadedRunId.value) {
    void load(runId)
    return
  }
  void router.push({ name: 'trace', params: { runId } })
}

function loadCurrentRun(): void {
  const runId = session.runStats.runId
  if (!runId) return
  runInput.value = runId
  void router.push({ name: 'trace', params: { runId } })
}

function retry(): void {
  if (loadedRunId.value) void load(loadedRunId.value)
}

function resetLookup(): void {
  runInput.value = ''
  trace.value = null
  loadedRunId.value = ''
  loadError.value = ''
  notFound.value = false
  void router.push({ name: 'trace' })
}

function selectSpan(id: string): void {
  selectedId.value = id
}

watch(
  () => route.params.runId,
  (value) => {
    const runId = typeof value === 'string' ? value : ''
    if (!runId) {
      trace.value = null
      loadedRunId.value = ''
      loadError.value = ''
      notFound.value = false
      return
    }
    runInput.value = runId
    void load(runId)
  },
  { immediate: true },
)

watch(
  () => session.dataEpoch,
  () => {
    if (loadedRunId.value) void load(loadedRunId.value)
  },
)
</script>

<template>
  <div class="page trace-view">
    <div class="page-header">
      <div class="page-heading">
        <h2>Trace 追踪</h2>
        <p>
          按 run_id 查看 Agent 执行瀑布与 Span 属性。Trace 由后端 Tracer 采集，也可以从对话工作台的
          “Trace”按钮直接跳转。
        </p>
      </div>
      <div class="page-header-actions trace-lookup">
        <input
          v-model="runInput"
          class="input run-input"
          placeholder="RUN-xxxxxxxx"
          aria-label="run_id"
          @keydown.enter="openRun"
        />
        <button type="button" class="btn btn-primary" :disabled="loading" @click="openRun">
          <span v-if="loading" class="spinner light" />
          查看
        </button>
        <button
          v-if="session.runStats.runId && session.runStats.runId !== loadedRunId"
          type="button"
          class="btn btn-sm"
          title="加载当前对话会话最近一次 run"
          @click="loadCurrentRun"
        >
          当前会话 run
        </button>
      </div>
    </div>

    <section v-if="!loadedRunId && !loading" class="panel">
      <div class="panel-body">
        <div class="empty-state trace-empty">
          <div class="empty-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
              <path d="M3 12h4l2.5-6 4 12 2.5-6H21" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
          <h3>输入 run_id 查看调用链</h3>
          <p>
            每次对话的 <span class="mono">meta</span> / <span class="mono">done</span>
            事件都会返回 run_id，粘贴到上方输入框即可加载该次运行的全部 Span。
          </p>
          <button
            v-if="session.runStats.runId"
            type="button"
            class="btn btn-sm"
            @click="loadCurrentRun"
          >
            加载当前会话 run（{{ session.runStats.runId }}）
          </button>
        </div>
      </div>
    </section>

    <section v-else-if="loading" class="panel">
      <div class="panel-body trace-skeleton">
        <div class="skeleton" style="width: 32%; height: 20px" />
        <div class="skeleton" style="width: 100%; height: 74px; border-radius: 9px" />
        <div class="trace-skeleton-grid">
          <div class="skeleton" style="height: 260px; border-radius: 9px" />
          <div class="skeleton" style="height: 260px; border-radius: 9px" />
        </div>
        <p>加载 Trace 数据…</p>
      </div>
    </section>

    <section v-else-if="notFound || loadError" class="panel">
      <div class="panel-body">
        <div class="error-state">
          <div class="empty-icon">!</div>
          <h3>{{ errorHeading }}</h3>
          <p v-if="loadError">{{ loadError }}</p>
          <p v-else>
            <span class="mono">{{ loadedRunId }}</span>
            在后端没有对应 Trace。可能该 run 未开启 tracing、已过期清理，或 run_id 拼写有误。
          </p>
          <div class="row" style="justify-content: center">
            <button type="button" class="btn btn-sm" @click="retry">重试</button>
            <button type="button" class="btn btn-sm btn-ghost" @click="resetLookup">
              清空输入
            </button>
          </div>
        </div>
      </div>
    </section>

    <template v-else-if="trace">
      <section class="trace-summary">
        <div class="trace-id">
          <span class="subtle">RUN ID</span>
          <strong class="mono">{{ trace.run_id }}</strong>
        </div>
        <MetricCard label="Spans" :value="formatNumber(spansCount)" tone="accent" hint="总跨度数量" />
        <MetricCard
          label="总耗时"
          :value="formatDuration(totalDuration)"
          tone="purple"
          hint="Span 耗时合计"
        />
        <MetricCard
          label="错误"
          :value="String(errors.length || errorSpanCount)"
          :tone="errorTone"
          :hint="errors.length || errorSpanCount ? '存在失败 Span / 错误' : '本次运行无错误'"
        />
      </section>

      <div v-if="errors.length > 0" class="trace-errors">
        <span class="errors-label">SUMMARY ERRORS</span>
        <ul>
          <li v-for="(message, index) in errors" :key="index">{{ message }}</li>
        </ul>
      </div>

      <section v-if="trace.spans.length === 0" class="panel">
        <div class="panel-body">
          <div class="empty-state">
            <div class="empty-icon">∅</div>
            <h3>该 run 没有 Span 数据</h3>
            <p>后端返回了空 spans，请确认 Tracer 已在该 run 中启用。</p>
            <button type="button" class="btn btn-sm" @click="retry">重新加载</button>
          </div>
        </div>
      </section>

      <template v-else>
        <TraceWaterfall
          :spans="trace.spans"
          :selected-id="selectedId"
          @select="selectSpan"
        />

        <div class="trace-grid">
          <section class="panel span-tree-panel">
            <div class="panel-head">
              <span class="panel-title">
                Span 树
                <span class="count">{{ trace.spans.length }}</span>
              </span>
              <span class="panel-sub">按开始时间缩进</span>
            </div>
            <div class="span-tree">
              <button
                v-for="row in spanRows"
                :key="row.span.id"
                type="button"
                class="span-row"
                :class="{
                  selected: row.span.id === selectedId,
                  'has-error': Boolean(row.span.error),
                }"
                :style="{ paddingLeft: `${10 + row.depth * 14}px` }"
                :title="`${row.span.name} · ${row.span.kind}`"
                @click="selectSpan(row.span.id)"
              >
                <span class="kind-icon" :style="{ color: colorOf(row.span), borderColor: colorOf(row.span) }">
                  {{ kindInitial(row.span.kind) }}
                </span>
                <span class="span-name">{{ row.span.name }}</span>
                <span class="span-kind">{{ row.span.kind }}</span>
                <span class="span-ms num">{{ formatDuration(row.span.duration_ms) }}</span>
                <span v-if="row.span.error" class="err-dot" title="该 Span 有错误" />
              </button>
            </div>
          </section>

          <section class="panel span-detail">
            <div class="panel-head">
              <span class="panel-title">Span 详情</span>
              <span v-if="selectedSpan" class="panel-sub mono">{{ selectedSpan.id }}</span>
            </div>

            <div v-if="!selectedSpan" class="panel-body">
              <div class="empty-state detail-empty">
                <div class="empty-icon">←</div>
                <h3>选择左侧 Span</h3>
                <p>点击树节点或瀑布条，查看属性 JSON、耗时与错误信息。</p>
              </div>
            </div>

            <div v-else class="panel-body detail-body">
              <div class="detail-title">
                <span class="kind-icon large" :style="{ color: colorOf(selectedSpan), borderColor: colorOf(selectedSpan) }">
                  {{ kindInitial(selectedSpan.kind) }}
                </span>
                <div>
                  <h3>{{ selectedSpan.name }}</h3>
                  <p class="mono">{{ selectedSpan.kind }}</p>
                </div>
              </div>

              <div class="detail-grid">
                <div class="detail-kv">
                  <span>开始</span>
                  <strong class="mono">{{ formatNumber(selectedSpan.start_ms) }} ms</strong>
                </div>
                <div class="detail-kv">
                  <span>耗时</span>
                  <strong class="mono">{{ formatDuration(selectedSpan.duration_ms) }}</strong>
                </div>
                <div class="detail-kv">
                  <span>父 Span</span>
                  <strong class="mono">{{ selectedSpan.parent_id || '—（root）' }}</strong>
                </div>
              </div>

              <div class="detail-block">
                <h4>属性 JSON</h4>
                <pre>{{ attributesJson }}</pre>
              </div>

              <div v-if="selectedSpan.error" class="detail-error">
                <h4>错误</h4>
                <p>{{ selectedSpan.error }}</p>
              </div>
            </div>
          </section>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.trace-lookup {
  flex-wrap: nowrap;
}

.run-input {
  width: 220px;
  height: 33px;
  font-family: var(--font-mono);
  font-size: 11px;
}

.trace-empty {
  padding: 44px 24px;
}

.trace-empty .empty-icon svg {
  width: 18px;
  height: 18px;
}

.trace-empty p .mono {
  color: var(--text-2);
}

.trace-skeleton {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
}

.trace-skeleton-grid {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 12px;
}

.trace-skeleton p {
  font-size: 11px;
  color: var(--text-3);
}

.trace-summary {
  display: grid;
  grid-template-columns: 1.4fr repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.trace-id {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 4px;
  padding: 13px 14px;
  border: 1px solid var(--border);
  border-radius: 11px;
  background: var(--bg-panel);
  min-width: 0;
}

.trace-id .subtle {
  font-size: 9px;
  letter-spacing: 0.12em;
}

.trace-id strong {
  font-size: 12px;
  color: #b9d3ee;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trace-errors {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 10px 13px;
  border: 1px solid rgba(240, 97, 90, 0.3);
  border-radius: 9px;
  background: rgba(240, 97, 90, 0.06);
}

.errors-label {
  flex-shrink: 0;
  font-size: 9px;
  font-weight: 600;
  letter-spacing: 0.1em;
  color: #ff928b;
  padding-top: 2px;
}

.trace-errors ul {
  margin: 0;
  padding-left: 16px;
  font-size: 10.5px;
  color: #e0a8a4;
  line-height: 1.7;
}

.trace-grid {
  display: grid;
  grid-template-columns: minmax(280px, 360px) minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}

.span-tree-panel,
.span-detail {
  min-width: 0;
}

.span-tree {
  max-height: 460px;
  overflow-y: auto;
  padding: 5px;
}

.span-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding-right: 9px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--text-2);
  text-align: left;
  transition: background var(--t-fast), border-color var(--t-fast);
}

.span-row:hover {
  background: var(--bg-hover);
}

.span-row.selected {
  background: var(--bg-active);
  border-color: rgba(77, 159, 255, 0.22);
  color: var(--text-1);
}

.span-row.has-error .span-name {
  color: #ffb3ae;
}

.kind-icon {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 4px;
  border: 1px solid currentColor;
  background: rgba(255, 255, 255, 0.03);
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  line-height: 1;
}

.kind-icon.large {
  width: 28px;
  height: 28px;
  font-size: 12px;
  border-radius: 7px;
}

.span-name {
  min-width: 0;
  flex: 1;
  font-size: 10.5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.span-kind {
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 8.5px;
  color: var(--text-4);
}

.span-ms {
  flex-shrink: 0;
  width: 46px;
  text-align: right;
  font-size: 9px;
  color: var(--text-3);
}

.err-dot {
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--red);
  box-shadow: 0 0 6px rgba(240, 97, 90, 0.6);
}

.detail-body {
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.detail-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.detail-title h3 {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.35;
  word-break: break-word;
}

.detail-title p {
  margin-top: 1px;
  font-size: 9.5px;
  color: var(--text-4);
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
}

.detail-kv {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 8px 10px;
  border: 1px solid var(--border-soft);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.012);
}

.detail-kv span {
  font-size: 9px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-4);
}

.detail-kv strong {
  font-size: 10.5px;
  font-weight: 500;
  color: var(--text-2);
  word-break: break-all;
}

.detail-block h4,
.detail-error h4 {
  margin: 0 0 5px;
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-4);
}

.detail-block pre {
  margin: 0;
  max-height: 320px;
  overflow: auto;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 7px;
  background: #080d13;
  color: #b7cbe2;
  font-family: var(--font-mono);
  font-size: 10.5px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}

.detail-error {
  padding: 9px 11px;
  border: 1px solid rgba(240, 97, 90, 0.3);
  border-radius: 7px;
  background: var(--red-dim);
}

.detail-error h4 {
  color: #ff928b;
}

.detail-error p {
  font-size: 10.5px;
  color: #ffb3ae;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.detail-empty {
  padding: 40px 20px;
}

@media (max-width: 1024px) {
  .trace-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .trace-id {
    grid-column: span 2;
  }

  .trace-grid {
    grid-template-columns: 1fr;
  }

  .span-tree {
    max-height: 300px;
  }
}

@media (max-width: 640px) {
  .trace-lookup {
    width: 100%;
    flex-wrap: wrap;
  }

  .run-input {
    flex: 1;
    width: auto;
    min-width: 0;
  }

  .trace-summary {
    grid-template-columns: 1fr;
  }

  .trace-id {
    grid-column: auto;
  }

  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
