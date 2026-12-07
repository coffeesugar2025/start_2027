/**
 * 构建入口。
 *
 * 默认走标准 `vite build`（配置来自 vite.config.ts，esbuild 压缩）。
 * 某些受限沙箱会禁止 Node 子进程使用命名管道，导致 esbuild service
 * 以 `spawn EPERM` 失败；此时自动切换到纯 JS 降级构建：
 *   - TypeScript 由 typescript.transpileModule 转译
 *   - define 由等价字符串替换完成
 *   - 关闭 JS/CSS 压缩（产物可用，但体积略大）
 *
 * 降级只影响构建方式，不改变源码、接口与运行时行为。
 */
import { spawnSync } from 'node:child_process'
import * as nodeModule from 'node:module'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const { createRequire, registerHooks, syncBuiltinESMExports } = nodeModule
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const require = createRequire(import.meta.url)

async function esbuildUsable() {
  let esbuild
  try {
    esbuild = require('esbuild')
  } catch {
    return false
  }
  try {
    await esbuild.transform('const ok = 1', { loader: 'js' })
    return true
  } catch {
    return false
  } finally {
    try {
      esbuild.stop?.()
    } catch {
      // ignore
    }
  }
}

function runStandardBuild() {
  const viteBin = path.join(path.dirname(require.resolve('vite/package.json')), 'bin', 'vite.js')
  const result = spawnSync(process.execPath, [viteBin, 'build'], {
    cwd: root,
    env: process.env,
    stdio: 'inherit',
  })
  if (result.error) {
    console.error(`[build] 无法启动 Vite：${result.error.message}`)
    return 1
  }
  return result.status ?? 1
}

async function runFallbackBuild() {
  // Vite 在 Windows 上会 exec('net use') 探测网络驱动器；受限沙箱会抛 EPERM。
  const cp = require('node:child_process')
  const originalExec = cp.exec
  cp.exec = function patchedExec(command, options, callback) {
    try {
      return originalExec.apply(this, arguments)
    } catch (error) {
      const cb = typeof options === 'function' ? options : callback
      if (typeof cb === 'function') process.nextTick(() => cb(error, '', ''))
      return { on() {}, kill() {}, stdout: { on() {} }, stderr: { on() {} } }
    }
  }
  syncBuiltinESMExports()

  // 把 Vite / plugin-vue 对 esbuild 的 import 重定向到进程内 shim。
  if (typeof registerHooks !== 'function') {
    throw new Error(
      '当前 Node 不支持 module.registerHooks，无法启用降级构建；请升级到 Node >= 22.15 或在可运行 esbuild 的环境构建。',
    )
  }
  const shimUrl = new URL('./esbuild-shim.mjs', import.meta.url).href
  registerHooks({
    resolve(specifier, context, nextResolve) {
      if (specifier === 'esbuild') {
        return { url: shimUrl, shortCircuit: true }
      }
      return nextResolve(specifier, context)
    },
  })

  const { build } = await import('vite')
  const vue = (await import('@vitejs/plugin-vue')).default

  await build({
    configFile: false,
    root,
    plugins: [vue()],
    build: {
      outDir: 'dist',
      emptyOutDir: true,
      sourcemap: false,
      minify: false,
      cssMinify: false,
      target: 'es2022',
      chunkSizeWarningLimit: 900,
    },
  })
}

const usable = await esbuildUsable()
if (usable) {
  process.exitCode = runStandardBuild()
} else {
  console.warn(
    '[build] 检测到当前环境禁止 esbuild 子进程（spawn EPERM），改用纯 JS 降级构建。',
  )
  console.warn('[build] 产物功能一致，但 JS/CSS 不压缩；正常开发机请使用 npm run build:standard。')
  await runFallbackBuild()
  console.log('[build] 降级构建完成，产物已写入 dist/')
}
