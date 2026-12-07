<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { request } from '../api/client'
import type { KbDoc, KbSearchResponse, KbStats } from '../api/types'
import MetricCard from '../components/MetricCard.vue'
import { useSessionStore } from '../stores/session'
import { errorText } from '../utils/error'
import {
  formatDateTime,
  formatNumber,
  formatScore,
  highlightHtml,
} from '../utils/format'

const session = useSessionStore()

const query = ref('')
const k = ref(4)
const searching = ref(false)
const searchError = ref('')
const searchResult = ref<KbSearchResponse | null>(null)
const hasSearched = ref(false)

const docs = ref<KbDoc[]>([])
const docsLoading = ref(false)
const docsError = ref('')

const stats = ref<KbStats | null>(null)
const statsLoading = ref(false)
const statsError = ref('')

const suggestions = ['退款审批', 'SLO 超时', 'MySQL 连接数', 'CrashLoopBackOff'] as const

const hits = computed(() => searchResult.value?.results ?? [])

async function search(): Promise<void> {
  const text = query.value.trim()
  if (!text) {
    searchResult.value = null
    hasSearched.value = false
    searchError.value = ''
    return
  }
  searching.value = true
  searchError.value = ''
  hasSearched.value = true
  const epoch = session.dataEpoch
  try {
    const data = await request<KbSearchResponse>(
      `/api/kb/search?q=${encodeURIComponent(text)}&k=${k.value}`,
      { userId: session.userId, timeoutMs: 15_000 },
    )
    if (epoch !== session.dataEpoch) return
    searchResult.value = data
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    searchResult.value = null
    searchError.value = errorText(error, '知识库检索失败')
  } finally {
    if (epoch === session.dataEpoch) searching.value = false
  }
}

function applySuggestion(text: string): void {
  query.value = text
  void search()
}

function highlighted(snippet: string): string {
  return highlightHtml(snippet, searchResult.value?.query || query.value)
}

async function loadDocs(): Promise<void> {
  docsLoading.value = true
  docsError.value = ''
  const epoch = session.dataEpoch
  try {
    const data = await request<KbDoc[]>('/api/kb/docs', {
      userId: session.userId,
      timeoutMs: 15_000,
    })
    if (epoch !== session.dataEpoch) return
    docs.value = Array.isArray(data) ? data : []
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    docsError.value = errorText(error, '文档列表加载失败')
  } finally {
    if (epoch === session.dataEpoch) docsLoading.value = false
  }
}

async function loadStats(): Promise<void> {
  statsLoading.value = true
  statsError.value = ''
  const epoch = session.dataEpoch
  try {
    const data = await request<KbStats>('/api/kb/stats', {
      userId: session.userId,
      timeoutMs: 15_000,
    })
    if (epoch !== session.dataEpoch) return
    stats.value = data
  } catch (error) {
    if (epoch !== session.dataEpoch) return
    statsError.value = errorText(error, '知识库统计加载失败')
  } finally {
    if (epoch === session.dataEpoch) statsLoading.value = false
  }
}

async function loadMeta(): Promise<void> {
  await Promise.all([loadDocs(), loadStats()])
}

watch(
  () => session.dataEpoch,
  () => {
    void loadMeta()
    if (hasSearched.value) void search()
  },
)

onMounted(() => {
  void loadMeta()
})
</script>

<template>
  <div class="page kb-view">
    <div class="page-header">
      <div class="page-heading">
        <h2>知识库</h2>
        <p>
          SOP / Runbook 文档的混合检索：结果片段会高亮命中词；文档表的 ACL 字段体现当前身份可见范围。
        </p>
      </div>
      <div class="page-header-actions">
        <span v-if="stats" class="subtle mono built-at">
          built_at {{ formatDateTime(stats.built_at) }}
        </span>
        <button type="button" class="btn" :disabled="docsLoading || statsLoading" @click="loadMeta">
          <span v-if="docsLoading || statsLoading" class="spinner" />
          刷新
        </button>
      </div>
    </div>

    <section class="kb-stats">
      <div v-if="statsError" class="stats-error">
        <span>{{ statsError }}</span>
        <button type="button" class="btn btn-sm" @click="loadStats">重试</button>
      </div>
      <template v-else>
        <MetricCard
          label="Documents"
          :value="statsLoading ? '—' : formatNumber(stats?.docs ?? 0)"
          tone="accent"
          hint="已索引文档数"
          :loading="statsLoading"
        />
        <MetricCard
          label="Chunks"
          :value="statsLoading ? '—' : formatNumber(stats?.chunks ?? 0)"
          tone="purple"
          hint="切片总数"
          :loading="statsLoading"
        />
        <MetricCard
          label="Avg Chunk Chars"
          :value="statsLoading ? '—' : formatNumber(stats?.avg_chunk_chars ?? 0)"
          tone="success"
          hint="平均切片字符数"
          :loading="statsLoading"
        />
      </template>
    </section>

    <section class="panel">
      <div class="panel-head">
        <span class="panel-title">检索</span>
        <span class="panel-sub">GET /api/kb/search</span>
        <div class="panel-actions">
          <label class="k-label" for="kb-k">Top K</label>
          <select id="kb-k" v-model.number="k" class="select k-select" :disabled="searching">
            <option :value="2">2</option>
            <option :value="3">3</option>
            <option :value="4">4</option>
            <option :value="6">6</option>
            <option :value="8">8</option>
          </select>
        </div>
      </div>

      <div class="search-wrap">
        <div class="search-bar" :class="{ active: searching }">
          <svg class="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <circle cx="11" cy="11" r="7" />
            <path d="m16.5 16.5 4 4" stroke-linecap="round" />
          </svg>
          <input
            v-model="query"
            class="search-input"
            type="search"
            placeholder="搜索退款审批、SLO、MySQL 连接数、CrashLoopBackOff…"
            aria-label="知识库搜索关键词"
            @keydown.enter="search"
          />
          <button
            type="button"
            class="btn btn-primary search-btn"
            :disabled="searching || !query.trim()"
            @click="search"
          >
            <span v-if="searching" class="spinner light" />
            {{ searching ? '检索中' : '搜索' }}
          </button>
        </div>

        <div class="suggestions">
          <span class="suggest-label">示例</span>
          <button
            v-for="item in suggestions"
            :key="item"
            type="button"
            class="suggest-chip"
            @click="applySuggestion(item)"
          >
            {{ item }}
          </button>
        </div>
      </div>

      <div v-if="searchError" class="panel-body search-body">
        <div class="error-state compact">
          <div class="empty-icon">!</div>
          <h3>检索失败</h3>
          <p>{{ searchError }}</p>
          <button type="button" class="btn btn-sm" @click="search">重试</button>
        </div>
      </div>

      <div v-else-if="searching" class="search-results">
        <div v-for="n in 3" :key="n" class="search-skeleton">
          <div class="skeleton" style="width: 28%; height: 11px" />
          <div class="skeleton" style="width: 62%; height: 13px" />
          <div class="skeleton" style="width: 92%; height: 10px" />
        </div>
      </div>

      <div v-else-if="!hasSearched" class="search-hint">
        <p>输入关键词后回车检索。结果片段会高亮命中词，并显示文档版本与相关度分数。</p>
      </div>

      <div v-else-if="hits.length === 0" class="panel-body">
        <div class="empty-state compact">
          <div class="empty-icon">∅</div>
          <h3>没有命中片段</h3>
          <p>
            <span class="mono">{{ searchResult?.query || query }}</span>
            没有检索结果，可尝试更短的关键词，或确认文档 ACL 对当前身份可见。
          </p>
        </div>
      </div>

      <div v-else class="search-results">
        <div class="results-head">
          <span>
            命中 <strong class="num">{{ hits.length }}</strong> 条
          </span>
          <span class="mono">query: {{ searchResult?.query || query }}</span>
        </div>
        <article
          v-for="(hit, index) in hits"
          :key="`${hit.doc_id}-${index}`"
          class="hit-card"
        >
          <header class="hit-head">
            <span class="hit-title">{{ hit.title }}</span>
            <span class="badge tone-gray">{{ hit.doc_id }}</span>
            <span class="badge tone-blue">v{{ hit.version }}</span>
            <span class="hit-score num">{{ formatScore(hit.score) }}</span>
          </header>
          <p class="hit-snippet" v-html="highlighted(hit.snippet)" />
          <footer class="hit-foot">
            <span class="mono">{{ hit.doc_id }}</span>
            <span class="subtle">score {{ formatScore(hit.score) }}</span>
          </footer>
        </article>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <span class="panel-title">
          文档
          <span class="count">{{ docsLoading ? '…' : docs.length }}</span>
        </span>
        <span class="panel-sub">GET /api/kb/docs · ACL / 版本 / 字符数</span>
      </div>

      <div v-if="docsError" class="panel-body">
        <div class="error-state">
          <div class="empty-icon">!</div>
          <h3>文档列表加载失败</h3>
          <p>{{ docsError }}</p>
          <button type="button" class="btn btn-sm" @click="loadDocs">重试</button>
        </div>
      </div>

      <div v-else-if="docsLoading" class="doc-skeleton">
        <div v-for="n in 5" :key="n" class="skeleton-row">
          <div class="skeleton" style="width: 110px" />
          <div class="skeleton" style="flex: 1" />
          <div class="skeleton" style="width: 70px" />
        </div>
      </div>

      <div v-else-if="docs.length === 0" class="panel-body">
        <div class="empty-state">
          <div class="empty-icon">—</div>
          <h3>暂无文档</h3>
          <p>后端未返回知识库文档，请确认 /api/kb/docs 已实现且当前身份有读权限。</p>
        </div>
      </div>

      <div v-else class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th style="width: 160px">Doc ID</th>
              <th>标题</th>
              <th style="width: 72px">版本</th>
              <th style="width: 120px">Owner</th>
              <th style="width: 100px">Scope</th>
              <th style="width: 230px">ACL</th>
              <th style="width: 80px">Chars</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="doc in docs" :key="doc.doc_id">
              <td class="mono doc-id">{{ doc.doc_id }}</td>
              <td class="cell-main">{{ doc.title }}</td>
              <td><span class="badge tone-gray">v{{ doc.version }}</span></td>
              <td class="owner-cell">{{ doc.owner || '—' }}</td>
              <td><span class="tag">{{ doc.scope || '—' }}</span></td>
              <td>
                <div v-if="doc.acl && doc.acl.length" class="acl-tags">
                  <span v-for="role in doc.acl" :key="role" class="tag">{{ role }}</span>
                </div>
                <span v-else class="subtle">—</span>
              </td>
              <td class="mono char-cell">{{ formatNumber(doc.chars) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.kb-view {
  gap: 14px;
}

.built-at {
  font-size: 9.5px;
}

.kb-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.stats-error {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid rgba(240, 97, 90, 0.3);
  border-radius: 9px;
  background: var(--red-dim);
  color: #e5a5a0;
  font-size: 11px;
}

.stats-error span {
  flex: 1;
  min-width: 0;
}

.stats-error .btn {
  flex-shrink: 0;
}

.k-label {
  font-size: 9.5px;
  color: var(--text-4);
  letter-spacing: 0.06em;
}

.k-select {
  width: 62px;
  height: 27px;
  font-size: 11px;
  padding: 0 20px 0 9px;
  background-position: calc(100% - 12px) 11px, calc(100% - 7px) 11px;
}

.search-wrap {
  padding: 13px 16px 11px;
}

.search-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--border-strong);
  border-radius: 9px;
  background: var(--bg-input);
  padding: 4px 4px 4px 11px;
  transition: border-color var(--t), box-shadow var(--t);
}

.search-bar:focus-within,
.search-bar.active {
  border-color: #3f7fc4;
  box-shadow: 0 0 0 3px rgba(77, 159, 255, 0.1);
}

.search-icon {
  width: 15px;
  height: 15px;
  color: var(--text-4);
  flex-shrink: 0;
}

.search-input {
  flex: 1;
  min-width: 0;
  height: 30px;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text-1);
  font-size: 12.5px;
}

.search-input::placeholder {
  color: var(--text-4);
}

.search-btn {
  height: 30px;
  flex-shrink: 0;
}

.suggestions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 8px;
}

.suggest-label {
  font-size: 9.5px;
  color: var(--text-4);
  letter-spacing: 0.06em;
  margin-right: 1px;
}

.suggest-chip {
  height: 21px;
  padding: 0 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-3);
  font-size: 9.5px;
  transition: background var(--t), color var(--t), border-color var(--t);
}

.suggest-chip:hover {
  background: var(--accent-dim);
  border-color: rgba(77, 159, 255, 0.3);
  color: #a9d2ff;
}

.search-body {
  border-top: 1px solid var(--border-soft);
}

.error-state.compact,
.empty-state.compact {
  padding: 24px 20px;
}

.search-hint {
  padding: 4px 16px 16px;
  border-top: 1px solid var(--border-soft);
}

.search-hint p {
  padding-top: 11px;
  font-size: 10.5px;
  color: var(--text-4);
}

.search-results {
  border-top: 1px solid var(--border-soft);
  padding: 11px 16px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.results-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 10px;
  color: var(--text-3);
}

.results-head strong {
  color: var(--text-1);
}

.results-head .mono {
  color: var(--text-4);
  font-size: 9px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hit-card {
  border: 1px solid var(--border);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.012);
  padding: 10px 12px;
  transition: border-color var(--t), background var(--t);
}

.hit-card:hover {
  border-color: var(--border-strong);
  background: rgba(255, 255, 255, 0.022);
}

.hit-head {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}

.hit-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-1);
  margin-right: auto;
}

.hit-head .badge {
  height: 18px;
  font-size: 9px;
  padding: 0 5px;
}

.hit-score {
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--accent);
  padding-left: 4px;
}

.hit-snippet {
  font-size: 11px;
  line-height: 1.75;
  color: var(--text-2);
  word-break: break-word;
}

.hit-snippet :deep(mark.hl) {
  background: rgba(240, 196, 60, 0.18);
  color: #ffe08a;
  border-radius: 3px;
  padding: 0 2px;
}

.hit-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 7px;
  padding-top: 6px;
  border-top: 1px solid var(--border-soft);
  font-size: 9px;
  color: var(--text-4);
}

.search-skeleton {
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.doc-skeleton {
  padding: 4px 14px 12px;
}

.doc-id {
  font-size: 10.5px;
  color: #b9d3ee;
  white-space: nowrap;
}

.owner-cell {
  font-size: 10.5px;
  color: var(--text-2);
}

.acl-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}

.char-cell {
  font-size: 10px;
  color: var(--text-3);
}

@media (max-width: 900px) {
  .kb-stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .kb-stats {
    grid-template-columns: 1fr;
  }

  .search-wrap {
    padding: 10px;
  }

  .search-results {
    padding: 10px;
  }

  .search-input {
    font-size: 11.5px;
  }

  .search-bar {
    flex-wrap: wrap;
  }

  .search-input {
    flex-basis: calc(100% - 30px);
  }

  .search-btn {
    width: 100%;
  }
}
</style>
