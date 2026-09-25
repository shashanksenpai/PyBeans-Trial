import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
//
// Phase 9: dev-server proxy for the FastAPI backend (pybeans/server/),
// so the browser only ever talks to the Vite origin and no CORS
// middleware is needed on the backend at all -- see the Phase 9 plan's
// "Dev vs. shipped run" section. `npm run build`'s output is what
// pybeans/server/app.py serves directly in the shipped/no-Node-at-runtime
// path.
//
// defineConfig comes from 'vitest/config' (not 'vite') specifically so
// the `test` block below type-checks -- it re-exports Vite's own
// defineConfig plus the Vitest-specific options.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
  },
})
