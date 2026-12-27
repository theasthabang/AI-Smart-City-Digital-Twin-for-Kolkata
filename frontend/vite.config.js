import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // The backend only allows CORS from http://localhost:5173. strictPort makes Vite fail loudly
  // if that port is busy, instead of silently moving to 5174 (where every API call would be blocked).
  server: { port: 5173, strictPort: true },
  // `npm test`: the tests are in frontend/test and run in a fake browser (jsdom).
  test: { environment: 'jsdom', include: ['test/**/*.test.{js,jsx}'] },
})