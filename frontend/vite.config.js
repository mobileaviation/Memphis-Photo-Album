import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'

function normalizeBase(value) {
  const raw = String(value || '/').trim()
  const withLeading = raw.startsWith('/') ? raw : `/${raw}`
  return withLeading.endsWith('/') ? withLeading : `${withLeading}/`
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

// The Linux deploy script sets this when the app is mounted below a site root,
// for example /photos/. nginx strips the prefix before forwarding to FastAPI.
const base = normalizeBase(process.env.MEMENTOS_BASE_PATH)
const apiProxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
}
if (base !== '/') {
  apiProxy[`${base}api`] = {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: (path) => path.replace(new RegExp(`^${escapeRegExp(base)}`), '/'),
  }
}

export default defineConfig({
  base,
  plugins: [
    vue(),
    VitePWA({
      registerType: 'prompt',
      injectRegister: null,
      includeAssets: ['icons/*.png', 'icons/*.ico', 'branding/app-logo.png', 'push-events.js'],
      manifest: {
        id: base,
        name: 'MeMenTos',
        short_name: 'MeMenTos',
        description: 'Your shared albums, categories and favorite photos.',
        lang: 'en',
        start_url: base,
        scope: base,
        display: 'standalone',
        background_color: '#fff8e7',
        theme_color: '#fff8e7',
        icons: [
          { src: 'icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: 'icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: 'icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        cacheId: 'memphis-photo-album',
        globPatterns: ['**/*.{js,css,html,png,svg,webmanifest}'],
        globIgnores: ['**/branding/logo.png'],
        cleanupOutdatedCaches: true,
        navigateFallback: `${base}index.html`,
        navigateFallbackDenylist: [
          new RegExp(`^${escapeRegExp(base)}api(?:/|$)`),
          new RegExp(`^${escapeRegExp(base)}(?:docs|redoc|openapi\\.json)(?:/|$)`),
        ],
        // No runtime caching: authenticated API responses and photos stay network-only.
        runtimeCaching: [],
        importScripts: ['push-events.js'],
      },
    }),
  ],
  server: {
    host: true,
    port: 5173,
    proxy: apiProxy,
  },
  build: {
    target: ['es2020', 'safari13'],
    outDir: 'dist',
    sourcemap: false,
  },
})
