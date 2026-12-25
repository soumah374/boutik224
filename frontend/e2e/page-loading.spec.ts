/** Vrai navigateur, réseau lent : le code de la page demandée est retenu. */
import { expect, test, type Page } from '@playwright/test';
import { overflow, violations } from './helpers';

// Le service worker servirait le code depuis son cache.
test.use({ serviceWorkers: 'block' });

const OPENING = 'Ouverture de la page…';
const CARDS = /\/assets\/CardsPage-.*\.js$/;

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/ref/**', (route) => route.fulfill({ json: [] }));
});

async function hold(page: Page) {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(CARDS, async (route) => {
    await held;
    await route.continue();
  });
  return () => release();
}

const bar = (page: Page) => page.locator('[data-page-loading]');
const title = (page: Page) => page.getByRole('heading', { level: 1 });
/** L'accueil affiché : avant, un appui montre le squelette du premier chargement. */
async function openHome(page: Page) {
  await page.goto('/');
  await expect(title(page)).toBeVisible();
}
/** Place du titre dans le document : le clic simulé fait défiler jusqu'au lien, sans rien déplacer. */
const position = (page: Page) =>
  title(page).evaluate((el) => {
    const { x, y, width, height } = el.getBoundingClientRect();
    return { x: x + window.scrollX, y: y + window.scrollY, width, height };
  });
const openCards = (page: Page) => page.getByRole('link', { name: 'Mes cartes' }).first().click();

for (const theme of ['light', 'dark'] as const) {
  test(`indicateur, à 320 px et police agrandie, thème ${theme}`, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await page.emulateMedia({ colorScheme: theme });
    const release = await hold(page);
    await openHome(page);
    await page.addStyleTag({ content: 'html { font-size: 200%; }' });
    const before = await position(page);
    const spilled = await overflow(page);
    await openCards(page);
    await expect(page.getByText(OPENING)).toBeAttached();
    await expect(bar(page)).toBeVisible();
    // Rien ne bouge ni ne déborde de plus.
    expect(await position(page)).toEqual(before);
    expect(await overflow(page)).toEqual(spilled);
    // Dans la page : à cette taille l'accueil déborde déjà, ce qui décale la zone visible.
    expect(await bar(page).evaluate((el) => el.getBoundingClientRect().y)).toBe(0);
    expect(await violations(page)).toEqual([]);
    release();
    await expect(page.getByRole('heading', { name: /cartes de fidélité/ })).toBeVisible();
    await expect(bar(page)).toBeHidden();
  });
}

test('mouvement réduit : la barre ne bouge pas', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const release = await hold(page);
  await openHome(page);
  await openCards(page);
  await expect(bar(page)).toBeVisible();
  expect(await bar(page).evaluate((el) => el.getAnimations({ subtree: true }).length)).toBe(0);
  release();
});

test('code introuvable après un appui : « Réessayer » ouvre la page demandée', async ({ page }) => {
  await page.route(CARDS, (route) => route.abort());
  await openHome(page);
  await openCards(page);
  await expect(page.getByRole('alert')).toContainText('Impossible d’afficher la page');
  await expect(bar(page)).toBeHidden();
  await page.unroute(CARDS);
  await page.getByRole('button', { name: 'Réessayer' }).click();
  await expect(page.getByRole('heading', { name: /cartes de fidélité/ })).toBeVisible();
  await expect(page).toHaveURL(/\/cartes$/);
});

test('session terminée pendant qu’une page publique se charge : elle s’affiche', async ({
  page,
}) => {
  let refuse = () => {};
  const held = new Promise<void>((resolve) => (refuse = resolve));
  const gone = { status: 401, json: { code: 'invalid_token', message: 'x', details: {} } };
  await page.route('**/api/v1/me/**', async (route) => {
    await held;
    await route.fulfill({ status: 401, json: { code: 'token_not_valid', message: 'x' } });
  });
  await page.route('**/api/v1/auth/devices/**', (route) =>
    route.fulfill({ json: { next: null, previous: null, results: [] } }),
  );
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'refresh-a'));
  // Le renouvellement du départ est retenu : la session tient jusqu'à l'appui.
  await page.route('**/api/v1/auth/refresh/', async (route) => {
    await held;
    await route.fulfill(gone);
  });
  const release = await hold(page);
  await page.goto('/profil');
  await expect(page.getByRole('button', { name: 'Se déconnecter' })).toBeVisible();
  await openCards(page);
  refuse();
  await expect
    .poll(() => page.evaluate(() => localStorage.getItem('boutik224.refresh')))
    .toBeNull();
  release();
  await expect(page.getByRole('heading', { name: /cartes de fidélité/ })).toBeVisible();
  await expect(page).toHaveURL(/\/cartes$/);
});
