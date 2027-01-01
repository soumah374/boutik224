/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react';
import { readFileSync } from 'node:fs';
import { defineConfig, loadEnv, type Plugin } from 'vite';
import { VitePWA } from 'vite-plugin-pwa';
import { BRAND_NAME } from './src/config/brand';
import { readTokens } from './src/styles/readTokens';

const tokens = readTokens(
  readFileSync(new URL('./src/styles/tokens.css', import.meta.url), 'utf8'),
);

/** Nom de marque et couleur de la barre du navigateur (selon le thème) dans index.html. */
const brandHtml = (): Plugin => ({
  name: 'brand-html',
  transformIndexHtml: (html) => ({
    html: html.replaceAll('%BRAND_NAME%', BRAND_NAME),
    tags: (['light', 'dark'] as const).map((theme) => ({
      tag: 'meta',
      attrs: {
        name: 'theme-color',
        content: tokens[theme].bg,
        media: `(prefers-color-scheme: ${theme})`,
      },
      injectTo: 'head',
    })),
  }),
});

const ADMIN_SOURCES = /\/src\/(features\/admin\/|i18n\/fr\.admin\.json)/;

/**
 * Tout ce qui vient de l'administration, écrans à venir compris, sort dans `assets/admin/`, que la
 * copie hors ligne exclut en bloc. Rollup nomme les fichiers JavaScript avant de produire les
 * feuilles de style : celles-ci suivent le dossier de leur morceau.
 */
function adminOutput() {
  const styleSheets = new Set<string>();
  return {
    chunkFileNames: (chunk: { name: string; isEntry: boolean; moduleIds: string[] }) => {
      // Jamais le morceau d'entrée : le public en a besoin hors ligne.
      const admin = !chunk.isEntry && chunk.moduleIds.some((id) => ADMIN_SOURCES.test(id));
      if (admin) styleSheets.add(`${chunk.name}.css`);
      return `assets/${admin ? 'admin/' : ''}[name]-[hash].js`;
    },
    assetFileNames: (asset: { names: string[] }) =>
      `assets/${asset.names.some((name) => styleSheets.has(name)) ? 'admin/' : ''}[name]-[hash][extname]`,
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    build: { rollupOptions: { output: adminOutput() } },
    plugins: [
      react(),
      brandHtml(),
      VitePWA({
        registerType: 'autoUpdate',
        manifest: {
          name: BRAND_NAME,
          short_name: BRAND_NAME,
          lang: 'fr',
          start_url: '/',
          display: 'standalone',
          background_color: tokens.light.bg,
          theme_color: tokens.light.bg,
          icons: [],
        },
        workbox: {
          // Coquille et polices latines disponibles hors ligne ; latin-ext reste à la demande.
          globPatterns: ['**/*.{js,css,html}', '**/*-latin-{400,600,700}-normal-*.woff2'],
          // Aucune réponse d'API n'est mise en cache ici (jetons, données personnelles) :
          // la copie hors ligne des vitrines est tenue par l'application (`shopCache.ts`).
          // `/s/` (lien court) et `/q/` (QR code) sont résolus par le serveur, jamais par
          // l'application gardée en cache.
          navigateFallbackDenylist: [/^\/api\//, /^\/[sq]\//],
          // Le guide de style (version de démonstration) ne pèse pas sur le téléphone.
          // Les écrans de connexion et professionnels, inutiles au visiteur hors ligne, restent à
          // la demande (`schemas` : la validation de leurs formulaires).
          globIgnores: [
            '**/node_modules/**',
            '**/StylePage-*',
            '**/{LoginPage,ProfilePage,ShopPage,ShopCreatePage,ShopEditPage,ShopPhotosPage,ShopQrPage,ShopRealizationsPage}-*',
            '**/{ShopForm,schemas}-*',
            // L'administration ne pèse pas sur les téléphones du public.
            '**/assets/admin/**',
          ],
        },
      }),
    ],
    server: {
      // Le backend n'expose pas CORS : en développement, on passe par un proxy même origine.
      // `/s/` et `/q/` sont ses redirections vers les vitrines.
      proxy: Object.fromEntries(
        ['/api', '/s/', '/q/'].map((path) => [
          path,
          env.VITE_DEV_API_TARGET ?? 'http://localhost:8000',
        ]),
      ),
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
