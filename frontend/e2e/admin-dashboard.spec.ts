/** Tableau de bord administrateur (FE-024). */
import { expect, test, type Page } from '@playwright/test';
import { brokenWords, hiddenByNav, overflow, smallTargets, smallText, violations } from './helpers';

const profile = {
  id: 1,
  full_name: 'Fanta Camara',
  language: 'fr',
  role: 'admin',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
};

const figures = {
  signups: { total: 12480, client: 11204, pro: 1262, ambassador: 14 },
  active_pros: 842,
  retention: 0.7632,
  reviews: 1361,
  review_average: 4.38,
  revenue: { collected: 1250000000, refunded: 50000000, net: 1200000000 },
  sms: { sent: 193000, cost: 48250000, providers_without_price: [] as string[] },
};
const dashboard = {
  period: { from: '2026-12-02', to: '2026-12-31', ...figures },
  previous: {
    from: '2026-11-02',
    to: '2026-12-01',
    ...figures,
    signups: { total: 10000, client: 9000, pro: 1000, ambassador: 0 },
    retention: null,
    revenue: { collected: 900000000, refunded: 100000000, net: 800000000 },
    sms: { sent: 200000, cost: null, providers_without_price: ['aggregator'] },
  },
  active_shops: 1057,
  refunds_due: 2500000,
};

/** Rend la liste des durées demandées au serveur. */
async function mock(page: Page, { role = 'admin', status = 200, body = dashboard } = {}) {
  const asked: string[] = [];
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  await page.route('**/api/v1/auth/refresh/', (route) =>
    route.fulfill({
      json: { access: 'a1', refresh: 'r1', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('**/api/v1/me/', (route) => route.fulfill({ json: { ...profile, role } }));
  await page.route('**/api/v1/me/consents/', (route) =>
    route.fulfill({ json: { marketing: false, marketing_updated_at: null } }),
  );
  await page.route('**/api/v1/auth/devices/', (route) =>
    route.fulfill({ json: { next: null, previous: null, results: [] } }),
  );
  await page.route('**/api/v1/backoffice/dashboard/**', (route) => {
    asked.push(new URL(route.request().url()).searchParams.get('days') ?? '');
    return status === 200
      ? route.fulfill({ json: body })
      : route.fulfill({
          status,
          json: { code: 'permission_denied', message: 'Interdit', details: {} },
        });
  });
  return asked;
}

const metric = (page: Page, name: string) =>
  page.locator('li', { has: page.getByRole('heading', { name, exact: true }) }).last();
const loaded = (page: Page) =>
  expect(page.getByRole('heading', { name: 'Inscriptions' })).toBeVisible();

async function readable(page: Page) {
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  expect(await brokenWords(page)).toEqual([]);
  expect(await smallText(page)).toEqual([]);
  expect(await smallTargets(page)).toEqual([]);
  expect(await hiddenByNav(page)).toBe(0);
  expect(await violations(page)).toEqual([]);
}

/** Capture de relecture, seulement si un dossier est donné. */
async function shot(page: Page, name: string) {
  if (process.env.SHOTS)
    await page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage: true });
}

test('du profil au tableau de bord, puis changement de période', async ({ page }) => {
  const asked = await mock(page);
  await page.goto('/profil');
  await page.getByRole('link', { name: 'Ouvrir l’administration' }).click();
  await loaded(page);
  await expect(page.getByText('Du 2 décembre 2026 au 31 décembre 2026')).toBeVisible();
  await expect(metric(page, 'Encaissé')).toContainText(/1\s250\s000\s000\sGNF/);
  await page.getByRole('link', { name: '7 jours' }).click();
  await expect(page).toHaveURL(/\/administration\?days=7$/);
  await loaded(page);
  expect(asked).toEqual(['30', '7']);
  await page.reload();
  await loaded(page);
  await expect(page.getByRole('link', { name: '7 jours' })).toHaveAttribute('aria-current', 'true');
  // Le changement de période ne s'empile pas dans l'historique.
  await page.goBack();
  await expect(page).toHaveURL(/\/profil$/);
});

for (const [width, height] of [
  [360, 740],
  [768, 900],
  [1280, 800],
] as const) {
  for (const theme of ['light', 'dark'] as const) {
    test(`lisible à ${width} px, thème ${theme}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.emulateMedia({ colorScheme: theme });
      await mock(page);
      await page.goto('/administration');
      await loaded(page);
      await readable(page);
      await shot(page, `${width}-${theme}`);
    });
  }
}

test('police agrandie à 200 % : rien ne sort de l’écran', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await mock(page);
  await page.goto('/administration');
  await loaded(page);
  await page.evaluate(() => (document.documentElement.style.fontSize = '200%'));
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  await shot(page, '360-police-200');
});

/** Nombres écrits sur plusieurs lignes ; seul ce qui les suit (« GNF ») peut passer à la suivante. */
const brokenNumbers = (page: Page) =>
  page.evaluate(() => {
    const broken: string[] = [];
    const walker = document.createTreeWalker(document.querySelector('main')!, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      for (const found of node.textContent!.matchAll(/-?\d+(\u00a0\d+)*(,\d+)?/g)) {
        const range = document.createRange();
        range.setStart(node, found.index);
        range.setEnd(node, found.index + found[0].length);
        const tops = [...range.getClientRects()].map((r) => Math.round(r.top));
        if (new Set(tops).size > 1) broken.push(found[0].replace(/\u00a0/g, ' '));
      }
    }
    return broken;
  });

for (const width of [360, 320]) {
  for (const size of ['150%', '200%']) {
    test(`à ${width} px et ${size}, aucun nombre n’est coupé`, async ({ page }) => {
      await page.setViewportSize({ width, height: 740 });
      const loss = { collected: 50000000, refunded: 1300000000, net: -1250000000 };
      await mock(page, {
        body: { ...dashboard, previous: { ...dashboard.previous, revenue: loss } },
      });
      await page.goto('/administration');
      await loaded(page);
      await page.evaluate((s) => (document.documentElement.style.fontSize = s), size);
      await expect(metric(page, 'Encaissé')).toContainText(/1\s250\s000\s000\sGNF/);
      expect(await brokenNumbers(page)).toEqual([]);
      await shot(page, `${width}-police-${parseInt(size)}`);
    });
  }
}

test('le montant courant négatif à dix chiffres tient aussi d’un seul tenant', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  const revenue = { collected: 0, refunded: 1250000000, net: -1250000000 };
  await mock(page, { body: { ...dashboard, period: { ...dashboard.period, revenue } } });
  await page.goto('/administration');
  await loaded(page);
  await page.evaluate(() => (document.documentElement.style.fontSize = '200%'));
  await expect(metric(page, 'Net')).toContainText(/-1\s250\s000\s000\sGNF/);
  expect(await brokenNumbers(page)).toEqual([]);
});

test('aucune évolution n’est colorée comme une bonne nouvelle', async ({ page }) => {
  await mock(page);
  await page.goto('/administration');
  await loaded(page);
  const colours = await page
    .locator('main li p:has(> svg)')
    .evaluateAll((all) => [...new Set(all.map((el) => getComputedStyle(el).color))]);
  expect(colours).toHaveLength(1);
});

test('squelette, puis chiffres sans que le choix de période ne bouge', async ({ page }) => {
  await mock(page);
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/api/v1/backoffice/dashboard/**', async (route) => {
    await held;
    await route.fulfill({ json: dashboard });
  });
  await page.goto('/administration');
  await expect(page.getByRole('status', { name: 'Chargement des indicateurs' })).toBeVisible();
  const before = await page.getByRole('link', { name: '7 jours' }).boundingBox();
  await shot(page, 'chargement');
  release();
  await loaded(page);
  expect(await page.getByRole('link', { name: '7 jours' }).boundingBox()).toEqual(before);
});

test('compte non administrateur : ni entrée ni chiffres', async ({ page }) => {
  const asked = await mock(page, { role: 'moderator' });
  await page.goto('/administration');
  await expect(page.getByRole('heading', { name: 'Réservé aux administrateurs' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Admin', exact: true })).toHaveCount(0);
  expect(asked).toEqual([]);
  await shot(page, 'reserve');
});

test('403 : une page claire, sans boucle', async ({ page }) => {
  const asked = await mock(page, { status: 403 });
  await page.goto('/administration');
  await expect(page.getByRole('heading', { name: 'Accès refusé' })).toBeVisible();
  await page.waitForTimeout(1000);
  expect(asked).toEqual(['30']);
  await expect(page).toHaveURL(/\/administration$/);
  await shot(page, 'refus');
});

test('les fichiers de l’administration sont à part, hors de la copie hors ligne', async ({
  page,
  request,
}) => {
  const asked: string[] = [];
  page.on('request', (r) => asked.push(new URL(r.url()).pathname));
  await mock(page);
  await page.goto('/administration');
  await loaded(page);
  // Tout ce que l'administration a de propre vient du même dossier, feuille de style comprise.
  const own = asked.filter((path) => path.startsWith('/assets/admin/'));
  expect(own.filter((path) => path.endsWith('.js')).length).toBeGreaterThanOrEqual(2);
  expect(own.filter((path) => path.endsWith('.css')).length).toBeGreaterThanOrEqual(1);
  expect(asked.filter((path) => /admin[^/]*$/i.test(path) && !own.includes(path))).toEqual([
    '/administration',
  ]);
  const worker = await (await request.get('/sw.js')).text();
  expect(worker).toContain('assets/index-');
  expect(worker).not.toContain('assets/admin/');
});

test('le public ne télécharge rien de l’administration', async ({ page }) => {
  const asked: string[] = [];
  page.on('request', (r) => asked.push(r.url()));
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  expect(asked.filter((url) => /admin/i.test(url))).toEqual([]);
});
