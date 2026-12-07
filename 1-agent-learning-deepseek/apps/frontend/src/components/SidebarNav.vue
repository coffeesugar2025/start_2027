<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAppStore } from '../stores/app'
import { useSessionStore } from '../stores/session'

interface NavItem {
  to: string
  label: string
  hint: string
  icon: string[]
}

const app = useAppStore()
const session = useSessionStore()
const route = useRoute()

const navItems: readonly NavItem[] = [
  {
    to: '/',
    label: '对话工作台',
    hint: 'Chat · SSE',
    icon: [
      'M20 15.2a2 2 0 0 1-2 2H9.4L5 20.4v-3.2H6a2 2 0 0 1-2-2V6.2a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2Z',
      'M8 8.6h8',
      'M8 12h5',
    ],
  },
  {
    to: '/ops',
    label: '运维中心',
    hint: '告警 · SLO',
    icon: [
      'M12 3.6 2.9 19.2a1 1 0 0 0 .87 1.5h16.46a1 1 0 0 0 .87-1.5Z',
      'M12 9.4v4.4',
      'M12 17.2h.01',
    ],
  },
  {
    to: '/trace',
    label: 'Trace 追踪',
    hint: 'Span · 瀑布',
    icon: ['M3 12h3.6l2.4-6 4.2 12 2.4-6H21'],
  },
  {
    to: '/eval',
    label: '评测看板',
    hint: 'Pass · 延迟',
    icon: ['M4 20V10.5', 'M10 20V4.5', 'M16 20v-7', 'M2.5 20h19'],
  },
  {
    to: '/kb',
    label: '知识库',
    hint: '检索 · ACL',
    icon: [
      'M4 5.2A2.7 2.7 0 0 1 6.7 2.5H20v19H6.7A2.7 2.7 0 0 1 4 18.8Z',
      'M8 7.5h8',
      'M8 11.5h5.5',
    ],
  },
]

const collapsed = computed(() => app.sidebarCollapsed)

const connectionColor = computed(() => {
  switch (app.connectionState) {
    case 'online':
      return 'var(--green)'
    case 'offline':
      return 'var(--accent)'
    case 'error':
      return 'var(--red)'
    default:
      return 'var(--yellow)'
  }
})

function isActive(item: NavItem): boolean {
  if (item.to === '/') return route.path === '/'
  return route.path === item.to || route.path.startsWith(`${item.to}/`)
}
</script>

<template>
  <aside class="sidebar" :class="{ 'is-collapsed': collapsed }" aria-label="主导航">
    <RouterLink to="/" class="sidebar-brand" aria-label="Agent 控制台首页">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="19" height="19" fill="none">
          <path
            d="M12 2.6 20 7.2v9.6L12 21.4 4 16.8V7.2Z"
            stroke="#7cc0ff"
            stroke-width="1.4"
            stroke-linejoin="round"
          />
          <circle cx="12" cy="12" r="2.3" fill="#7cc0ff" />
        </svg>
      </span>
      <span class="brand-text">
        <strong>Agent Console</strong>
        <span>Delivery · Ops · Eval</span>
      </span>
    </RouterLink>

    <nav class="sidebar-nav">
      <div class="nav-section-label">工作台</div>
      <RouterLink
        v-for="item in navItems"
        :key="item.to"
        v-slot="{ href, navigate }"
        :to="item.to"
        custom
      >
        <a
          :href="href"
          class="nav-link"
          :class="{ 'is-active': isActive(item) }"
          :title="collapsed ? item.label : undefined"
          @click="navigate($event); app.closeMobileNav()"
        >
          <span class="nav-icon">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.65"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path v-for="d in item.icon" :key="d" :d="d" />
            </svg>
          </span>
          <span class="nav-text">
            {{ item.label }}
            <small>{{ item.hint }}</small>
          </span>
        </a>
      </RouterLink>
    </nav>

    <div class="sidebar-foot">
      <div class="side-foot-box">
        <div class="row">
          <span class="dot live" :style="{ color: connectionColor }" />
          <span>{{ app.connectionLabel }}</span>
        </div>
        <div class="versions">
          {{ app.versionText || (app.healthError ? '无法读取 /api/health' : '读取后端版本…') }}
        </div>
      </div>

      <div class="collapsed-status" :title="app.connectionLabel">
        <span class="dot" :style="{ color: connectionColor }" />
      </div>

      <div class="side-foot-version">
        <span>v1.0.0</span>
        <span>{{ session.userId }}</span>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar-brand {
  color: inherit;
}

.sidebar-brand:hover {
  color: inherit;
}

.nav-link.is-active {
  background: var(--bg-active);
  color: #dcecff;
}

.nav-link.is-active::before {
  content: '';
  position: absolute;
  left: -10px;
  top: 9px;
  bottom: 9px;
  width: 2px;
  border-radius: 2px;
  background: var(--accent);
}

.nav-link.is-active .nav-text small {
  color: #7c9fc9;
}

.is-collapsed .nav-link.is-active::before {
  left: -12px;
}

.collapsed-status {
  display: none;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.02);
}

.is-collapsed .collapsed-status {
  display: grid;
}

.is-collapsed .sidebar-foot {
  padding: 12px 0;
}

@media (max-width: 900px) {
  .sidebar {
    width: 236px;
  }

  .sidebar.is-collapsed .brand-text,
  .sidebar.is-collapsed .nav-section-label,
  .sidebar.is-collapsed .side-foot-box {
    display: block;
  }

  .sidebar.is-collapsed .nav-text {
    display: flex;
  }

  .sidebar.is-collapsed .sidebar-brand {
    padding: 0 18px;
    justify-content: flex-start;
  }

  .sidebar.is-collapsed .sidebar-nav {
    padding: 14px 10px;
  }

  .sidebar.is-collapsed .nav-link {
    justify-content: flex-start;
    padding: 0 11px;
    gap: 11px;
  }

  .sidebar.is-collapsed .collapsed-status {
    display: none;
  }

  .sidebar.is-collapsed .side-foot-version {
    display: flex;
  }
}
</style>
