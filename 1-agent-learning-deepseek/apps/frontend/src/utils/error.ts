import { ApiError } from '../api/client'

/** 把任意异常转成可展示的中文文案 */
export function errorText(error: unknown, fallback = '请求失败'): string {
  if (error instanceof ApiError) {
    if (error.status === 401 || error.status === 403) {
      return `${error.message || '无权限'}（RBAC 拒绝，可切换用户后重试）`
    }
    if (error.status === 404) return error.message || '资源不存在'
    return error.message || `HTTP ${error.status}`
  }
  if (error instanceof Error) return error.message || fallback
  if (typeof error === 'string' && error.trim()) return error
  return fallback
}
