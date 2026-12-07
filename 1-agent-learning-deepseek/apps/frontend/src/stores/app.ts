import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { request } from '../api/client'
import type { HealthResponse } from '../api/types'
import { errorText } from '../utils/error'

export type ConnectionState = 'checking' | 'online' | 'offline' | 'error'

export const useAppStore = defineStore('app', () => {
  const health = ref<HealthResponse | null>(null)
  const healthLoading = ref(false)
  const healthError = ref('')
  const healthCheckedAt = ref<number | null>(null)
  const sidebarCollapsed = ref(false)
  const mobileNavOpen = ref(false)
  const theme = ref<'dark'>('dark')

  const connectionState = computed<ConnectionState>(() => {
    if (healthLoading.value && !health.value) return 'checking'
    if (healthError.value) return 'error'
    if (!health.value) return 'checking'
    return health.value.mode === 'online' ? 'online' : 'offline'
  })

  const connectionLabel = computed(() => {
    switch (connectionState.value) {
      case 'online':
        return '在线模式'
      case 'offline':
        return '离线模式'
      case 'error':
        return '后端未连接'
      default:
        return '连接中'
    }
  })

  const versionText = computed(() => {
    const versions = health.value?.versions
    if (!versions) return ''
    const parts: string[] = []
    if (versions.langchain) parts.push(`LangChain ${versions.langchain}`)
    if (versions.langgraph) parts.push(`LangGraph ${versions.langgraph}`)
    if (versions.deepagents) parts.push(`DeepAgents ${versions.deepagents}`)
    return parts.join(' · ')
  })

  async function loadHealth(): Promise<void> {
    healthLoading.value = true
    healthError.value = ''
    try {
      health.value = await request<HealthResponse>('/api/health', { timeoutMs: 6000 })
      healthCheckedAt.value = Date.now()
    } catch (error) {
      health.value = null
      healthError.value = errorText(error, '健康检查失败')
    } finally {
      healthLoading.value = false
    }
  }

  function toggleSidebar(): void {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function closeMobileNav(): void {
    mobileNavOpen.value = false
  }

  return {
    health,
    healthLoading,
    healthError,
    healthCheckedAt,
    sidebarCollapsed,
    mobileNavOpen,
    theme,
    connectionState,
    connectionLabel,
    versionText,
    loadHealth,
    toggleSidebar,
    closeMobileNav,
  }
})
