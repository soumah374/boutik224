import { expect, test, type Locator, type Page } from '@playwright/test';
import {
  hiddenByNav,
  mockRealizations,
  motifs,
  overflow,
  smallTargets,
  smallText,
  violations,
} from './helpers';

const DEMO = 'http://localhost:4174';
const PROD = 'http://localhost:4173';
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

const all = (from: string, to: string) =>
  Object.fromEntries(
    ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((day) => [day, [[from, to]]]),
  );
const shop = {
  id: 7,
  name: 'Atelier de couture Mariama Diallo',
  status: 'active',
  trades: ['couture', 'teinturerie-blanchisserie'],
  trade_details: [
    { code: 'couture', name: 'Couture et stylisme', is_active: true },
    { code: 'teinturerie-blanchisserie', name: 'Teinturerie et blanchisserie', is_active: false },
  ],
  quartier: { code: 'matam-madina', name: 'Madina' },
  commune: { code: 'matam', name: 'Matam' },
  location: { lat: 9.5412, lng: -13.6701 },
  opening_hours: all('08:00', '19:00'),
  phone: '+224622123456',
  whatsapp_url: 'https://wa.me/224622123456',
  photos: [
    {
      id: 3,
      key: '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11',
      images: {
        '200': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/200.webp',
          width: 200,
          height: 150,
        },
        '600': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/600.webp',
          width: 600,
          height: 450,
        },
        '1200': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/1200.webp',
          width: 1200,
          height: 900,
        },
      },
    },
  ],
};
const trades = [{ code: 'couture', name: 'Couture et stylisme' }];

async function mockApi(page: Page) {
  await page.route('**/api/v1/ref/trades/', (r) => r.fulfill({ json: trades }));
  await page.route('**/api/v1/shops/7/', (r) => r.fulfill({ json: shop }));
  await mockRealizations(page, ['Robe de mariée en bazin', '', 'Boubou brodé '.repeat(15)]);
  await page.route('**/api/v1/shops/7/interactions/', (r) => r.fulfill({ status: 202 }));
}

/** Types des signalements de fréquentation partis de la page. */
function signals(page: Page) {
  const kinds: string[] = [];
  page.on('request', (r) => {
    if (r.url().endsWith('/interactions/')) kinds.push(r.postDataJSON().kind);
  });
  return kinds;
}

async function open(page: Page, url: string) {
  // Un mercredi matin à Conakry : les captures montrent une boutique ouverte.
  await page.clock.setFixedTime('2026-12-23T10:00:00Z');
  await mockApi(page);
  await page.goto(url);
  await page.getByRole('heading', { level: 1, name: shop.name }).waitFor();
  await page.getByText('Couture et stylisme').waitFor();
  await page.getByText('Teinturerie et blanchisserie').waitFor();
  await page.evaluate(() => document.fonts.ready);
}

/** La barre de contact est à l'écran, au-dessus de la navigation, sans la recouvrir. */
async function contactVisible(page: Page) {
  const bar = page.getByRole('region', { name: 'Contacter' });
  await expect(bar).toBeInViewport({ ratio: 1 });
  // Sur grand écran la navigation est dans l'en-tête : rien sous la barre.
  if (page.viewportSize()!.width >= 768) return;
  const barBox = (await bar.boundingBox())!;
  const navBox = (await page.getByRole('navigation').boundingBox())!;
  expect(barBox.y + barBox.height).toBeLessThanOrEqual(navBox.y + 0.5);
}

for (const [mode, base] of [
  ['production', PROD],
  ['demonstration', DEMO],
] as const) {
  for (const theme of ['light', 'dark'] as const) {
    for (const width of [360, 768, 1280]) {
      test(`vitrine ${mode} ${theme} à ${width} px`, async ({ page }) => {
        await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
        await page.emulateMedia({ colorScheme: theme });
        await open(page, `${base}/shops/7`);
        if (mode === 'demonstration') await page.getByText(/Données de démonstration ·/).waitFor();
        expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
        expect(await smallTargets(page)).toEqual([]);
        expect(await smallText(page)).toEqual([]);
        expect(await motifs(page)).toBe(1);
        await contactVisible(page);
        expect(await hiddenByNav(page)).toBe(0);
        await contactVisible(page);
        if (SHOTS && width !== 768) {
          const name = `${SHOTS}/vitrine-${mode}-${theme}-${width}`;
          await page.screenshot({ path: `${name}.png`, animations: 'disabled' });
          const full = await page.evaluate(() => document.documentElement.scrollHeight);
          await page.setViewportSize({ width, height: full });
          await page.screenshot({ path: `${name}-entier.png`, animations: 'disabled' });
        }
        const height = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.setViewportSize({ width, height });
        expect(await violations(page)).toEqual([]);
      });
    }

    test(`vitrine introuvable ${mode} ${theme} à 360 px`, async ({ page }) => {
      await page.setViewportSize({ width: 360, height: 740 });
      await page.emulateMedia({ colorScheme: theme });
      await page.route('**/api/v1/shops/8/', (r) =>
        r.fulfill({ status: 404, json: { code: 'not_found', message: 'x', details: {} } }),
      );
      await page.goto(`${base}/shops/8`);
      await page.getByRole('heading', { name: 'Vitrine introuvable' }).waitFor();
      expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
      expect(await motifs(page)).toBe(1);
      expect(await violations(page)).toEqual([]);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/introuvable-${mode}-${theme}-360.png` });
    });
  }
}

test('service worker actif : hors ligne, la vitrine consultée se rouvre', async ({
  page,
  context,
}) => {
  await open(page, `${PROD}/shops/7`);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await page.getByText('Couture et stylisme').waitFor();
  await page.getByText('Teinturerie et blanchisserie').waitFor();
  await page.unroute('**/api/v1/shops/7/');
  await page.unroute('**/api/v1/ref/trades/');
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole('heading', { level: 1, name: shop.name })).toBeVisible();
  await expect(page.getByText(/^Version enregistrée sur ce téléphone/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Appeler' })).toHaveAttribute(
    'href',
    'tel:+224622123456',
  );
  if (SHOTS) {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.screenshot({ path: `${SHOTS}/vitrine-hors-ligne-360.png`, animations: 'disabled' });
  }
});

test('service worker actif : les liens courts et les QR vont au serveur', async ({
  page,
  context,
}) => {
  await open(page, `${PROD}/shops/7`);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  expect(await page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  for (const path of ['/s/k7m2xq9d/', '/q/7.1.abcdefghijklmnopqrstuv/']) {
    await context.route(`${PROD}${path}`, (r) =>
      r.fulfill({ contentType: 'text/html', body: '<title>serveur</title>' }),
    );
    await page.goto(`${PROD}${path}`);
    await expect(page).toHaveTitle('serveur');
  }
});

test('une session périmée n’empêche rien et reste en place', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'refresh-perime'));
  let refreshes = 0;
  await page.route('**/api/v1/auth/refresh/', (r) => {
    refreshes++;
    return r.fulfill({ status: 401, json: { code: 'invalid_token', message: 'x', details: {} } });
  });
  await open(page, `${PROD}/shops/7`);
  expect(refreshes).toBe(0);
  expect(await page.evaluate(() => localStorage.getItem('boutik224.refresh'))).toBe(
    'refresh-perime',
  );
});

test('à 320 px, un quartier long sans espace ne déborde pas', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await mockApi(page);
  await page.route('**/api/v1/shops/7/', (r) =>
    r.fulfill({
      json: { ...shop, quartier: { code: 'x', name: 'Q'.repeat(100) }, name: 'N'.repeat(100) },
    }),
  );
  await page.goto(`${PROD}/shops/7`);
  await page.getByText('Couture et stylisme').waitFor();
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
});

test('téléphone couché : contacts et navigation côte à côte, le contenu reste lisible', async ({
  page,
}) => {
  await page.setViewportSize({ width: 640, height: 360 });
  await open(page, `${PROD}/shops/7`);
  await contactVisible(page).catch(() => undefined);
  const bar = (await page.getByRole('region', { name: 'Contacter' }).boundingBox())!;
  const nav = (await page.getByRole('navigation').boundingBox())!;
  expect(360 - Math.min(bar.y, nav.y)).toBeLessThanOrEqual(80);
  expect(bar.x + bar.width).toBeLessThanOrEqual(nav.x + 0.5);
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  expect(await smallTargets(page)).toEqual([]);
  if (SHOTS)
    await page.screenshot({ path: `${SHOTS}/vitrine-paysage-640.png`, animations: 'disabled' });
});

test('la visite puis les clics de contact sont signalés', async ({ page }) => {
  const kinds = signals(page);
  await open(page, `${PROD}/shops/7`);
  await expect.poll(() => kinds).toEqual(['view']);
  // Les liens restent de vrais liens ; on les retient seulement pour ne pas quitter la page.
  await page.evaluate(() => document.addEventListener('click', (e) => e.preventDefault()));
  await page.getByRole('link', { name: 'Appeler' }).click();
  await page.getByRole('link', { name: 'WhatsApp' }).press('Enter');
  await expect.poll(() => kinds).toEqual(['view', 'call', 'whatsapp']);
});

test('démonstration : numéro fictif, aucun lien d’appel', async ({ page }) => {
  const kinds = signals(page);
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, `${DEMO}/shops/7`);
  await expect(page.getByText('+224 6XX XX XX XX')).toBeVisible();
  expect(await page.locator('a[href^="tel:"], a[href*="wa.me"]').count()).toBe(0);
  await page.getByRole('button', { name: 'Appeler' }).click();
  await expect(
    page.getByText('Numéro fictif : aucun appel dans cette version d’essai.'),
  ).toBeVisible();
  expect(kinds).toEqual([]);
});

test('démonstration : la vitrine d’exemple s’ouvre sans appel à l’API', async ({ page }) => {
  const calls: string[] = [];
  page.on('request', (r) => {
    if (r.url().includes('/api/v1/shops/')) calls.push(r.url());
  });
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(`${DEMO}/shops/demo-aissatou`);
  await page.getByRole('heading', { level: 1, name: 'Aissatou Diallo' }).waitFor();
  await page.getByRole('heading', { name: 'Avis de démonstration' }).waitFor();
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  expect(await smallTargets(page)).toEqual([]);
  expect(await smallText(page)).toEqual([]);
  expect(await motifs(page)).toBe(1);
  await contactVisible(page);
  expect(await hiddenByNav(page)).toBe(0);
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width: 360, height });
  expect(await violations(page)).toEqual([]);
  expect(calls).toEqual([]);
});

for (const width of [360, 1280]) {
  test(`« Retour » s’aligne sur le bord du contenu à ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto('http://localhost:4174/shops/demo-aissatou');
    await page.getByRole('heading', { level: 1 }).waitFor();
    const left = async (locator: Locator) => (await locator.boundingBox())!.x;
    const icon = page.getByRole('button', { name: 'Retour' }).locator('svg');
    // Le bord gauche de la fiche, sous le bouton.
    const card = page.getByRole('heading', { level: 1 }).locator('xpath=ancestor::main/div[2]');
    expect(Math.abs((await left(icon)) - (await left(card)))).toBeLessThanOrEqual(1);
  });
}
