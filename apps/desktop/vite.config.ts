import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Same site as the default API address (http://127.0.0.1:8765). From
    // "localhost" the browser withholds the SameSite=strict refresh cookie,
    // which signs people out on every reload. The API's CORS list needs 5173.
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
})
