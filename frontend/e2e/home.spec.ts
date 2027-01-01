import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { hiddenByNav, motifs, overflow, smallTargets, smallText, violations } from './helpers';

// Production (4173) et démonstration (4174). Référentiels simulés avec les données initiales
// réelles du backend, mises à la forme de l'API.
const DEMO = 'http://localhost:4174';
const PROD = 'http://localhost:4173';
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

type Seed = { code: string; name: string; lat?: number; lng?: number };
const seed = <T>(file: string) =>
  JSON.parse(readFileSync(`../backend/apps/referentials/data/${file}`, 'utf8')) as T[];
const place = ({ code, name, lat, lng }: Seed) => ({
  code,
  name,
  centroid: lat === undefined || lng === undefined ? null : { lat, lng },
});
const communes = seed<Seed & { quartiers: Seed[] }>('communes.json').map((c) => ({
  ...place(c),
  quartiers: c.quartiers.map(place),
}));
const trades = seed<Seed>('trades.json').map(({ code, name }) => ({ code, name }));

async function mockApi(page: Page) {
  await page.route('**/api/v1/ref/communes/', (r) => r.fulfill({ json: communes }));
  await page.route('**/api/v1/ref/trades/', (r) => r.fulfill({ json: trades }));
}

async function open(page: Page, url: string) {
  await mockApi(page);
  await page.goto(url);
  await page.getByRole('heading', { level: 1 }).waitFor();
  await expect(page.getByRole('status', { name: /^Chargement/ })).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
}

/** Entier à l'écran sans défiler, et au-dessus de la navigation quand elle est collée en bas. */
async function inFirstScreen(page: Page, name: string | RegExp) {
  const button = (await page.getByRole('button', { name }).boundingBox())!;
  const { width, height } = page.viewportSize()!;
  const limit = width < 768 ? (await page.getByRole('navigation').boundingBox())!.y : height;
  expect(button.y + button.height).toBeLessThanOrEqual(limit);
}

for (const [mode, base] of [
  ['production', PROD],
  ['demonstration', DEMO],
] as const) {
  for (const theme of ['light', 'dark'] as const) {
    for (const width of [360, 768, 1280]) {
      test(`accueil ${mode} ${theme} à ${width} px`, async ({ page }) => {
        await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
        await page.emulateMedia({ colorScheme: theme });
        await open(page, `${base}/`);
        if (mode === 'demonstration') await page.getByRole('article').first().waitFor();
        expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
        expect(await smallTargets(page)).toEqual([]);
        expect(await smallText(page)).toEqual([]);
        expect(await motifs(page)).toBe(1);
        expect(await hiddenByNav(page)).toBe(0);
        // Une action utile se voit sans défiler : la recherche en démonstration ; en production,
        // où rien ne se cherche encore, la liste des métiers qu'on peut déplier.
        if (mode === 'demonstration') await inFirstScreen(page, 'Rechercher');
        else await inFirstScreen(page, /^Tous les métiers/);
        if (mode === 'production') {
          await expect(page.locator('[data-primary], main [data-variant="primary"]')).toHaveCount(
            0,
          );
          // Rien ne ressemble à un bouton dans les métiers : ni bordure ni fond propre.
          const item = page.getByRole('list', { name: 'Métiers' }).locator('li > *').first();
          expect(
            await item.evaluate((el) => {
              const style = getComputedStyle(el);
              return [style.borderTopWidth, style.backgroundColor];
            }),
          ).toEqual(['0px', 'rgba(0, 0, 0, 0)']);
        }
        if (SHOTS && width !== 768) {
          const name = `${SHOTS}/accueil-${mode}-${theme}-${width}`;
          await page.screenshot({ path: `${name}.png`, animations: 'disabled' });
          // Page entière, fenêtre agrandie : la navigation collée en bas est alors à la fin.
          const full = await page.evaluate(() => document.documentElement.scrollHeight);
          await page.setViewportSize({ width, height: full });
          await page.screenshot({ path: `${name}-entier.png`, animations: 'disabled' });
        }
        // Axe sur la page entière déployée : un bouton à moitié sous la barre collée, à un
        // défilement donné, serait sinon signalé comme une cible trop petite.
        const height = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.setViewportSize({ width, height });
        expect(await violations(page)).toEqual([]);
      });
    }
  }
}

test('production : aucune donnée de démonstration livrée', async ({ page, request }) => {
  const scripts: string[] = [];
  page.on('response', (r) => {
    if (r.url().endsWith('.js')) scripts.push(r.url());
  });
  await open(page, `${PROD}/`);
  const sw = await (await request.get(`${PROD}/sw.js`)).text();
  const assets = [...sw.matchAll(/assets\/[\w-]+\.js/g)].map((m) => `${PROD}/${m[0]}`);
  expect(assets.length).toBeGreaterThan(3);
  for (const url of new Set([...scripts, ...assets])) {
    const source = await (await request.get(url)).text();
    expect(source, url).not.toMatch(
      /démonstration|Boubou brodé|HomeDemo|ShopDemo|DemoShopPage|DemoFooter|CardsDemo|cliente d’exemple|Aissatou|Salon Mariam|Numéro fictif|6XX XX XX|Composants/i,
    );
  }
});

test('précache : les écrans professionnels et leurs formulaires restent à la demande', async ({
  request,
}) => {
  const sw = await (await request.get(`${PROD}/sw.js`)).text();
  const precached = [...sw.matchAll(/assets\/([\w-]+)\.(?:js|css)/g)].map((m) => m[1]!);
  // La route « / » : l'accueil et celui des nouveaux venus (FE-044).
  expect(precached.some((name) => name.startsWith('HomeRoute-'))).toBe(true);
  expect(
    precached.filter((name) =>
      /^(schemas|LoginPage|ProfilePage|ShopPage|ShopCreatePage|ShopEditPage|ShopPhotosPage|ShopForm)-/.test(
        name,
      ),
    ),
  ).toEqual([]);
});

test.describe('position', () => {
  test('accordée après un appui : quartier le plus proche', async ({ page, context }) => {
    await context.grantPermissions(['geolocation']);
    await context.setGeolocation({ latitude: 9.503, longitude: -13.714, accuracy: 25 });
    await open(page, `${PROD}/`);
    await page.getByRole('button', { name: 'Près de chez moi' }).click();
    await expect(page.getByRole('combobox', { name: 'Votre quartier' })).toHaveValue(
      'kaloum/kaloum-boulbinet',
    );
  });

  test('trop imprécise : aucun quartier affirmé', async ({ page, context }) => {
    await context.grantPermissions(['geolocation']);
    await context.setGeolocation({ latitude: 9.601, longitude: -13.612, accuracy: 20000 });
    await open(page, `${PROD}/`);
    await page.getByRole('button', { name: 'Près de chez moi' }).click();
    await expect(page.getByText(/Position trop imprécise/)).toBeVisible();
    await expect(page.getByRole('combobox', { name: 'Votre quartier' })).toHaveValue('');
  });

  test('refusée : message, liste utilisable', async ({ page }) => {
    await open(page, `${PROD}/`);
    await page.getByRole('button', { name: 'Près de chez moi' }).click();
    await expect(page.getByText(/Position refusée|introuvable/)).toBeVisible();
    await page.getByRole('combobox', { name: 'Votre quartier' }).selectOption('ratoma');
    await expect(page.getByRole('combobox', { name: 'Votre quartier' })).toHaveValue('ratoma');
  });
});

test('hors ligne : l’accueil se recharge avec les derniers quartiers et métiers', async ({
  page,
  context,
}) => {
  await open(page, `${PROD}/`);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await page.getByText('Couture', { exact: true }).waitFor();
  await page.unroute('**/api/v1/ref/communes/');
  await page.unroute('**/api/v1/ref/trades/');
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByText(/^Hors ligne\. Certaines/)).toBeVisible();
  await expect(page.getByText('Couture', { exact: true })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Votre quartier' })).toBeEnabled();
  if (SHOTS) {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.screenshot({ path: `${SHOTS}/accueil-hors-ligne-360.png`, animations: 'disabled' });
  }
});

test('un visiteur va au profil, se connecte et revient à l’accueil en se déconnectant', async ({
  page,
}) => {
  await page.route('**/api/v1/auth/otp/', (r) =>
    r.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  await page.route('**/api/v1/auth/verify/', (r) =>
    r.fulfill({
      json: {
        access: 'a1',
        refresh: 'r1',
        access_expires_in: 900,
        refresh_expires_in: 2592000,
        is_new_user: false,
      },
    }),
  );
  await page.route('**/api/v1/me/', (r) =>
    r.fulfill({
      json: {
        id: 1,
        full_name: 'Mariama Diallo',
        language: 'fr',
        role: 'client',
        phone_masked: '+224 ******56',
        marketing_consent: false,
        marketing_consent_at: null,
      },
    }),
  );
  await page.route('**/api/v1/auth/logout/', (r) => r.fulfill({ status: 204 }));
  await open(page, `${PROD}/`);
  await page.getByRole('banner').getByRole('link', { name: 'Profil' }).click();
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
  await page.getByRole('button', { name: 'Se déconnecter' }).click();
  await expect(
    page.getByRole('heading', { level: 1, name: 'Artisans et commerces de Conakry' }),
  ).toBeVisible();
});

for (const width of [360, 1280]) {
  test(`« Tous les métiers » s’aligne sur le titre des métiers à ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await open(page, `${PROD}/`);
    const all = page.getByRole('button', { name: /^Tous les métiers/ }).locator('svg');
    const title = page.getByRole('heading', { level: 2, name: 'Métiers' });
    const left = (await title.boundingBox())!.x;
    expect(Math.abs((await all.boundingBox())!.x - left)).toBeLessThanOrEqual(1);
  });
}

test('retour d’une vitrine : l’accueil reprend à la même hauteur', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, `${DEMO}/`);
  await page.getByRole('button', { name: 'Charger plus' }).click();
  const link = page.getByRole('region', { name: 'Annonces récentes' }).getByRole('link').last();
  await link.scrollIntoViewIfNeeded();
  const top = await page.evaluate(() => window.scrollY);
  expect(top).toBeGreaterThan(1000);
  await link.click();
  await page.getByRole('button', { name: 'Retour' }).click();
  await expect(page.getByRole('article')).not.toHaveCount(0);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(top);
});

// Depuis le milieu de la liste : tout en bas, le défilement maximal masquerait un décalage.
test('retour d’une vitrine depuis le milieu : la même hauteur, bande de motif comprise', async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, `${DEMO}/`);
  await page.getByRole('button', { name: 'Charger plus' }).click();
  const link = page.getByRole('region', { name: 'Annonces récentes' }).getByRole('link').nth(3);
  await link.scrollIntoViewIfNeeded();
  const top = await page.evaluate(() => window.scrollY);
  await link.click();
  await page.getByRole('button', { name: 'Retour' }).click();
  await expect(page.getByRole('article')).not.toHaveCount(0);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(top);
});
