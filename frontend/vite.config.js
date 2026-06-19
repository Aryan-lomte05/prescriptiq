import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'PrescriptIQ',
        short_name: 'PrescriptIQ',
        description: 'Your prescription, explained. Public information layer for post-consultation transparency.',
        start_url: '/',
        theme_color: '#01696f',
        background_color: '#f7f6f2',
        display: 'standalone',
        orientation: 'portrait',
        categories: ['health', 'medical'],
        icons: [
          {
            src: '/icons/icon-192.svg',
            sizes: '192x192',
            type: 'image/svg+xml'
          },
          {
            src: '/icons/icon-512.svg',
            sizes: '512x512',
            type: 'image/svg+xml',
            purpose: 'any maskable'
          }
        ]
      },
      workbox: {
        runtimeCaching: [
          {
            urlPattern: /\/api\/(ocr|voice)/,
            handler: 'NetworkOnly',
          },
          {
            urlPattern: /\/api\/(resolve|card)/,
            handler: 'NetworkFirst',
            options: {
              cacheName: 'api-resolve-cache',
            }
          },
          {
            urlPattern: /\/api\//,
            handler: 'NetworkFirst',
            options: {
              cacheName: 'api-cache',
            }
          }
        ]
      }
    })
  ],
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  }
})
