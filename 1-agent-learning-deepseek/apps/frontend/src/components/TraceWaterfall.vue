<script setup lang="ts">
import { computed } from 'vue'
import type { TraceSpan } from '../api/types'
import { formatDuration } from '../utils/format'

const props = defineProps<{
  spans: TraceSpan[]
  selectedId?: string
}>()

const emit = defineEmits<{ select: [id: string] }>()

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

const ordered = computed(() =>
  props.spans
    .slice()
    .sort((a, b) => a.start_ms - b.start_ms || b.duration_ms - a.duration_ms),
)

const bounds = computed(() => {
  if (props.spans.length === 0) return { min: 0, total: 1 }
  const min = Math.min(...props.spans.map((span) => span.start_ms))
  const max = Math.max(...props.spans.map((span) => span.start_ms + Math.max(0, span.duration_ms)))
  return { min, total: Math.max(max - min, 1) }
})

const kindLegend = computed(() => {
  const seen = new Set<string>()
  const result: Array<{ kind: string; color: string }> = []
  for (const span of props.spans) {
    const key = (span.kind || 'unknown').toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    result.push({ kind: span.kind || 'unknown', color: colorOf(span) })
    if (result.length >= 7) break
  }
  return result
})

const ticks = [0, 0.25, 0.5, 0.75, 1]

function colorOf(span: TraceSpan): string {
  if (span.error) return '#f0615a'
  return KIND_COLORS[(span.kind || '').toLowerCase()] ?? '#4d9fff'
}

function barStyle(span: TraceSpan): Record<string, string> {
  const { min, total } = bounds.value
  const left = Math.min(100, Math.max(0, ((span.start_ms - min) / total) * 100))
  const rawWidth = (Math.max(span.duration_ms, 0) / total) * 100
  const width = Math.max(rawWidth, 0.6)
  return {
    left: `${left}%`,
    width: `${Math.min(width, 100 - left)}%`,
    background: `linear-gradient(180deg, ${colorOf(span)}, ${colorOf(span)}cc)`,
  }
}

function tickLabel(ratio: number): string {
  return formatDuration(bounds.value.total * ratio)
}

function tickStyle(ratio: number): Record<string, string> {
  return { left: `${ratio * 100}%` }
}
</script>

<template>
  <div v-if="spans.length > 0" class="waterfall">
    <div class="wf-head">
      <span class="wf-title">执行瀑布</span>
      <div class="chart-legend">
        <span v-for="item in kindLegend" :key="item.kind">
          <i class="legend-swatch" :style="{ color: item.color }" />
          {{ item.kind }}
        </span>
      </div>
      <span class="wf-total num">{{ formatDuration(bounds.total) }}</span>
    </div>

    <div class="wf-grid">
      <div class="wf-axis-label" />
      <div class="wf-axis">
        <span
          v-for="ratio in ticks"
          :key="ratio"
          class="wf-tick"
          :style="tickStyle(ratio)"
          :class="{ last: ratio === 1 }"
        >
          {{ tickLabel(ratio) }}
        </span>
      </div>

      <template v-for="span in ordered" :key="span.id">
        <div class="wf-name" :title="span.name">
          <span class="kind-dot" :style="{ background: colorOf(span) }" />
          <span class="wf-name-text">{{ span.name }}</span>
          <span class="wf-name-kind">{{ span.kind }}</span>
        </div>
        <button
          type="button"
          class="wf-track"
          :class="{ selected: span.id === selectedId }"
          :aria-label="`${span.name}，耗时 ${formatDuration(span.duration_ms)}`"
          @click="emit('select', span.id)"
        >
          <span
            class="wf-bar"
            :class="{ error: Boolean(span.error) }"
            :style="barStyle(span)"
            :title="`${span.name} · start ${span.start_ms}ms · ${formatDuration(span.duration_ms)}`"
          >
            <span v-if="span.id === selectedId" class="wf-bar-label num">
              {{ formatDuration(span.duration_ms) }}
            </span>
          </span>
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.waterfall {
  border: 1px solid var(--border);
  border-radius: 11px;
  background: var(--bg-panel);
  padding: 12px 14px 14px;
}

.wf-head {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.wf-title {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-3);
}

.wf-total {
  margin-left: auto;
  font-size: 10.5px;
  color: var(--text-3);
}

.wf-grid {
  display: grid;
  grid-template-columns: minmax(150px, 190px) minmax(0, 1fr);
  column-gap: 12px;
  align-items: center;
}

.wf-axis-label {
  height: 18px;
}

.wf-axis {
  position: relative;
  height: 18px;
  border-bottom: 1px solid var(--border-soft);
}

.wf-tick {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  font-family: var(--font-mono);
  font-size: 8.5px;
  color: var(--text-4);
  white-space: nowrap;
}

.wf-tick:first-child {
  transform: none;
}

.wf-tick.last {
  transform: translateX(-100%);
}

.wf-axis::after {
  content: '';
  position: absolute;
  inset: auto 0 0;
  height: 1px;
  background: linear-gradient(90deg, var(--border) 0 25%, transparent 25% 50%, var(--border) 50% 75%, transparent 75% 100%);
  opacity: 0.5;
}

.wf-name {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 25px;
  min-width: 0;
  padding-right: 4px;
  font-size: 10.5px;
  color: var(--text-2);
}

.kind-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  flex-shrink: 0;
}

.wf-name-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wf-name-kind {
  margin-left: auto;
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 8.5px;
  color: var(--text-4);
  border: 1px solid var(--border-soft);
  border-radius: 3px;
  padding: 0 3px;
  line-height: 1.4;
}

.wf-track {
  position: relative;
  height: 25px;
  width: 100%;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 5px;
  background: transparent;
  text-align: left;
  transition: background var(--t-fast);
}

.wf-track::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 5px;
  background-image: linear-gradient(90deg, rgba(255, 255, 255, 0.025) 1px, transparent 1px);
  background-size: 25% 100%;
  opacity: 0.6;
}

.wf-track:hover {
  background: rgba(255, 255, 255, 0.025);
}

.wf-track.selected {
  background: rgba(77, 159, 255, 0.07);
  border-color: rgba(77, 159, 255, 0.22);
}

.wf-bar {
  position: absolute;
  top: 7px;
  height: 9px;
  border-radius: 3px;
  min-width: 2px;
  box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.2) inset;
  transition: filter var(--t-fast);
}

.wf-track:hover .wf-bar {
  filter: brightness(1.18);
}

.wf-bar.error {
  box-shadow: 0 0 0 1px rgba(255, 120, 110, 0.5), 0 0 10px rgba(240, 97, 90, 0.25);
}

.wf-bar-label {
  position: absolute;
  top: -4px;
  left: calc(100% + 5px);
  font-size: 8px;
  color: var(--text-2);
  white-space: nowrap;
  pointer-events: none;
  text-shadow: 0 1px 2px #000;
}

@media (max-width: 700px) {
  .wf-grid {
    grid-template-columns: 110px minmax(0, 1fr);
  }

  .wf-name-kind {
    display: none;
  }

  .wf-head .chart-legend {
    display: none;
  }
}
</style>
