<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useSessionStore, USER_OPTIONS } from '../stores/session'
import type { UserId } from '../api/types'

const session = useSessionStore()
const open = ref(false)
const switching = ref(false)
const root = ref<HTMLElement | null>(null)

const initials = computed(() => {
  const name = session.profile?.name || session.currentUserOption?.roleLabel || '用户'
  return name.slice(0, 1)
})

const displayName = computed(
  () => session.profile?.name || session.currentUserOption?.roleLabel || session.userId,
)

const roleText = computed(() => {
  const option = session.currentUserOption
  const role = session.profile?.role || option?.role
  return role ? `${role}` : '未加载 /api/me'
})

const tenantText = computed(() => session.profile?.tenant || '—')

function toggle(): void {
  if (switching.value) return
  open.value = !open.value
}

async function choose(id: UserId): Promise<void> {
  if (switching.value) return
  if (id === session.userId) {
    open.value = false
    return
  }
  switching.value = true
  try {
    await session.switchUser(id)
  } finally {
    switching.value = false
    open.value = false
  }
}

function onDocumentPointerDown(event: MouseEvent): void {
  if (!open.value) return
  const target = event.target
  if (target instanceof Node && root.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  document.addEventListener('mousedown', onDocumentPointerDown)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onDocumentPointerDown)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div ref="root" class="user-switcher">
    <button
      type="button"
      class="user-trigger"
      :aria-expanded="open"
      aria-haspopup="listbox"
      :title="`${displayName} · ${session.userId}`"
      @click="toggle"
    >
      <span class="avatar" aria-hidden="true">{{ initials }}</span>
      <span class="user-meta">
        <strong>{{ displayName }}</strong>
        <small>{{ session.userId }}</small>
      </span>
      <svg
        class="chevron"
        :class="{ open }"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.8"
      >
        <path d="m6 9 6 6 6-6" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <div v-if="open" class="user-menu" role="listbox" aria-label="切换用户">
      <div class="menu-head">
        <span>身份切换</span>
        <span class="tag">X-User-Id</span>
      </div>
      <div class="menu-profile">
        <div class="profile-line">
          <span class="muted">角色</span>
          <span class="mono">{{ roleText }}</span>
        </div>
        <div class="profile-line">
          <span class="muted">租户</span>
          <span class="mono">{{ tenantText }}</span>
        </div>
        <p v-if="session.profileError" class="profile-error">{{ session.profileError }}</p>
      </div>

      <ul class="menu-list">
        <li v-for="option in USER_OPTIONS" :key="option.id">
          <button
            type="button"
            class="user-option"
            :class="{ active: option.id === session.userId }"
            :disabled="switching"
            role="option"
            :aria-selected="option.id === session.userId"
            @click="choose(option.id)"
          >
            <span class="option-avatar">{{ option.roleLabel.slice(0, 1) }}</span>
            <span class="option-text">
              <strong>{{ option.id }}</strong>
              <span>
                {{ option.roleLabel }}
                <em class="scenarios">
                  {{ option.scenarios.map((s) => (s === 'ecom' ? '履约' : '运维')).join(' / ') }}
                </em>
              </span>
            </span>
            <svg
              v-if="option.id === session.userId"
              class="check"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <path d="m5 12.5 4.5 4.5L19 7" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span v-else-if="switching" class="option-idle" />
          </button>
        </li>
      </ul>

      <div class="menu-foot">
        <span class="spinner" :class="{ hidden: !switching }" />
        <span>{{ switching ? '正在切换身份…' : '切换后会话与权限将重新加载' }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.user-switcher {
  position: relative;
}

.user-trigger {
  display: flex;
  align-items: center;
  gap: 9px;
  height: 38px;
  padding: 0 8px 0 6px;
  border-radius: 9px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.02);
  color: var(--text-1);
  transition: border-color var(--t), background var(--t);
}

.user-trigger:hover {
  border-color: var(--border-strong);
  background: var(--bg-hover);
}

.avatar {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  border-radius: 7px;
  background: linear-gradient(145deg, #2a5d97, #17324f);
  border: 1px solid #365a80;
  color: #d6eaff;
  font-size: 12px;
  font-weight: 600;
}

.user-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.18;
  min-width: 58px;
}

.user-meta strong {
  font-size: 11.5px;
  font-weight: 600;
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-meta small {
  font-family: var(--font-mono);
  font-size: 9.5px;
  color: var(--text-3);
  margin-top: 1px;
}

.chevron {
  width: 13px;
  height: 13px;
  color: var(--text-3);
  transition: transform var(--t);
}

.chevron.open {
  transform: rotate(180deg);
}

.user-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  z-index: 80;
  width: 292px;
  border: 1px solid var(--border-strong);
  border-radius: 12px;
  background: #0d151e;
  box-shadow: var(--shadow-2);
  overflow: hidden;
  animation: fade-up var(--t) ease both;
}

.menu-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 11px 13px;
  border-bottom: 1px solid var(--border-soft);
  font-size: 11px;
  color: var(--text-2);
  letter-spacing: 0.03em;
}

.menu-profile {
  padding: 9px 13px;
  border-bottom: 1px solid var(--border-soft);
  background: rgba(255, 255, 255, 0.012);
}

.profile-line {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 10.5px;
  line-height: 1.9;
}

.profile-line .mono {
  color: var(--text-2);
  font-size: 10px;
}

.profile-error {
  margin-top: 4px;
  font-size: 10px;
  color: #ff9b95;
  line-height: 1.5;
}

.menu-list {
  list-style: none;
  margin: 0;
  padding: 5px;
  max-height: 300px;
  overflow-y: auto;
}

.user-option {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--text-2);
  text-align: left;
  transition: background var(--t), border-color var(--t);
}

.user-option:hover:not(:disabled) {
  background: var(--bg-hover);
}

.user-option.active {
  background: var(--bg-active);
  border-color: rgba(77, 159, 255, 0.22);
  color: var(--text-1);
}

.user-option:disabled {
  cursor: wait;
  opacity: 0.7;
}

.option-avatar {
  width: 27px;
  height: 27px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 7px;
  background: #152131;
  border: 1px solid var(--border-strong);
  font-size: 11px;
  color: var(--text-2);
}

.user-option.active .option-avatar {
  background: #17324f;
  border-color: #365a80;
  color: #cfe7ff;
}

.option-text {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
  min-width: 0;
}

.option-text strong {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-1);
  font-weight: 600;
  letter-spacing: 0.02em;
}

.option-text > span {
  font-size: 10.5px;
  color: var(--text-3);
}

.scenarios {
  font-style: normal;
  color: var(--text-4);
  margin-left: 3px;
}

.check {
  width: 14px;
  height: 14px;
  color: var(--accent);
  margin-left: auto;
}

.option-idle {
  margin-left: auto;
  width: 14px;
}

.menu-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 13px;
  border-top: 1px solid var(--border-soft);
  color: var(--text-3);
  font-size: 10px;
}

.menu-foot .spinner.hidden {
  visibility: hidden;
}

@media (max-width: 640px) {
  .user-meta {
    display: none;
  }

  .user-trigger {
    padding: 0 6px;
  }

  .user-menu {
    width: min(292px, calc(100vw - 24px));
    position: fixed;
    top: 62px;
    right: 12px;
  }
}
</style>
