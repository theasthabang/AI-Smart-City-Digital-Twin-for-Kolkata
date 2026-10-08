import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // The backend only allows CORS from http://localhost:5173. strictPort makes Vite fail loudly
  // if that port is busy, instead of silently moving to 5174 (where every API call would be blocked).
  server: { port: 5173, strictPort: true },
})