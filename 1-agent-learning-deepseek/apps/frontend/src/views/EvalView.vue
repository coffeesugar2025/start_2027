<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ApiError, request } from '../api/client'
import type { EvalCase, EvalLatency, EvalRunResult, EvalSuite } from '../api/types'
import MetricCard from '../components/MetricCard.vue'
import { useSessionStore } from '../stores/session'
import { errorText } from '../utils/error'
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  formatPercent,
  formatScore,
  formatTokens,
  formatUsd,
} from '../utils/format'

type Tone = 'default' | 'accent' | 'success' | 'warning' | 'danger' | 'purple'

const session = useSessionStore()

const suites = ref<EvalSuite[]>([])
const suitesLoading = ref(false)
const suitesError = ref('')
const selectedSuite = ref('')

const result = ref<EvalRunResult | null>(null)
const resultLoading = ref(false)
const resultError = ref('')
const running = ref(false)
const runError = ref('')

const radius = 54
const circumference = 2 * Math.PI * radius

const currentSuite = computed(() =>
  suites.value.find((suite) => suite.name === selectedSuite.value),
)

const passRate = computed(() => {
  const value = result.value?.pass_rate
  return typeof value === 'number' && Number.isFinite(value) ? Math.max(0, Math.min(1, value)) : 0
})

const failedCount = computed(() => {
  const data = result.value
  if (!data) return 0
  return Math.max(0, (data.total ?? 0) - (data.passed ?? 0))
})

const ringDash = computed(() => `${passRate.value * circumference} ${circumference}`)

const passTone = computed<Tone>(() => {
  if (passRate.value >= 0.9) return 'success'
  if (passRate.value >= 0.7) return 'warning'
  return 'danger'
})

const ringClass = computed(() => {
  if (passRate.value >= 0.9) return 'is-good'
  if (passRate.value >= 0.7) return 'is-mid'
  return 'is-bad'
})

const latency = computed<EvalLatency>(
  () => result.value?.latency ?? { p50: 0, p95: 0, p99: 0 },
)

const latencyMax = computed(() => Math.max(latency.value.p99, latency.value.p95, 1))

const latencyBars = computed(() => [
  {
    label: 'p50',
    value: latency.value.p50,
    width: Math.max(3, (latency.value.p50 / latencyMax.value) * 100),
    tone: 'p50',
  },
  {
    label: 'p95',
    value: latency.value.p95,
    width: Math.max(3, (latency.value.p95 / latencyMax.value) * 100),
    tone: 'p95',
  },
  {
    label: 'p99',
    value: latency.value.p99,
    width: Math.max(3, (latency.value.p99 / latencyMax.value) * 100),
    tone: 'p99',
  },
])

interface CaseRow {
  case_id: string
  passed: boolean
  score: number
  ms: number
  tokens?: number
  tools: string[]
  failures: string[]
}

function splitList(value: string[] | string | null | undefined): string[] {
  if (Array.isArray(value)) return value.filter((item) => item.trim().length > 0)
  if (typeof value === 'string' && value.trim()) {
    return value
      .split(/[,;；]/)
      .map((item) => item.trim())
      .filter(Boolean)
  }
  return []
}

/** 兼容 API.md 契约（case_id/passed/tools[]）与后端 report.table()（case/pass/tools 字符串）。 */
function normalizeCase(raw: EvalCase): CaseRow {
  const passed =
    typeof raw.passed === 'boolean'
      ? raw.passed
      : raw.pass === true || raw.pass === '✅' || raw.pass === 'pass'
  const tools = splitList(raw.tools ?? raw.tools_called)
  return {
    case_id: raw.case_id || raw.case || '—',
    passed,
    score: typeof raw.score === 'number' && Number.isFinite(raw.score) ? raw.score : 0,
    ms: typeof raw.ms === 'number' && Number.isFinite(raw.ms) ? raw.ms : 0,
    tokens: typeof raw.tokens === 'number' ? raw.tokens : undefined,
    tools,
    failures: splitList(raw.failures),
  }
}

const cases = computed<CaseRow[]>(() =>
  Array.isArray(result.value?.cases) ? result.value.cases.map(normalizeCase) : [],
)

async function loadLatest(suiteName: string): Promise<void> {
  if (!suiteName) return
  resultLoading.value = true
  resultError.value = ''
  result.value = null
  const epoch = session.dataEpoch
  try {
    const data = await request<EvalRunResult>(
      `/api/eval/latest?suite=${encodeURIComponent(suiteName)}`,
      { userId: session.userId, timeoutMs: 15_000 },
    )
    if (epoch !== session.dataEpoch) return
    if (selectedSuite.value === suiteName) result.value = data
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    if (error instanceof ApiError && error.status === 404) {
      // 还没有跑过该套件：展示空态，不当作错误
    } else if (selectedSuite.value === suiteName) {
      resultError.value = errorText(error, '最近一次评测结果加载失败')
    }
  } finally {
    if (epoch === session.dataEpoch) resultLoading.value = false
  }
}

async function loadSuites(): Promise<void> {
  suitesLoading.value = true
  suitesError.value = ''
  const epoch = session.dataEpoch
  try {
    const data = await request<EvalSuite[]>('/api/eval/suites', {
      userId: session.userId,
      timeoutMs: 15_000,
    })
    if (epoch !== session.dataEpoch) return
    suites.value = Array.isArray(data) ? data : []
    if (suites.value.length > 0) {
      const exists = suites.value.some((suite) => suite.name === selectedSuite.value)
      selectedSuite.value = exists ? selectedSuite.value : suites.value[0]!.name
      await loadLatest(selectedSuite.value)
    }
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    suitesError.value = errorText(error, '评测套件加载失败')
  } finally {
    if (epoch === session.dataEpoch) suitesLoading.value = false
  }
}

async function selectSuite(name: string): Promise<void> {
  if (running.value || name === selectedSuite.value) return
  selectedSuite.value = name
  await loadLatest(name)
}

async function runEval(): Promise<void> {
  const suiteName = selectedSuite.value
  if (!suiteName || running.value) return
  running.value = true
  runError.value = ''
  resultError.value = ''
  const epoch = session.dataEpoch
  try {
    const data = await request<EvalRunResult>('/api/eval/run', {
      method: 'POST',
      userId: session.userId,
      body: { suite: suiteName },
      timeoutMs: 180_000,
    })
    if (epoch !== session.dataEpoch) return
    if (selectedSuite.value === suiteName) {
      result.value = data
      if (!suites.value.some((suite) => suite.name === data.suite)) {
        suites.value.push({ name: data.suite, cases: data.total })
      }
    }
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    runError.value = errorText(error, '评测运行失败')
  } finally {
    running.value = false
  }
}

function scoreWidth(score: number): string {
  const value = Number.isFinite(score) ? Math.max(0, Math.min(1, score)) : 0
  return `${value * 100}%`
}

watch(
  () => session.dataEpoch,
  () => {
    running.value = false
    resultLoading.value = false
    selectedSuite.value = ''
    result.value = null
    void loadSuites()
  },
)

onMounted(() => {
  void loadSuites()
})
</script>

<template>
  <div class="page eval-view">
    <div class="page-header">
      <div class="page-heading">
        <h2>评测看板</h2>
        <p>
          运行 golden 套件，观察通过率、延迟分位与成本。所有指标来自
          <span class="mono">POST /api/eval/run</span>，当前用户身份会影响可见套件。
        </p>
      </div>
      <div class="page-header-actions">
        <button
          type="button"
          class="btn"
          :disabled="suitesLoading || running"
          @click="loadSuites"
        >
          <span v-if="suitesLoading" class="spinner" />
          刷新套件
        </button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!selectedSuite || running || suitesLoading"
          @click="runEval"
        >
          <span v-if="running" class="spinner light" />
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <path d="M8 5v14l11-7Z" stroke-linejoin="round" />
          </svg>
          {{ running ? '评测运行中…' : '运行评测' }}
        </button>
      </div>
    </div>

    <section v-if="suitesError" class="panel">
      <div class="panel-body">
        <div class="error-state">
          <div class="empty-icon">!</div>
          <h3>评测套件加载失败</h3>
          <p>{{ suitesError }}</p>
          <button type="button" class="btn btn-sm" @click="loadSuites">重试</button>
        </div>
      </div>
    </section>

    <section v-else class="suite-bar">
      <div v-if="suitesLoading" class="suite-loading">
        <div v-for="n in 3" :key="n" class="skeleton suite-skeleton" />
      </div>
      <div v-else-if="suites.length === 0" class="suite-empty">
        后端未返回评测套件（<span class="mono">/api/eval/suites</span> 为空），请先准备
        golden 数据。
      </div>
      <template v-else>
        <button
          v-for="suite in suites"
          :key="suite.name"
          type="button"
          class="suite-card"
          :class="{ active: suite.name === selectedSuite }"
          :disabled="running"
          @click="selectSuite(suite.name)"
        >
          <span class="suite-name mono">{{ suite.name }}</span>
          <span class="suite-meta">
            <span class="badge" :class="suite.name === selectedSuite ? 'tone-blue' : 'tone-gray'">
              {{ suite.cases }} cases
            </span>
            <span v-if="suite.description" class="suite-desc">{{ suite.description }}</span>
          </span>
          <span v-if="suite.name === selectedSuite" class="suite-check">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="m5 12.5 4.5 4.5L19 7" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </span>
        </button>
        <span class="suite-hint">
          {{ currentSuite ? `已选 ${currentSuite.name}` : '选择一个套件' }}
        </span>
      </template>
    </section>

    <div v-if="runError" class="banner-error">
      <span class="error-mark">!</span>
      <div>
        <strong>评测运行失败</strong>
        <p>{{ runError }}</p>
      </div>
      <button type="button" class="btn btn-sm" :disabled="running" @click="runEval">重试</button>
    </div>

    <section v-if="running" class="panel">
      <div class="panel-body running-box">
        <span class="spinner" />
        <div>
          <strong>正在运行 {{ selectedSuite }} 评测</strong>
          <p>套件执行可能需要数秒到数分钟，期间请勿关闭页面。</p>
        </div>
      </div>
    </section>

    <section v-else-if="resultLoading" class="panel">
      <div class="panel-body eval-skeleton">
        <div class="skeleton" style="width: 30%; height: 16px" />
        <div class="metric-skeleton-grid">
          <div v-for="n in 7" :key="n" class="skeleton" style="height: 82px; border-radius: 11px" />
        </div>
        <p>加载最近一次评测结果…</p>
      </div>
    </section>

    <section v-else-if="resultError" class="panel">
      <div class="panel-body">
        <div class="error-state">
          <div class="empty-icon">!</div>
          <h3>评测结果加载失败</h3>
          <p>{{ resultError }}</p>
          <button type="button" class="btn btn-sm" @click="loadLatest(selectedSuite)">重试</button>
        </div>
      </div>
    </section>

    <section v-else-if="!result" class="panel">
      <div class="panel-body">
        <div class="empty-state">
          <div class="empty-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
              <path d="M4 19V9M10 19V5M16 19v-6M22 19H2" stroke-linecap="round" />
            </svg>
          </div>
          <h3>还没有评测结果</h3>
          <p>
            <span class="mono">{{ selectedSuite || '该套件' }}</span>
            暂无历史运行记录。点击“运行评测”执行一次 golden 套件，结果会展示在这里。
          </p>
          <button type="button" class="btn btn-sm btn-primary" :disabled="!selectedSuite" @click="runEval">
            运行 {{ selectedSuite || '评测' }}
          </button>
        </div>
      </div>
    </section>

    <template v-else>
      <div class="result-head">
        <div class="result-title">
          <span class="badge tone-blue">{{ result.suite }}</span>
          <span class="subtle">最近一次运行</span>
          <span class="mono result-time">{{ formatDateTime(result.created_at) }}</span>
        </div>
        <span class="result-pill">
          {{ result.passed }}/{{ result.total }} passed
        </span>
      </div>

      <section class="metric-grid">
        <MetricCard
          label="Pass Rate"
          :value="formatPercent(result.pass_rate)"
          :tone="passTone"
          :hint="`${result.passed}/${result.total} 用例通过`"
        />
        <MetricCard
          label="Passed / Total"
          :value="`${result.passed}/${result.total}`"
          tone="accent"
          :hint="`失败 ${failedCount} 个用例`"
        />
        <MetricCard
          label="P50 延迟"
          :value="formatDuration(result.latency.p50)"
          tone="success"
          hint="中位数"
        />
        <MetricCard
          label="P95 延迟"
          :value="formatDuration(result.latency.p95)"
          tone="warning"
          hint="长尾"
        />
        <MetricCard
          label="P99 延迟"
          :value="formatDuration(result.latency.p99)"
          tone="danger"
          hint="极端长尾"
        />
        <MetricCard
          label="Cost / Task"
          :value="formatUsd(result.cost.cost_per_task, 5)"
          tone="purple"
          :hint="`总成本 ${formatUsd(result.cost.cost_usd, 4)}`"
        />
        <MetricCard
          label="Tokens"
          :value="formatTokens(result.cost.tokens)"
          tone="accent"
          :hint="`${formatNumber(result.cost.tokens)} tokens`"
        />
      </section>

      <div class="chart-grid">
        <section class="panel">
          <div class="panel-head">
            <span class="panel-title">通过率</span>
            <span class="panel-sub">纯 SVG 环形图</span>
          </div>
          <div class="ring-wrap">
            <div class="ring-box">
              <svg viewBox="0 0 140 140" class="ring" role="img" aria-label="pass rate 环形图">
                <circle cx="70" cy="70" :r="radius" class="ring-track" />
                <circle
                  cx="70"
                  cy="70"
                  :r="radius"
                  class="ring-value"
                  :class="ringClass"
                  :stroke-dasharray="ringDash"
                  transform="rotate(-90 70 70)"
                />
              </svg>
              <div class="ring-label">
                <strong class="num">{{ formatPercent(result.pass_rate) }}</strong>
                <span>pass_rate</span>
              </div>
            </div>
            <div class="ring-legend">
              <div class="ring-stat">
                <span>通过</span>
                <strong class="num tone-good">{{ result.passed }}</strong>
              </div>
              <div class="ring-stat">
                <span>失败</span>
                <strong class="num tone-bad">{{ failedCount }}</strong>
              </div>
              <div class="ring-stat">
                <span>用例</span>
                <strong class="num">{{ result.total }}</strong>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <span class="panel-title">延迟分布</span>
            <span class="panel-sub">p50 / p95 / p99</span>
          </div>
          <div class="latency-wrap">
            <div v-for="bar in latencyBars" :key="bar.label" class="latency-row">
              <span class="latency-label mono">{{ bar.label }}</span>
              <div class="latency-track">
                <div class="latency-fill" :class="bar.tone" :style="{ width: `${bar.width}%` }" />
              </div>
              <span class="latency-value num">{{ formatDuration(bar.value) }}</span>
            </div>
            <div class="latency-axis">
              <span>0</span>
              <span>{{ formatDuration(latencyMax / 2) }}</span>
              <span>{{ formatDuration(latencyMax) }}</span>
            </div>
            <p class="latency-note">
              条宽按 p99 归一化；单位毫秒。p95 / p99 明显高于 p50 时，优先排查慢工具与重试。
            </p>
          </div>
        </section>
      </div>

      <section class="panel">
        <div class="panel-head">
          <span class="panel-title">
            用例明细
            <span class="count">{{ cases.length }}</span>
          </span>
          <span class="panel-sub">score / 耗时 / 工具 / 失败原因</span>
        </div>

        <div v-if="cases.length === 0" class="panel-body">
          <div class="empty-state">
            <h3>本次运行没有用例</h3>
            <p>后端返回的 cases 为空，请检查套件配置。</p>
          </div>
        </div>

        <div v-else class="table-wrap">
          <table class="data-table case-table">
            <thead>
              <tr>
                <th style="width: 150px">Case ID</th>
                <th style="width: 88px">结果</th>
                <th style="width: 150px">Score</th>
                <th style="width: 92px">耗时</th>
                <th style="width: 84px">Tokens</th>
                <th style="width: 210px">工具</th>
                <th>失败原因</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in cases" :key="item.case_id">
                <td class="mono case-id">{{ item.case_id }}</td>
                <td>
                  <span class="badge" :class="item.passed ? 'tone-green' : 'tone-red'">
                    <span class="dot" />
                    {{ item.passed ? '通过' : '失败' }}
                  </span>
                </td>
                <td>
                  <div class="score-cell">
                    <div class="score-track">
                      <div
                        class="score-fill"
                        :class="{ bad: !item.passed }"
                        :style="{ width: scoreWidth(item.score) }"
                      />
                    </div>
                    <span class="num">{{ formatScore(item.score) }}</span>
                  </div>
                </td>
                <td class="mono time-cell">{{ formatDuration(item.ms) }}</td>
                <td class="mono time-cell">
                  {{ item.tokens === undefined ? '—' : formatNumber(item.tokens) }}
                </td>
                <td>
                  <div v-if="item.tools && item.tools.length" class="tool-tags">
                    <span v-for="tool in item.tools" :key="tool" class="tag">{{ tool }}</span>
                  </div>
                  <span v-else class="subtle">—</span>
                </td>
                <td>
                  <span v-if="item.failures && item.failures.length" class="failure-text">
                    {{ item.failures.join('；') }}
                  </span>
                  <span v-else class="subtle">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.eval-view {
  gap: 14px;
}

.suite-bar {
  display: flex;
  align-items: stretch;
  gap: 8px;
  flex-wrap: wrap;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: 11px;
  background: rgba(10, 16, 23, 0.5);
  min-height: 68px;
}

.suite-loading {
  display: flex;
  gap: 8px;
  width: 100%;
}

.suite-skeleton {
  width: 170px;
  height: 50px;
  border-radius: 8px;
}

.suite-empty {
  align-self: center;
  padding: 4px 10px;
  font-size: 11px;
  color: var(--text-3);
}

.suite-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
  min-width: 156px;
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-panel);
  color: var(--text-2);
  text-align: left;
  transition: background var(--t), border-color var(--t);
}

.suite-card:hover:not(:disabled) {
  background: var(--bg-panel-2);
  border-color: var(--border-strong);
}

.suite-card.active {
  border-color: rgba(77, 159, 255, 0.36);
  background: var(--accent-dim);
}

.suite-card:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.suite-name {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-1);
}

.suite-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.suite-desc {
  font-size: 9.5px;
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 150px;
}

.suite-check {
  position: absolute;
  top: 8px;
  right: 9px;
  color: var(--accent);
}

.suite-check svg {
  width: 11px;
  height: 11px;
}

.suite-hint {
  align-self: center;
  margin-left: auto;
  padding: 0 8px;
  font-size: 9.5px;
  color: var(--text-4);
}

.banner-error {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid rgba(240, 97, 90, 0.3);
  border-radius: 9px;
  background: var(--red-dim);
}

.error-mark {
  width: 19px;
  height: 19px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 50%;
  border: 1px solid rgba(240, 97, 90, 0.5);
  color: #ff928b;
  font-size: 10px;
  font-weight: 700;
}

.banner-error > div {
  flex: 1;
  min-width: 0;
}

.banner-error strong {
  display: block;
  font-size: 11px;
  color: #ffb3ae;
}

.banner-error p {
  margin-top: 2px;
  font-size: 10.5px;
  color: #d99a96;
  word-break: break-word;
}

.running-box {
  display: flex;
  align-items: center;
  gap: 12px;
}

.running-box .spinner {
  width: 19px;
  height: 19px;
}

.running-box strong {
  font-size: 12px;
  color: var(--text-1);
}

.running-box p {
  margin-top: 2px;
  font-size: 10.5px;
  color: var(--text-3);
}

.eval-skeleton {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
}

.metric-skeleton-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
}

.eval-skeleton p {
  font-size: 11px;
  color: var(--text-3);
}

.result-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.result-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.result-time {
  font-size: 9.5px;
  color: var(--text-4);
}

.result-pill {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--text-3);
  padding: 2px 8px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.02);
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 9px;
}

.chart-grid {
  display: grid;
  grid-template-columns: minmax(260px, 0.9fr) minmax(320px, 1.4fr);
  gap: 12px;
}

.ring-wrap {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 16px 18px;
}

.ring-box {
  position: relative;
  width: 150px;
  height: 150px;
  flex-shrink: 0;
}

.ring {
  width: 150px;
  height: 150px;
  display: block;
}

.ring-track {
  fill: none;
  stroke: #1c2a38;
  stroke-width: 10;
}

.ring-value {
  fill: none;
  stroke-width: 10;
  stroke-linecap: round;
  transition: stroke-dasharray 200ms ease;
}

.ring-value.is-good {
  stroke: var(--green);
  filter: drop-shadow(0 0 5px rgba(63, 206, 124, 0.35));
}

.ring-value.is-mid {
  stroke: var(--orange);
  filter: drop-shadow(0 0 5px rgba(240, 160, 60, 0.35));
}

.ring-value.is-bad {
  stroke: var(--red);
  filter: drop-shadow(0 0 5px rgba(240, 97, 90, 0.35));
}

.ring-label {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
}

.ring-label strong {
  font-size: 23px;
  font-weight: 600;
  line-height: 1.1;
}

.ring-label span {
  font-size: 8.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-4);
}

.ring-legend {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.ring-stat {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 10px;
  color: var(--text-3);
}

.ring-stat strong {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-1);
}

.tone-good {
  color: #7ae3aa !important;
}

.tone-bad {
  color: #ff928b !important;
}

.latency-wrap {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 18px;
}

.latency-row {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 60px;
  align-items: center;
  gap: 10px;
}

.latency-label {
  font-size: 10px;
  color: var(--text-3);
}

.latency-track {
  height: 14px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--border-soft);
  overflow: hidden;
}

.latency-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 200ms ease;
}

.latency-fill.p50 {
  background: linear-gradient(90deg, #2c9d63, var(--green));
}

.latency-fill.p95 {
  background: linear-gradient(90deg, #b87324, var(--orange));
}

.latency-fill.p99 {
  background: linear-gradient(90deg, #b33c36, var(--red));
}

.latency-value {
  font-size: 10px;
  color: var(--text-2);
  text-align: right;
}

.latency-axis {
  display: flex;
  justify-content: space-between;
  margin-left: 44px;
  margin-right: 70px;
  font-family: var(--font-mono);
  font-size: 8.5px;
  color: var(--text-4);
}

.latency-note {
  margin-top: 2px;
  font-size: 9.5px;
  color: var(--text-4);
  line-height: 1.6;
}

.case-table th,
.case-table td {
  padding-left: 12px;
  padding-right: 12px;
}

.case-id {
  font-size: 10.5px;
  color: var(--text-2);
}

.score-cell {
  display: flex;
  align-items: center;
  gap: 7px;
}

.score-track {
  flex: 1;
  height: 4px;
  border-radius: 2px;
  background: rgba(255, 255, 255, 0.05);
  overflow: hidden;
  min-width: 40px;
}

.score-fill {
  height: 100%;
  border-radius: 2px;
  background: var(--green);
}

.score-fill.bad {
  background: var(--red);
}

.score-cell span {
  width: 34px;
  text-align: right;
  font-size: 9.5px;
  color: var(--text-3);
}

.time-cell {
  font-size: 9.5px;
  color: var(--text-3);
}

.tool-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}

.failure-text {
  display: block;
  max-width: 360px;
  font-size: 10px;
  color: #e8a5a0;
  line-height: 1.55;
}

@media (max-width: 1300px) {
  .metric-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (max-width: 1024px) {
  .chart-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .ring-wrap {
    flex-direction: column;
  }

  .suite-hint {
    display: none;
  }
}
</style>
