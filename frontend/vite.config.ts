import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev docker compose stack serves the API on host port 80. Proxying /api keeps the
// browser on one origin, as CloudFront does in production, so no CORS is needed.
const apiTarget = process.env.VITE_API_TARGET ?? 'http://localhost:80'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
    },
  },
})
