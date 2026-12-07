<script setup lang="ts">
import type { InlineToken } from '../utils/markdown'

defineProps<{ tokens: InlineToken[] }>()
</script>

<template>
  <template v-for="(token, index) in tokens" :key="index">
    <strong v-if="token.type === 'bold'">{{ token.text }}</strong>
    <code v-else-if="token.type === 'code'" class="inline-code">{{ token.text }}</code>
    <template v-else>{{ token.text }}</template>
  </template>
</template>

<style scoped>
.inline-code {
  padding: 1px 5px;
  border-radius: 4px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: #a9cdf5;
  font-family: var(--font-mono);
  font-size: 0.92em;
  white-space: break-spaces;
}
</style>
