import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发/预览时把 /api 代理到本地 FastAPI 后端。
// 如需直连其它地址，在 .env.local 里设置 VITE_API_BASE（客户端会优先使用它）。
export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 900,
  },
})
