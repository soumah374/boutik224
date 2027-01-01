import { defineConfig, devices } from '@playwright/test';

// Parcours de bout en bout du front, API simulée au niveau réseau (page.route) :
// aucun backend, SMS ni S3 réel n'est appelé.
/** Les parcours partent d'une personne qui a déjà vu l'accueil des nouveaux venus (FE-044). */
const seenWelcome = (origin: string) => ({
  origin,
  localStorage: [{ name: 'boutik224.welcome', value: '1' }],
});

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:4173',
    locale: 'fr-FR',
    trace: 'retain-on-failure',
    // La première visite a ses propres tests (e2e/welcome.spec.ts).
    storageState: {
      cookies: [],
      origins: [seenWelcome('http://localhost:4173'), seenWelcome('http://localhost:4174')],
    },
  },
  projects: [{ name: 'chromium', use: { ...devices['Pixel 5'] } }],
  webServer: [
    {
      command: 'npm run build && npm run preview -- --port 4173 --strictPort',
      url: 'http://localhost:4173',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      // Version de démonstration, dans son propre dossier : ajoute la page /style.
      command:
        'npx vite build --mode demo --outDir dist-demo && npx vite preview --outDir dist-demo --port 4174 --strictPort',
      url: 'http://localhost:4174',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
