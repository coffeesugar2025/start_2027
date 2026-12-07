<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import SidebarNav from './components/SidebarNav.vue'
import UserSwitcher from './components/UserSwitcher.vue'
import { useAppStore } from './stores/app'
import { useSessionStore } from './stores/session'

const app = useAppStore()
const session = useSessionStore()
const route = useRoute()

const pageTitle = computed(() => route.meta.title || '控制台')
const pageSubtitle = computed(() => route.meta.subtitle || '')

const healthTitle = computed(() => {
  if (app.healthError) return `健康检查失败：${app.healthError}（点击重试）`
  if (app.versionText) return `${app.versionText}（点击刷新）`
  return '后端健康检查（点击刷新）'
})

watch(
  () => route.fullPath,
  () => app.closeMobileNav(),
)

onMounted(() => {
  void app.loadHealth()
  void session.bootstrap()
})
</script>

<template>
  <div
    class="app-shell"
    :class="{
      'sidebar-collapsed': app.sidebarCollapsed,
      'nav-open': app.mobileNavOpen,
    }"
  >
    <SidebarNav />
    <div class="mobile-scrim" aria-hidden="true" @click="app.closeMobileNav()" />

    <div class="main-shell">
      <header class="topbar">
        <button
          class="icon-btn mobile-only"
          type="button"
          aria-label="打开导航"
          @click="app.mobileNavOpen = true"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M4 7h16M4 12h16M4 17h16" stroke-linecap="round" />
          </svg>
        </button>
        <button
          class="icon-btn desktop-only"
          type="button"
          :aria-label="app.sidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'"
          @click="app.toggleSidebar()"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M4 6h16M4 12h10M4 18h16" stroke-linecap="round" />
          </svg>
        </button>

        <div class="page-id">
          <h1>{{ pageTitle }}</h1>
          <p>{{ pageSubtitle }}</p>
        </div>

        <div class="topbar-right">
          <button
            class="health-pill"
            :class="`state-${app.connectionState}`"
            type="button"
            :title="healthTitle"
            @click="app.loadHealth()"
          >
            <span class="dot" :class="{ live: app.connectionState === 'online' }" />
            <span v-if="app.healthLoading" class="spinner tiny" />
            <span class="health-text">{{ app.connectionLabel }}</span>
          </button>

          <span class="theme-chip" title="控制台固定深色主题">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
              <path
                d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"
                stroke-linejoin="round"
              />
            </svg>
            深色
          </span>

          <UserSwitcher />
        </div>
      </header>

      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>

<style scoped>
.health-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.02);
  color: var(--text-2);
  font-size: 11px;
  transition: border-color var(--t), background var(--t), color var(--t);
}

.health-pill:hover {
  border-color: var(--border-strong);
  background: var(--bg-hover);
  color: var(--text-1);
}

.health-pill .dot {
  color: var(--text-4);
}

.health-pill.state-online {
  border-color: rgba(63, 206, 124, 0.28);
  background: var(--green-dim);
  color: #79e3aa;
}

.health-pill.state-online .dot {
  color: var(--green);
}

.health-pill.state-offline {
  border-color: rgba(77, 159, 255, 0.26);
  background: var(--accent-dim);
  color: #8cc4ff;
}

.health-pill.state-offline .dot {
  color: var(--accent);
}

.health-pill.state-error {
  border-color: rgba(240, 97, 90, 0.3);
  background: var(--red-dim);
  color: #ff9b95;
}

.health-pill.state-error .dot {
  color: var(--red);
}

.health-pill.state-checking .dot {
  color: var(--yellow);
}

.spinner.tiny {
  width: 10px;
  height: 10px;
  border-width: 1.5px;
}

.theme-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 8px;
  border-radius: 6px;
  border: 1px solid var(--border-soft);
  color: var(--text-3);
  font-size: 10.5px;
}

.theme-chip svg {
  width: 13px;
  height: 13px;
}

@media (max-width: 640px) {
  .health-text {
    display: none;
  }

  .health-pill {
    padding: 0 8px;
  }
}
</style>
