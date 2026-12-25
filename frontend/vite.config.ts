import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev: `npm run dev` proxies API and WebSocket calls to the FastAPI server on :8000.
// Build: output goes into the backend, which serves it as a single app.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/health': 'http://localhost:8000',
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
  build: { outDir: '../backend/app/static', emptyOutDir: true, chunkSizeWarningLimit: 4000 },
})
