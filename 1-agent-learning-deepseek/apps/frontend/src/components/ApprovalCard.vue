<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ApprovalRequest } from '../api/types'
import { prettyJson } from '../utils/format'

const props = withDefaults(
  defineProps<{
    approval: ApprovalRequest
    submitting?: boolean
    error?: string
  }>(),
  { submitting: false, error: '' },
)

const emit = defineEmits<{
  approve: []
  reject: []
  edit: [args: Record<string, unknown>]
}>()

const editing = ref(false)
const editedJson = ref(prettyJson(props.approval.args))
const jsonError = ref('')

const cannotApprove = computed(() => props.approval.can_approve === false)
const roleText = computed(() =>
  props.approval.approver_role === 'unknown' ? '待确认' : props.approval.approver_role,
)

const argsJson = computed(() => prettyJson(props.approval.args))

watch(
  () => props.approval.approval_id,
  () => {
    editing.value = false
    editedJson.value = prettyJson(props.approval.args)
    jsonError.value = ''
  },
)

function startEdit(): void {
  if (props.submitting) return
  editing.value = true
  editedJson.value = prettyJson(props.approval.args)
  jsonError.value = ''
}

function cancelEdit(): void {
  editing.value = false
  jsonError.value = ''
}

function submitEdit(): void {
  if (props.submitting) return
  let parsed: unknown
  try {
    parsed = JSON.parse(editedJson.value)
  } catch {
    jsonError.value = 'JSON 解析失败，请检查引号、逗号与括号是否配对。'
    return
  }
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    jsonError.value = '参数必须是 JSON 对象（{...}），不能是数组或基础类型。'
    return
  }
  jsonError.value = ''
  emit('edit', parsed as Record<string, unknown>)
}
</script>

<template>
  <section class="approval-card" :class="{ editing }" aria-live="polite">
    <header class="approval-head">
      <span class="shield" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
          <path
            d="M12 3 20 6v6c0 4.6-3.2 8-8 9-4.8-1-8-4.4-8-9V6Z"
            stroke-linejoin="round"
          />
          <path d="M12 8.2v4.2" stroke-linecap="round" />
          <path d="M12 15.7h.01" stroke-linecap="round" />
        </svg>
      </span>
      <div class="head-text">
        <h3>需要人工审批</h3>
        <p>Agent 已暂停执行，审批通过后将立即恢复并继续跑完本次 run。</p>
      </div>
      <span class="badge tone-yellow">
        <span class="dot live" />
        WAITING
      </span>
    </header>

    <div class="approval-body">
      <div class="meta-grid">
        <div class="meta-item">
          <span class="meta-label">工具</span>
          <code class="tool-pill">{{ approval.tool }}</code>
        </div>
        <div class="meta-item">
          <span class="meta-label">审批角色</span>
          <span class="badge tone-purple">{{ roleText }}</span>
        </div>
        <div class="meta-item">
          <span class="meta-label">审批单号</span>
          <span class="mono approval-id">{{ approval.approval_id }}</span>
        </div>
      </div>

      <div class="reason">
        <span class="meta-label">触发理由</span>
        <p>{{ approval.reason || '后端未提供理由' }}</p>
      </div>

      <p v-if="cannotApprove" class="perm-warning">
        当前身份没有 <span class="mono">approval:act</span> 权限，无法提交审批。
        请切换到对应审批角色（企业运维 U-2002 / 财务 U-3001）；切换后控制台会尝试自动恢复本会话。
      </p>

      <div v-if="!editing" class="args">
        <div class="args-head">
          <span class="meta-label">参数 JSON</span>
          <span class="args-hint">只读 · 如需调整请选择“编辑参数后批准”</span>
        </div>
        <pre>{{ argsJson }}</pre>
      </div>

      <div v-else class="editor">
        <div class="args-head">
          <span class="meta-label">编辑参数（JSON 对象）</span>
          <span class="args-hint">提交时将作为 edit 决策发送给审批接口</span>
        </div>
        <textarea
          v-model="editedJson"
          class="textarea editor-input"
          spellcheck="false"
          aria-label="编辑审批参数 JSON"
          @keydown.ctrl.enter.prevent="submitEdit"
        />
        <p v-if="jsonError" class="inline-error">{{ jsonError }}</p>
      </div>

      <p v-if="error" class="submit-error">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 7.5v5.5" stroke-linecap="round" />
          <path d="M12 16.5h.01" stroke-linecap="round" />
        </svg>
        {{ error }}
      </p>
    </div>

    <footer class="approval-foot">
      <template v-if="!editing">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="submitting || cannotApprove"
          @click="emit('approve')"
        >
          <span v-if="submitting" class="spinner light" />
          {{ submitting ? '提交中…' : '批准' }}
        </button>
        <button
          type="button"
          class="btn btn-danger"
          :disabled="submitting || cannotApprove"
          @click="emit('reject')"
        >
          拒绝
        </button>
        <button
          type="button"
          class="btn"
          :disabled="submitting || cannotApprove"
          @click="startEdit"
        >
          编辑参数后批准
        </button>
        <span class="foot-hint">批准将写入 ERP / 重启服务等真实动作，请确认参数。</span>
      </template>
      <template v-else>
        <button type="button" class="btn" :disabled="submitting" @click="cancelEdit">
          取消编辑
        </button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="submitting || cannotApprove"
          @click="submitEdit"
        >
          <span v-if="submitting" class="spinner light" />
          {{ submitting ? '提交中…' : '提交编辑并批准' }}
        </button>
        <span class="foot-hint">Ctrl + Enter 快速提交</span>
      </template>
    </footer>
  </section>
</template>

<style scoped>
.approval-card {
  border: 1px solid rgba(240, 160, 60, 0.34);
  border-radius: 12px;
  background:
    linear-gradient(180deg, rgba(240, 160, 60, 0.07), transparent 100px),
    rgba(17, 18, 15, 0.7);
  box-shadow: 0 0 0 1px rgba(240, 160, 60, 0.04), var(--shadow-1);
  overflow: hidden;
  animation: fade-up 200ms ease both;
}

.approval-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 13px 14px 11px;
  border-bottom: 1px solid rgba(240, 160, 60, 0.16);
}

.shield {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 7px;
  background: var(--orange-dim);
  border: 1px solid rgba(240, 160, 60, 0.32);
  color: var(--orange);
}

.shield svg {
  width: 15px;
  height: 15px;
}

.head-text {
  min-width: 0;
  flex: 1;
}

.head-text h3 {
  font-size: 13px;
  font-weight: 650;
  color: #ffd9a6;
  line-height: 1.4;
}

.head-text p {
  margin-top: 2px;
  font-size: 10.5px;
  color: #b69a78;
  line-height: 1.55;
}

.approval-body {
  padding: 13px 14px;
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.meta-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.meta-label {
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--text-4);
}

.tool-pill {
  align-self: flex-start;
  padding: 2px 7px;
  border-radius: 5px;
  border: 1px solid rgba(240, 160, 60, 0.24);
  background: rgba(240, 160, 60, 0.08);
  color: #ffc983;
  font-size: 11px;
  font-weight: 600;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}

.approval-id {
  font-size: 10.5px;
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.reason {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.reason p {
  padding: 7px 10px;
  border-radius: 7px;
  border: 1px solid var(--border-soft);
  background: rgba(0, 0, 0, 0.22);
  color: #e8cfa9;
  font-size: 11.5px;
  line-height: 1.6;
}

.perm-warning {
  padding: 7px 10px;
  border-radius: 7px;
  border: 1px solid rgba(240, 160, 60, 0.28);
  background: rgba(240, 160, 60, 0.08);
  color: #f4c58e;
  font-size: 10.5px;
  line-height: 1.6;
}

.perm-warning .mono {
  color: #ffd9a6;
}

.args-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 5px;
}

.args-hint {
  font-size: 9.5px;
  color: var(--text-4);
}

.args pre {
  margin: 0;
  max-height: 230px;
  overflow: auto;
  padding: 9px 11px;
  border-radius: 7px;
  border: 1px solid var(--border);
  background: #080d13;
  color: #c8dbf0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}

.editor-input {
  min-height: 150px;
  font-size: 11px;
  background: #080d13;
}

.inline-error {
  margin-top: 5px;
  font-size: 10.5px;
  color: #ff9b95;
}

.submit-error {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 7px 9px;
  border-radius: 7px;
  border: 1px solid rgba(240, 97, 90, 0.3);
  background: var(--red-dim);
  color: #ffaeaa;
  font-size: 10.5px;
  line-height: 1.5;
}

.submit-error svg {
  width: 13px;
  height: 13px;
  flex-shrink: 0;
  margin-top: 1px;
}

.approval-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 11px 14px;
  border-top: 1px solid rgba(240, 160, 60, 0.16);
  background: rgba(0, 0, 0, 0.16);
}

.foot-hint {
  margin-left: auto;
  font-size: 9.5px;
  color: var(--text-4);
}

@media (max-width: 720px) {
  .meta-grid {
    grid-template-columns: 1fr;
    gap: 7px;
  }

  .foot-hint {
    display: none;
  }

  .approval-foot .btn {
    flex: 1;
    min-width: 100px;
  }
}
</style>
