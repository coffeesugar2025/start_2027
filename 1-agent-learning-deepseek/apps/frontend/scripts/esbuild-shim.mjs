/**
 * 受限环境下的 esbuild 兼容层。
 *
 * 某些沙箱禁止 Node 子进程通过命名管道通信，esbuild 的 service 进程会以
 * `spawn EPERM` 失败。此 shim 通过 Node 的 module hooks 替换 `esbuild` 的
 * `transform`：TS 用 TypeScript 编译器转译，define 用等价字符串替换，
 * 不启动子进程。仅用于 build 的降级路径，不改变源码与正常运行方式。
 */
import original from '../node_modules/esbuild/lib/main.js'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const ts = require('typescript')

const ESCAPE_RE = /[.*+?^${}()|[\]\\]/g
const escapeRegExp = (value) => value.replace(ESCAPE_RE, '\\$&')
const EMPTY_MAP = JSON.stringify({ version: 3, sources: [], names: [], mappings: '' })

function replaceDefines(code, define) {
  let output = String(code)
  const keys = Object.keys(define).sort((a, b) => b.length - a.length)
  for (const key of keys) {
    const pattern = new RegExp(escapeRegExp(key), 'g')
    output = output.replace(pattern, String(define[key]))
  }
  return output
}

function transpileTypeScript(code, options) {
  const result = ts.transpileModule(String(code), {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ESNext,
      sourceMap: options.sourcemap !== false,
      esModuleInterop: true,
      useDefineForClassFields: true,
      jsx: ts.JsxEmit.Preserve,
    },
    fileName: options.sourcefile || 'module.ts',
  })
  return {
    code: result.outputText,
    map: result.sourceMapText || EMPTY_MAP,
    warnings: [],
  }
}

export async function transform(code, options = {}) {
  const loader = options.loader || 'js'
  if (loader === 'ts' || loader === 'tsx') {
    return transpileTypeScript(code, options)
  }
  if (options.define && Object.keys(options.define).length > 0) {
    return { code: replaceDefines(code, options.define), map: EMPTY_MAP, warnings: [] }
  }
  // JS / CSS 等：原样返回，避免触发 esbuild 子进程（build 已关闭压缩）。
  return { code: String(code), map: EMPTY_MAP, warnings: [] }
}

export const build = original.build
export const formatMessages = original.formatMessages
export const version = original.version

export default {
  ...original,
  transform,
}
