import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: { outDir: process.env.JEWEL_BUILD_OUTPUT_DIR || 'dist' },
  optimizeDeps: { entries: ['index.html'] },
})
