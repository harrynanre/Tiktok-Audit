import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5000,
    proxy: {
      '/api': {
        target: 'http://localhost:5055',
        changeOrigin: true
      },
      '/oauth': {
        target: 'http://localhost:5055',
        changeOrigin: true
      },
      '/export': {
        target: 'http://localhost:5055',
        changeOrigin: true
      }
    }
  }
})