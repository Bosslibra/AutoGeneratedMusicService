import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In dev, /api is proxied to the backend (AGMS_API_TARGET, default localhost:8000).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    proxy: { '/api': process.env.AGMS_API_TARGET ?? 'http://localhost:8080' },
  },
})
