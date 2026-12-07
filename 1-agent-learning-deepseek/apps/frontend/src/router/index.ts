import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    title: string
    subtitle?: string
  }
}

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'chat',
    component: () => import('../views/ChatView.vue'),
    meta: {
      title: '对话工作台',
      subtitle: '履约 / 运维双场景 · SSE 流式对话 · 人工审批',
    },
  },
  {
    path: '/ops',
    name: 'ops',
    component: () => import('../views/OpsView.vue'),
    meta: {
      title: '运维中心',
      subtitle: '生产告警与服务 SLO 总览',
    },
  },
  {
    path: '/trace/:runId?',
    name: 'trace',
    component: () => import('../views/TraceView.vue'),
    meta: {
      title: 'Trace 追踪',
      subtitle: '按 run_id 查看 Agent 调用瀑布与 Span 详情',
    },
  },
  {
    path: '/eval',
    name: 'eval',
    component: () => import('../views/EvalView.vue'),
    meta: {
      title: '评测看板',
      subtitle: '任务成功率 / 延迟分位 / 成本与失败用例',
    },
  },
  {
    path: '/kb',
    name: 'kb',
    component: () => import('../views/KbView.vue'),
    meta: {
      title: '知识库',
      subtitle: '文档检索、版本与 ACL 可见性',
    },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/',
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior() {
    return { top: 0 }
  },
})

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : '控制台'
  document.title = `${title} · Agent 控制台`
})

export default router
