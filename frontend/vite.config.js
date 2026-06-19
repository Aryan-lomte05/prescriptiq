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
        theme_color: '#01696f',
        background_color: '#f7f6f2',
        display: 'standalone',
        orientation: 'portrait',
        categories: ['health', 'medical'],
        icons: [
          {
            src: '/icon-192x192.png',
            sizes: '192x192',
            type: 'image/png'
          },
          {
            src: '/icon-512x512.png',
            sizes: '512x512',
            type: 'image/png',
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
