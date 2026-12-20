import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev docker compose stack serves the API on host port 80. Proxying /api keeps the
// browser on one origin, as CloudFront does in production, so no CORS is needed.
const apiTarget = process.env.VITE_API_TARGET ?? 'http://localhost:80'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Listen on IPv4 loopback. Vite's default "localhost" resolved to [::1] only on Windows,
    // and connections to [::1]:5173 failed there ("refused to connect").
    host: '127.0.0.1',
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
    },
  },
  preview: {
    host: '127.0.0.1',
  },
})
