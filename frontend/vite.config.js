import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    vue(),
    VitePWA({
      registerType: 'prompt',
      injectRegister: null,
      includeAssets: ['icons/*.png', 'icons/*.ico', 'branding/app-logo.png', 'push-events.js'],
      manifest: {
        id: '/',
        name: 'MeMenTos',
        short_name: 'MeMenTos',
        description: 'Your shared albums, categories and favorite photos.',
        lang: 'en',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        background_color: '#fff8e7',
        theme_color: '#fff8e7',
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: '/icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        cacheId: 'memphis-photo-album',
        globPatterns: ['**/*.{js,css,html,png,svg,webmanifest}'],
        globIgnores: ['**/branding/logo.png'],
        cleanupOutdatedCaches: true,
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api(?:\/|$)/, /^\/(?:docs|redoc|openapi\.json)(?:\/|$)/],
        // No runtime caching: authenticated API responses and photos stay network-only.
        runtimeCaching: [],
        importScripts: ['/push-events.js'],
      },
    }),
  ],
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: ['es2020', 'safari13'],
    outDir: 'dist',
    sourcemap: false,
  },
})
