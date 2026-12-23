import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

// Production (4173) et démonstration (4174). Référentiels simulés avec les données initiales
// réelles du backend, mises à la forme de l'API.
const DEMO = 'http://localhost:4174';
const PROD = 'http://localhost:4173';
const axePath = createRequire(import.meta.url).resolve('axe-core/axe.min.js');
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

async function violations(page: Page) {
  await page.addScriptTag({ path: axePath });
  return page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (o: object) => Promise<unknown> } }).axe;
    const result = (await axe.run({
      runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'],
    })) as { violations: { id: string; nodes: { target: string[] }[] }[] };
    return result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' '))}`);
  });
}

/** Débordement de la page, puis de chaque élément qui dépasse de son cadre. */
const overflow = (page: Page) =>
  page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const spilled = [...document.querySelectorAll<HTMLElement>('main *, header *, nav *')]
      .filter(
        (el) =>
          el.getBoundingClientRect().right > width + 0.5 ||
          (el.matches('li, li span, button, a, h1, h2, p') &&
            el.scrollWidth > el.clientWidth + 1 &&
            el.clientWidth > 0),
      )
      .map((el) => `${el.tagName} ${el.textContent?.slice(0, 40)}`);
    return { page: document.documentElement.scrollWidth - width, spilled };
  });

const smallTargets = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('button, select, input, nav a, header a, main a')]
      // Le lien d'une annonce couvre toute sa carte : c'est elle qu'on touche.
      .filter((el) => (el.closest('article') ?? el).getBoundingClientRect().height < 47.5)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

const smallText = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('p, label, button, li, a, span, input, select')]
      .filter((el) => !el.closest('.sr-only'))
      .filter((el) => parseFloat(getComputedStyle(el).fontSize) < 16)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

/** Défilé jusqu'en bas, le dernier contenu reste au-dessus de la navigation. */
const hiddenByNav = (page: Page) =>
  page.evaluate(() => {
    window.scrollTo(0, document.body.scrollHeight);
    const top = document.querySelector('nav')!.getBoundingClientRect().top;
    const bottom = Math.max(
      ...[...document.querySelectorAll('main *')].map((el) => el.getBoundingClientRect().bottom),
    );
    window.scrollTo(0, 0);
    return Math.max(0, Math.round(bottom - top));
  });

/** Nombre de motifs dessinés sur l'écran. */
const motifs = (page: Page) => page.locator('svg pattern').count();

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
        // L'action principale se voit sans défiler.
        await expect(page.getByRole('button', { name: 'Près de chez moi' })).toBeInViewport({
          ratio: 1,
        });
        if (SHOTS && width !== 768) {
          const name = `${SHOTS}/accueil-${mode}-${theme}-${width}`;
          await page.screenshot({ path: `${name}.png` });
          // Page entière, fenêtre agrandie : la navigation collée en bas est alors à la fin.
          const full = await page.evaluate(() => document.documentElement.scrollHeight);
          await page.setViewportSize({ width, height: full });
          await page.screenshot({ path: `${name}-entier.png` });
        }
        // Axe sur la page entière déployée : un bouton à moitié sous la barre collée, à un
        // défilement donné, serait sinon signalé comme une cible trop petite.
        const height = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.setViewportSize({ width, height });
        expect(await violations(page)).toEqual([]);
      });
    }

    test(`« bientôt » ${mode} ${theme} à 360 px`, async ({ page }) => {
      await page.setViewportSize({ width: 360, height: 740 });
      await page.emulateMedia({ colorScheme: theme });
      await open(page, `${base}/cartes`);
      expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
      expect(await motifs(page)).toBe(1);
      expect(await hiddenByNav(page)).toBe(0);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/bientot-${mode}-${theme}-360.png` });
      expect(await violations(page)).toEqual([]);
    });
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
    expect(source, url).not.toMatch(/démonstration|Boubou brodé|HomeDemo/i);
  }
});

test('précache : les écrans professionnels et leurs formulaires restent à la demande', async ({
  request,
}) => {
  const sw = await (await request.get(`${PROD}/sw.js`)).text();
  const precached = [...sw.matchAll(/assets\/([\w-]+)\.(?:js|css)/g)].map((m) => m[1]!);
  expect(precached.some((name) => name.startsWith('HomePage-'))).toBe(true);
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
    await expect(page.getByLabel('Quartier', { exact: true })).toHaveValue('kaloum-boulbinet');
  });

  test('trop imprécise : aucun quartier affirmé', async ({ page, context }) => {
    await context.grantPermissions(['geolocation']);
    await context.setGeolocation({ latitude: 9.601, longitude: -13.612, accuracy: 20000 });
    await open(page, `${PROD}/`);
    await page.getByRole('button', { name: 'Près de chez moi' }).click();
    await expect(page.getByText(/Position trop imprécise/)).toBeVisible();
    await expect(page.getByLabel('Commune', { exact: true })).toHaveValue('');
  });

  test('refusée : message, liste utilisable', async ({ page }) => {
    await open(page, `${PROD}/`);
    await page.getByRole('button', { name: 'Près de chez moi' }).click();
    await expect(page.getByText(/Position refusée|introuvable/)).toBeVisible();
    await page.getByLabel('Commune', { exact: true }).selectOption('ratoma');
    await expect(page.getByLabel('Quartier', { exact: true })).toBeEnabled();
  });
});

test('hors ligne : l’accueil se recharge avec les derniers quartiers et métiers', async ({
  page,
  context,
}) => {
  await open(page, `${PROD}/`);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await page.getByText('Couture et stylisme').waitFor();
  await page.unroute('**/api/v1/ref/communes/');
  await page.unroute('**/api/v1/ref/trades/');
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByText(/^Hors ligne\. Certaines/)).toBeVisible();
  await expect(page.getByText('Couture et stylisme')).toBeVisible();
  await expect(page.getByLabel('Commune', { exact: true })).toBeEnabled();
  if (SHOTS) {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.screenshot({ path: `${SHOTS}/accueil-hors-ligne-360.png` });
  }
});

test('un visiteur va au profil, se connecte et revient à l’accueil en se déconnectant', async ({
  page,
}) => {
  await page.route('**/api/v1/auth/otp/', (r) =>
    r.fulfill({ status: 202, json: { expires_in: 300 } }),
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
  await page.getByRole('navigation').getByRole('link', { name: 'Profil' }).click();
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
  await page.getByRole('button', { name: 'Se déconnecter' }).click();
  await expect(
    page.getByRole('heading', { level: 1, name: 'Artisans et commerces de Conakry' }),
  ).toBeVisible();
});
