/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** 直连后端的绝对地址，如 http://127.0.0.1:8000；留空则走 Vite 代理 */
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
