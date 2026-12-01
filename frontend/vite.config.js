import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    proxy: {
      '/api':    { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
    allowedHosts: ['.trycloudflare.com'],
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          // Split Recharts (~200KB) + its D3 deps into a separate cacheable chunk
          recharts: ['recharts'],
          // Split React core — rarely changes, cached long-term
          react: ['react', 'react-dom'],
        },
      },
    },
  },
})