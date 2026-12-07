<script setup lang="ts">
import { computed } from 'vue'
import { parseMarkdown } from '../utils/markdown'
import { formatClock } from '../utils/format'
import InlineText from './InlineText.vue'

const props = defineProps<{
  role: 'user' | 'assistant'
  content: string
  at?: string
  streaming?: boolean
}>()

const blocks = computed(() => parseMarkdown(props.content))
const isAssistant = computed(() => props.role === 'assistant')
const timeText = computed(() => formatClock(props.at))
</script>

<template>
  <article class="message" :class="role">
    <div class="avatar" aria-hidden="true">{{ isAssistant ? 'A' : '我' }}</div>
    <div class="message-main">
      <header class="message-head">
        <span class="who">{{ isAssistant ? 'Agent' : '你' }}</span>
        <span class="time num">{{ timeText }}</span>
        <span v-if="streaming" class="live">
          <span class="dot live" />
          流式输出
        </span>
      </header>

      <div class="bubble">
        <template v-if="isAssistant">
          <template v-for="(block, index) in blocks" :key="index">
            <div v-if="block.type === 'code'" class="md-code">
              <div class="md-code-head">
                <span>{{ block.lang || 'code' }}</span>
              </div>
              <pre><code>{{ block.text }}</code></pre>
            </div>
            <template v-else-if="block.type === 'h'">
              <h4 class="md-h" :class="`md-h-${block.level}`">
                <InlineText :tokens="block.inlines" />
              </h4>
            </template>
            <template v-else-if="block.type === 'ul'">
              <ul class="md-list">
                <li v-for="(item, i) in block.items" :key="i">
                  <InlineText :tokens="item" />
                </li>
              </ul>
            </template>
            <template v-else-if="block.type === 'ol'">
              <ol class="md-list">
                <li v-for="(item, i) in block.items" :key="i">
                  <InlineText :tokens="item" />
                </li>
              </ol>
            </template>
            <blockquote v-else-if="block.type === 'quote'" class="md-quote">
              <InlineText :tokens="block.inlines" />
            </blockquote>
            <hr v-else-if="block.type === 'hr'" class="md-hr" />
            <p v-else class="md-p">
              <InlineText :tokens="block.inlines" />
            </p>
          </template>
          <span v-if="streaming" class="cursor" aria-label="生成中" />
          <p v-if="!content && streaming" class="md-p thinking">正在组织回答…</p>
        </template>
        <div v-else class="user-text">{{ content }}</div>
      </div>
    </div>
  </article>
</template>

<style scoped>
.message {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  animation: fade-up 200ms ease both;
}

.message.user {
  flex-direction: row-reverse;
}

.avatar {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  margin-top: 2px;
  border-radius: 8px;
  border: 1px solid var(--border-strong);
  background: var(--bg-panel-2);
  color: var(--text-2);
  font-size: 11px;
  font-weight: 600;
}

.message.assistant .avatar {
  border-color: #2f5580;
  background: linear-gradient(150deg, #1d446d, #122334);
  color: #b7dcff;
}

.message.user .avatar {
  border-color: #31475f;
  background: #182433;
  color: var(--text-2);
}

.message-main {
  min-width: 0;
  max-width: min(820px, 88%);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.message.user .message-main {
  align-items: flex-end;
  max-width: min(640px, 82%);
}

.message-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 10.5px;
  color: var(--text-3);
  padding: 0 2px;
}

.who {
  font-weight: 600;
  color: var(--text-2);
}

.message.user .who {
  color: #9db8d4;
}

.time {
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--text-4);
}

.live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--green);
}

.live .dot {
  width: 5px;
  height: 5px;
}

.bubble {
  position: relative;
  padding: 11px 14px;
  border-radius: 11px;
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-1);
  font-size: 13px;
  line-height: 1.75;
  overflow-wrap: anywhere;
}

.message.assistant .bubble {
  border-top-left-radius: 3px;
  box-shadow: var(--shadow-1);
}

.message.user .bubble {
  border-top-right-radius: 3px;
  border-color: rgba(77, 159, 255, 0.25);
  background: linear-gradient(180deg, rgba(58, 122, 196, 0.2), rgba(36, 74, 120, 0.16));
  color: #e9f3ff;
}

.user-text {
  white-space: pre-wrap;
  word-break: break-word;
}

.md-p {
  white-space: pre-wrap;
  margin: 0 0 8px;
}

.md-p:last-child {
  margin-bottom: 0;
}

.md-p.thinking {
  color: var(--text-3);
  font-style: normal;
}

.md-h {
  margin: 10px 0 6px;
  font-weight: 600;
  color: #dbe9fa;
  line-height: 1.45;
}

.md-h:first-child {
  margin-top: 0;
}

.md-h-1 {
  font-size: 15px;
}

.md-h-2 {
  font-size: 14px;
}

.md-h-3,
.md-h-4 {
  font-size: 13px;
}

.md-list {
  margin: 4px 0 8px;
  padding-left: 19px;
}

.md-list li {
  margin: 2px 0;
}

.md-list li::marker {
  color: var(--text-3);
}

.md-quote {
  margin: 8px 0;
  padding: 6px 10px;
  border-left: 2px solid #35577a;
  background: rgba(77, 159, 255, 0.05);
  border-radius: 0 6px 6px 0;
  color: var(--text-2);
}

.md-hr {
  margin: 12px 0;
  border: none;
  border-top: 1px solid var(--border);
}

.md-code {
  margin: 8px 0 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: #070c12;
  overflow: hidden;
}

.md-code-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 10px;
  border-bottom: 1px solid var(--border-soft);
  background: rgba(255, 255, 255, 0.015);
  font-family: var(--font-mono);
  font-size: 9.5px;
  letter-spacing: 0.06em;
  color: var(--text-4);
  text-transform: uppercase;
}

.md-code pre {
  margin: 0;
  padding: 10px 12px;
  overflow-x: auto;
  font-size: 11.5px;
  line-height: 1.7;
  color: #c7dcf3;
}

.md-code code {
  font-family: var(--font-mono);
}

.cursor {
  display: inline-block;
  width: 6px;
  height: 14px;
  margin-left: 2px;
  vertical-align: -2px;
  background: var(--accent);
  border-radius: 1px;
  animation: blink 1s steps(1) infinite;
}
</style>
