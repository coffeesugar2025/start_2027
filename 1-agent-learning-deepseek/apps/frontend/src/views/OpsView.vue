<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { request } from '../api/client'
import type { OpsAlert, OpsAlertsResponse, OpsService } from '../api/types'
import { useSessionStore } from '../stores/session'
import { errorText } from '../utils/error'
import { formatAvailability, formatDateTime, formatNumber } from '../utils/format'

const session = useSessionStore()
const router = useRouter()

const alerts = ref<OpsAlert[]>([])
const alertsLoading = ref(false)
const alertsError = ref('')
const services = ref<OpsService[]>([])
const servicesLoading = ref(false)
const servicesError = ref('')
const lastLoadedAt = ref<number | null>(null)

const SEVERITY_WEIGHT: Record<string, number> = { P0: 0, P1: 1, P2: 2 }

const sortedAlerts = computed(() =>
  alerts.value.slice().sort((a, b) => {
    const weightA = SEVERITY_WEIGHT[(a.severity || '').toUpperCase()] ?? 9
    const weightB = SEVERITY_WEIGHT[(b.severity || '').toUpperCase()] ?? 9
    if (weightA !== weightB) return weightA - weightB
    return new Date(b.fired_at).getTime() - new Date(a.fired_at).getTime()
  }),
)

const counts = computed(() => {
  const result = { total: alerts.value.length, P0: 0, P1: 0, P2: 0, firing: 0 }
  for (const alert of alerts.value) {
    const severity = (alert.severity || '').toUpperCase()
    if (severity === 'P0') result.P0 += 1
    else if (severity === 'P1') result.P1 += 1
    else if (severity === 'P2') result.P2 += 1
    if ((alert.status || '').toUpperCase() === 'FIRING') result.firing += 1
  }
  return result
})

const healthyServices = computed(
  () =>
    services.value.filter((service) =>
      ['HEALTHY', 'UP', 'OK'].includes((service.status || '').toUpperCase()),
    ).length,
)

const hasServiceStatus = computed(() =>
  services.value.some((service) => Boolean(service.status)),
)

async function loadAlerts(): Promise<void> {
  alertsLoading.value = true
  alertsError.value = ''
  const epoch = session.dataEpoch
  try {
    const data = await request<OpsAlertsResponse>('/api/ops/alerts', {
      userId: session.userId,
      timeoutMs: 15_000,
    })
    if (epoch !== session.dataEpoch) return
    alerts.value = Array.isArray(data?.alerts) ? data.alerts : []
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    alertsError.value = errorText(error, '告警列表加载失败')
  } finally {
    if (epoch === session.dataEpoch) alertsLoading.value = false
  }
}

async function loadServices(): Promise<void> {
  servicesLoading.value = true
  servicesError.value = ''
  const epoch = session.dataEpoch
  try {
    const data = await request<OpsService[]>('/api/ops/services', {
      userId: session.userId,
      timeoutMs: 15_000,
    })
    if (epoch !== session.dataEpoch) return
    services.value = Array.isArray(data) ? data : []
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    servicesError.value = errorText(error, '服务列表加载失败')
  } finally {
    if (epoch === session.dataEpoch) servicesLoading.value = false
  }
}

async function loadAll(): Promise<void> {
  await Promise.all([loadAlerts(), loadServices()])
  lastLoadedAt.value = Date.now()
}

function severityTone(severity: string): string {
  switch ((severity || '').toUpperCase()) {
    case 'P0':
      return 'tone-red'
    case 'P1':
      return 'tone-orange'
    case 'P2':
      return 'tone-yellow'
    default:
      return 'tone-gray'
  }
}

function statusTone(status: string): string {
  switch ((status || '').toUpperCase()) {
    case 'FIRING':
    case 'OPEN':
      return 'tone-red'
    case 'RESOLVED':
    case 'CLOSED':
      return 'tone-green'
    case 'ACKED':
    case 'ACKNOWLEDGED':
      return 'tone-yellow'
    default:
      return 'tone-gray'
  }
}

function serviceTone(tier: string): string {
  switch ((tier || '').toUpperCase()) {
    case 'P0':
      return 'tone-red'
    case 'P1':
      return 'tone-orange'
    case 'P2':
      return 'tone-yellow'
    default:
      return 'tone-gray'
  }
}

function serviceStatusTone(status?: string): string {
  switch ((status || '').toUpperCase()) {
    case 'HEALTHY':
    case 'UP':
    case 'OK':
      return 'tone-green'
    case 'DEGRADED':
    case 'WARN':
      return 'tone-orange'
    case 'DOWN':
    case 'FAILED':
      return 'tone-red'
    default:
      return 'tone-gray'
  }
}

function metricSummary(alert: OpsAlert): string {
  if (!alert.metric || typeof alert.metric !== 'object') return alert.alert_id
  const entries = Object.entries(alert.metric)
    .slice(0, 3)
    .map(([key, value]) => `${key}=${value}`)
  return entries.length > 0 ? `${alert.alert_id} · ${entries.join(' · ')}` : alert.alert_id
}

function sloText(service: OpsService): string {
  const slo = service.slo
  if (!slo) return '—'
  if (typeof slo === 'string') return slo
  const parts: string[] = []
  if (typeof slo.availability === 'number') {
    parts.push(`可用性 ${formatAvailability(slo.availability)}`)
  }
  if (typeof slo.p99_latency_ms === 'number') {
    parts.push(`P99 ${formatNumber(slo.p99_latency_ms)}ms`)
  }
  return parts.length > 0 ? parts.join(' · ') : '—'
}

function dependencyCount(service: OpsService): number | null {
  return Array.isArray(service.dependencies) ? service.dependencies.length : null
}

function analyze(alert: OpsAlert): void {
  const prompt = `请分析告警 ${alert.alert_id}（服务 ${alert.service}）：${alert.title}。先给出可能根因与只读排查步骤，并说明处理动作是否需要审批。`
  void router.push({ name: 'chat', query: { scenario: 'ops', prompt } })
}

watch(
  () => session.dataEpoch,
  () => {
    void loadAll()
  },
)

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <div class="page ops-view">
    <div class="page-header">
      <div class="page-heading">
        <h2>生产告警</h2>
        <p>
          按 P0 → P2 排序展示活跃告警；点击“分析”会带着告警上下文跳到对话工作台（企业运维场景）。
        </p>
      </div>
      <div class="page-header-actions">
        <span v-if="lastLoadedAt" class="subtle mono last-loaded">
          最近刷新 {{ formatDateTime(new Date(lastLoadedAt).toISOString()) }}
        </span>
        <button
          type="button"
          class="btn"
          :disabled="alertsLoading || servicesLoading"
          @click="loadAll"
        >
          <span v-if="alertsLoading || servicesLoading" class="spinner" />
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path
              d="M20 11a8 8 0 1 0-2.3 6.2M20 5v6h-6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          刷新
        </button>
      </div>
    </div>

    <section class="ops-summary" aria-label="告警概况">
      <div class="summary-item">
        <span class="summary-label">活跃告警</span>
        <strong class="num">{{ alertsLoading || alertsError ? '—' : counts.total }}</strong>
        <span class="summary-hint">FIRING {{ counts.firing }}</span>
      </div>
      <div class="summary-item tone-red">
        <span class="summary-label">P0 紧急</span>
        <strong class="num">{{ alertsLoading || alertsError ? '—' : counts.P0 }}</strong>
        <span class="summary-hint">需立即处理</span>
      </div>
      <div class="summary-item tone-orange">
        <span class="summary-label">P1 高</span>
        <strong class="num">{{ alertsLoading || alertsError ? '—' : counts.P1 }}</strong>
        <span class="summary-hint">2 小时内响应</span>
      </div>
      <div class="summary-item tone-yellow">
        <span class="summary-label">P2 中</span>
        <strong class="num">{{ alertsLoading || alertsError ? '—' : counts.P2 }}</strong>
        <span class="summary-hint">按计划处理</span>
      </div>
      <div class="summary-item">
        <span class="summary-label">服务</span>
        <strong class="num">{{ servicesLoading || servicesError ? '—' : services.length }}</strong>
        <span class="summary-hint">
          {{ servicesError ? '—' : hasServiceStatus ? `${healthyServices} healthy` : '状态未上报' }}
        </span>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <span class="panel-title">
          告警列表
          <span class="count">{{ alertsLoading ? '…' : sortedAlerts.length }}</span>
        </span>
        <span class="panel-sub">GET /api/ops/alerts</span>
      </div>

      <div v-if="alertsError" class="panel-body">
        <div class="error-state">
          <div class="empty-icon">!</div>
          <h3>告警加载失败</h3>
          <p>{{ alertsError }}</p>
          <button type="button" class="btn btn-sm" @click="loadAlerts">重试</button>
        </div>
      </div>

      <div v-else-if="alertsLoading" class="alert-skeleton">
        <div v-for="n in 5" :key="n" class="skeleton-row">
          <div class="skeleton" style="width: 44px; height: 20px" />
          <div class="skeleton" style="flex: 1" />
          <div class="skeleton" style="width: 120px" />
        </div>
      </div>

      <div v-else-if="sortedAlerts.length === 0" class="panel-body">
        <div class="empty-state">
          <div class="empty-icon">✓</div>
          <h3>当前没有活跃告警</h3>
          <p>后端返回 0 条告警，可稍后刷新，或检查告警采集是否正常。</p>
        </div>
      </div>

      <div v-else class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th style="width: 72px">等级</th>
              <th style="width: 150px">服务</th>
              <th>告警标题</th>
              <th style="width: 100px">状态</th>
              <th style="width: 170px">触发时间</th>
              <th style="width: 86px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="alert in sortedAlerts" :key="alert.alert_id">
              <td>
                <span class="badge" :class="severityTone(alert.severity)">
                  {{ alert.severity || 'P?' }}
                </span>
              </td>
              <td>
                <span class="cell-main mono service-name">{{ alert.service }}</span>
              </td>
              <td>
                <span class="cell-main alert-title">{{ alert.title }}</span>
                <span class="cell-sub">{{ metricSummary(alert) }}</span>
              </td>
              <td>
                <span class="badge" :class="statusTone(alert.status)">
                  <span class="dot" />
                  {{ alert.status || 'UNKNOWN' }}
                </span>
              </td>
              <td class="mono time-cell">{{ formatDateTime(alert.fired_at) }}</td>
              <td>
                <button type="button" class="btn btn-sm analyze-btn" @click="analyze(alert)">
                  分析
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <span class="panel-title">
          服务拓扑
          <span class="count">{{ servicesLoading ? '…' : services.length }}</span>
        </span>
        <span class="panel-sub">GET /api/ops/services</span>
      </div>

      <div v-if="servicesError" class="panel-body">
        <div class="error-state">
          <div class="empty-icon">!</div>
          <h3>服务列表加载失败</h3>
          <p>{{ servicesError }}</p>
          <button type="button" class="btn btn-sm" @click="loadServices">重试</button>
        </div>
      </div>

      <div v-else-if="servicesLoading" class="panel-body service-grid">
        <div v-for="n in 4" :key="n" class="skeleton service-skeleton" />
      </div>

      <div v-else-if="services.length === 0" class="panel-body">
        <div class="empty-state">
          <div class="empty-icon">—</div>
          <h3>暂无服务数据</h3>
          <p>后端未返回服务清单，请确认 /api/ops/services 已实现。</p>
        </div>
      </div>

      <div v-else class="panel-body service-grid">
        <article v-for="service in services" :key="service.name" class="service-card">
          <header class="service-head">
            <span class="service-name mono">{{ service.name }}</span>
            <span class="badge" :class="serviceTone(service.tier)">{{ service.tier || '—' }}</span>
            <span class="badge" :class="serviceStatusTone(service.status)">
              <span class="dot" />
              {{ service.status || '未上报' }}
            </span>
          </header>
          <div class="service-kv">
            <span>Owner</span>
            <strong>{{ service.owner || '—' }}</strong>
          </div>
          <div class="service-kv">
            <span>SLO</span>
            <strong class="mono">{{ sloText(service) }}</strong>
          </div>
          <div class="service-kv">
            <span>依赖</span>
            <strong class="mono">
              <template v-if="dependencyCount(service) !== null">
                {{ dependencyCount(service) }} 个
              </template>
              <template v-else>—</template>
            </strong>
          </div>
          <footer class="service-foot">
            <span class="mono">{{ service.language || 'runtime n/a' }}</span>
            <span v-if="dependencyCount(service) === null" class="subtle">
              接口未返回 dependencies
            </span>
          </footer>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.ops-view {
  gap: 14px;
}

.last-loaded {
  font-size: 9.5px;
}

.ops-summary {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}

.summary-item {
  position: relative;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--bg-panel);
  padding: 10px 13px;
  overflow: hidden;
}

.summary-item::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--border-strong);
}

.summary-item.tone-red::before {
  background: var(--red);
}

.summary-item.tone-orange::before {
  background: var(--orange);
}

.summary-item.tone-yellow::before {
  background: var(--yellow);
}

.summary-label {
  display: block;
  font-size: 9.5px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-3);
}

.summary-item strong {
  display: block;
  margin-top: 3px;
  font-size: 21px;
  font-weight: 600;
  line-height: 1.2;
}

.summary-item.tone-red strong {
  color: #ff928b;
}

.summary-item.tone-orange strong {
  color: #ffc072;
}

.summary-item.tone-yellow strong {
  color: #ecd470;
}

.summary-hint {
  display: block;
  margin-top: 2px;
  font-size: 9.5px;
  color: var(--text-4);
}

.alert-skeleton {
  padding: 4px 14px 12px;
}

.alert-title {
  display: block;
  line-height: 1.45;
}

.service-name {
  font-size: 11.5px;
  color: #b9d3ee;
  word-break: break-all;
}

.time-cell {
  font-size: 10.5px;
  color: var(--text-3);
  white-space: nowrap;
}

.analyze-btn {
  height: 25px;
  padding: 0 10px;
  color: #9ccaff;
  border-color: rgba(77, 159, 255, 0.28);
  background: var(--accent-dim);
}

.analyze-btn:hover {
  background: rgba(77, 159, 255, 0.2);
  border-color: rgba(77, 159, 255, 0.45);
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 10px;
}

.service-card {
  border: 1px solid var(--border);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.014);
  padding: 11px 12px;
  transition: border-color var(--t), background var(--t);
}

.service-card:hover {
  border-color: var(--border-strong);
  background: rgba(255, 255, 255, 0.024);
}

.service-head {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  padding-bottom: 9px;
  margin-bottom: 8px;
  border-bottom: 1px solid var(--border-soft);
}

.service-name {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-1);
  margin-right: auto;
}

.service-head .badge {
  height: 18px;
  font-size: 9px;
  padding: 0 5px;
}

.service-kv {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 10px;
  line-height: 2;
}

.service-kv span {
  color: var(--text-4);
  width: 46px;
  flex-shrink: 0;
}

.service-kv strong {
  font-weight: 500;
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.service-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 7px;
  padding-top: 7px;
  border-top: 1px solid var(--border-soft);
  font-size: 9px;
  color: var(--text-4);
}

.service-skeleton {
  height: 158px;
  border-radius: 9px;
}

@media (max-width: 1100px) {
  .ops-summary {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .ops-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .service-grid {
    grid-template-columns: 1fr;
  }
}
</style>
