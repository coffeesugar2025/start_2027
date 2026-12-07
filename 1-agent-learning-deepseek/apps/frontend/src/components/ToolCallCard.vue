<script setup lang="ts">
import { computed } from 'vue'
import { formatDuration, prettyJson, truncate } from '../utils/format'

const props = withDefaults(
  defineProps<{
    name: string
    args?: Record<string, unknown> | null
    resultPreview?: string
    ms?: number | null
    ok?: boolean | null
  }>(),
  {
    args: null,
    resultPreview: '',
    ms: null,
    ok: null,
  },
)

const argsJson = computed(() => prettyJson(props.args ?? {}))
const preview = computed(() => truncate(props.resultPreview || '无结果预览', 150))
const statusLabel = computed(() =>
  props.ok === true ? '成功' : props.ok === false ? '失败' : '历史记录',
)
const toneClass = computed(() =>
  props.ok === true ? 'tone-green' : props.ok === false ? 'tone-red' : 'tone-gray',
)
</script>

<template>
  <details class="tool-card" :class="{ 'is-failed': ok === false, 'is-ok': ok === true }">
    <summary class="tool-summary">
      <span class="tool-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
          <path
            d="M14.7 5.4a4.3 4.3 0 0 0-5.8 5.8L4.2 15.9l3.9 3.9 4.7-4.7a4.3 4.3 0 0 0 5.8-5.8l-2.6 2.6-3.1-3.1Z"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </span>
      <span class="tool-name mono">{{ name }}</span>
      <span class="badge" :class="toneClass">{{ statusLabel }}</span>
      <span v-if="ms !== null && ms !== undefined" class="tool-ms num mono">
        {{ formatDuration(ms) }}
      </span>
      <span class="tool-preview">{{ preview }}</span>
      <svg class="chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
        <path d="m6 9 6 6 6-6" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </summary>

    <div class="tool-detail">
      <div class="tool-grid">
        <section class="tool-block">
          <h5>参数</h5>
          <pre>{{ argsJson }}</pre>
        </section>
        <section class="tool-block">
          <h5>结果预览</h5>
          <pre>{{ resultPreview || '（空）' }}</pre>
        </section>
      </div>
    </div>
  </details>
</template>

<style scoped>
.tool-card {
  border: 1px solid var(--border);
  border-left: 2px solid var(--border-strong);
  border-radius: 9px;
  background: rgba(13, 20, 28, 0.9);
  overflow: hidden;
  transition: border-color var(--t), background var(--t);
}

.tool-card.is-ok {
  border-left-color: rgba(63, 206, 124, 0.55);
}

.tool-card.is-failed {
  border-left-color: rgba(240, 97, 90, 0.7);
  background: rgba(35, 14, 14, 0.24);
}

.tool-card:hover {
  border-color: var(--border-strong);
}

.tool-summary {
  display: grid;
  grid-template-columns: 18px auto auto auto minmax(0, 1fr) 16px;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  cursor: pointer;
  list-style: none;
  user-select: none;
}

.tool-summary::-webkit-details-marker {
  display: none;
}

.tool-summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}

.tool-icon {
  color: var(--text-3);
  display: grid;
  place-items: center;
}

.tool-icon svg {
  width: 14px;
  height: 14px;
}

.is-ok .tool-icon {
  color: var(--green);
}

.is-failed .tool-icon {
  color: var(--red);
}

.tool-name {
  font-size: 11.5px;
  font-weight: 600;
  color: #b9d3ee;
  white-space: nowrap;
}

.tool-ms {
  font-size: 10px;
  color: var(--text-3);
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.035);
}

.tool-preview {
  min-width: 0;
  font-size: 11px;
  color: var(--text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chevron {
  width: 13px;
  height: 13px;
  color: var(--text-4);
  transition: transform var(--t);
}

.tool-card[open] .chevron {
  transform: rotate(180deg);
}

.tool-detail {
  border-top: 1px solid var(--border-soft);
  padding: 11px 12px 12px;
  animation: fade-up 150ms ease both;
}

.tool-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr);
  gap: 12px;
}

.tool-block h5 {
  margin: 0 0 5px;
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--text-4);
}

.tool-block pre {
  margin: 0;
  max-height: 220px;
  overflow: auto;
  padding: 8px 10px;
  border-radius: 6px;
  border: 1px solid var(--border-soft);
  background: #080d13;
  color: #b7cbe2;
  font-family: var(--font-mono);
  font-size: 10.5px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.is-failed .tool-preview {
  color: #e3a19d;
}

@media (max-width: 720px) {
  .tool-summary {
    grid-template-columns: 18px auto auto 16px;
  }

  .tool-preview {
    display: none;
  }

  .tool-ms {
    display: none;
  }

  .tool-grid {
    grid-template-columns: 1fr;
  }
}
</style>
