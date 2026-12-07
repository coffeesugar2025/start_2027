<script setup lang="ts">
withDefaults(
  defineProps<{
    label: string
    value: string
    hint?: string
    tone?: 'default' | 'accent' | 'success' | 'warning' | 'danger' | 'purple'
    loading?: boolean
  }>(),
  {
    hint: '',
    tone: 'default',
    loading: false,
  },
)
</script>

<template>
  <article class="metric-card" :class="`tone-${tone}`">
    <header class="metric-head">
      <span class="metric-label">{{ label }}</span>
      <slot name="badge" />
    </header>
    <div v-if="loading" class="skeleton metric-skeleton" />
    <div v-else class="metric-value num">{{ value }}</div>
    <p v-if="hint" class="metric-hint">{{ hint }}</p>
    <slot />
  </article>
</template>

<style scoped>
.metric-card {
  position: relative;
  min-width: 0;
  border: 1px solid var(--border);
  border-radius: 11px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.012), transparent 70px),
    var(--bg-panel);
  padding: 13px 14px;
  overflow: hidden;
}

.metric-card::after {
  content: '';
  position: absolute;
  left: 14px;
  right: 14px;
  top: 0;
  height: 1px;
  background: transparent;
}

.metric-card.tone-accent::after {
  background: linear-gradient(90deg, var(--accent), transparent 70%);
}

.metric-card.tone-success::after {
  background: linear-gradient(90deg, var(--green), transparent 70%);
}

.metric-card.tone-warning::after {
  background: linear-gradient(90deg, var(--orange), transparent 70%);
}

.metric-card.tone-danger::after {
  background: linear-gradient(90deg, var(--red), transparent 70%);
}

.metric-card.tone-purple::after {
  background: linear-gradient(90deg, var(--purple), transparent 70%);
}

.metric-head {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 18px;
}

.metric-label {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.metric-value {
  margin-top: 7px;
  font-size: 22px;
  font-weight: 600;
  letter-spacing: -0.01em;
  line-height: 1.2;
  color: var(--text-1);
}

.tone-success .metric-value {
  color: #7ae3aa;
}

.tone-warning .metric-value {
  color: #ffc072;
}

.tone-danger .metric-value {
  color: #ff928b;
}

.tone-accent .metric-value {
  color: #9ccaff;
}

.tone-purple .metric-value {
  color: #c9adfa;
}

.metric-hint {
  margin-top: 4px;
  font-size: 10px;
  color: var(--text-3);
  line-height: 1.5;
}

.metric-skeleton {
  margin-top: 12px;
  width: 70%;
  height: 20px;
}
</style>
