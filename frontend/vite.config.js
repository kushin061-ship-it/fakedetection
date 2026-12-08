import fs from 'node:fs'
import path from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const SPA_ROUTES = [
  'detect',
  'report',
  'bulk',
  'explainability',
  'reports',
  'models',
  'about',
  'login',
  'signup',
]

function spaStaticRoutesPlugin() {
  return {
    name: 'spa-static-routes',
    closeBundle() {
      const distDir = path.resolve(__dirname, 'dist')
      const indexHtmlPath = path.join(distDir, 'index.html')
      if (!fs.existsSync(indexHtmlPath)) return

      const html = fs.readFileSync(indexHtmlPath, 'utf8')
      fs.writeFileSync(path.join(distDir, '404.html'), html)

      for (const route of SPA_ROUTES) {
        const routeDir = path.join(distDir, route)
        fs.mkdirSync(routeDir, { recursive: true })
        fs.writeFileSync(path.join(routeDir, 'index.html'), html)
      }
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), spaStaticRoutesPlugin()],
})
