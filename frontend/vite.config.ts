/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [
      react(),
      VitePWA({
        registerType: 'autoUpdate',
        manifest: {
          name: 'Boutik224',
          short_name: 'Boutik224',
          lang: 'fr',
          start_url: '/',
          display: 'standalone',
          background_color: '#ffffff',
          theme_color: '#0b6b3a',
          icons: [],
        },
        workbox: {
          // Aucune réponse d'API n'est mise en cache ici (jetons, données personnelles) :
          // le cache hors ligne des vitrines viendra avec les écrans concernés.
          navigateFallbackDenylist: [/^\/api\//],
        },
      }),
    ],
    server: {
      // Le backend n'expose pas CORS : en développement, on passe par un proxy même origine.
      proxy: { '/api': env.VITE_DEV_API_TARGET ?? 'http://localhost:8000' },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      coverage: {
        provider: 'v8',
        include: ['src/**/*.{ts,tsx}'],
        exclude: [
          'src/api/generated/**',
          'src/test/**',
          'src/**/*Mocks.ts',
          'src/**/*.test.{ts,tsx}',
          'src/main.tsx',
          'src/vite-env.d.ts',
        ],
        thresholds: { lines: 80, statements: 80, functions: 80 },
      },
    },
  };
});
