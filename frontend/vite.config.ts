import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'react-vendor', test: /node_modules[\\/](react|react-dom|scheduler|react-router|react-router-dom)([\\/]|$)/, priority: 20 },
            { name: 'motion-vendor', test: /node_modules[\\/](framer-motion|motion|motion-dom|motion-utils)([\\/]|$)/, priority: 15 },
            { name: 'vendor', test: /node_modules[\\/]/, minSize: 20_000, priority: 10 },
          ],
        },
      },
    },
  },
})
