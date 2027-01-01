/** FE-044 : première visite. Chaque test part d'un appareil neuf. API simulée. */
import { expect, test, type Page } from '@playwright/test';
import {
  brokenWords,
  hiddenByNav,
  motifs,
  overflow,
  smallTargets,
  smallText,
  violations,
} from './helpers';

const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1, storageState: { cookies: [], origins: [] } });

const SEEK = 'Je suis client';
const PRESENT = 'Je présente mon activité';

const communes = [
  {
    code: 'kaloum',
    name: 'Kaloum',
    centroid: null,
    quartiers: [{ code: 'kaloum-almamya', name: 'Almamya', centroid: null }],
  },
];
const trades = [{ code: 'couture', name: 'Couture et stylisme' }];

test.beforeEach(async ({ context }) => {
  await context.route('**/api/v1/ref/communes/', (r) => r.fulfill({ json: communes }));
  await context.route('**/api/v1/ref/trades/', (r) => r.fulfill({ json: trades }));
});

const welcome = (page: Page) =>
  page.getByRole('heading', { level: 1, name: 'Bienvenue sur Boutik224' });
const home = (page: Page) =>
  page.getByRole('heading', { level: 1, name: 'Artisans et commerces de Conakry' });

async function open(page: Page, url = '/') {
  await page.goto(url);
  await welcome(page).waitFor();
  await page.evaluate(() => document.fonts.ready);
}

/** Entier à l'écran sans défiler, au-dessus de la navigation collée en bas. */
async function inFirstScreen(page: Page, name: string) {
  const box = (await page.getByRole('link', { name, exact: true }).boundingBox())!;
  const { width, height } = page.viewportSize()!;
  const limit = width < 768 ? (await page.getByRole('navigation').boundingBox())!.y : height;
  expect(box.y + box.height).toBeLessThanOrEqual(limit);
}

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 1280]) {
    test(`accueil des nouveaux venus ${theme} à ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
      await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
      await open(page);
      for (const name of ['Passer', SEEK, PRESENT]) await inFirstScreen(page, name);
      // Deux boutons, pas deux liens de texte : ni soulignés, ni calés à gauche sur deux lignes.
      for (const name of [SEEK, PRESENT]) {
        const button = page.getByRole('link', { name });
        await expect(button).toHaveCSS('text-decoration-line', 'none');
        await expect(button).toHaveCSS('text-align', 'center');
      }
      expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
      expect(await brokenWords(page)).toEqual([]);
      expect(await smallTargets(page)).toEqual([]);
      expect(await smallText(page)).toEqual([]);
      expect(await motifs(page)).toBe(1);
      expect(await hiddenByNav(page)).toBe(0);
      expect(await violations(page)).toEqual([]);
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/bienvenue-${theme}-${width}.png` });
    });
  }
}

for (const theme of ['light', 'dark'] as const) {
  test(`police à 200 % à 360 px (${theme}) : rien ne déborde, tout s’atteint`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    await open(page);
    await page.addStyleTag({ content: 'html { font-size: 200%; }' });
    await expect(page.getByRole('link', { name: 'Passer' })).toBeInViewport();
    expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
    expect(await brokenWords(page)).toEqual([]);
    expect(await hiddenByNav(page)).toBe(0);
    if (SHOTS)
      await page.screenshot({ path: `${SHOTS}/bienvenue-${theme}-200.png`, fullPage: true });
  });
}

test('au clavier, une fois seulement, puis à la demande', async ({ page }) => {
  await open(page);
  await expect(welcome(page)).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Passer' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(home(page)).toBeFocused();
  await page.reload();
  await home(page).waitFor();
  await expect(welcome(page)).toHaveCount(0);
  await page.getByRole('link', { name: 'Découvrir Boutik224' }).click();
  await expect(welcome(page)).toBeFocused();
  await expect(page).toHaveURL(/\/bienvenue$/);
});

test('choix professionnel : la connexion, et le retour ne remontre rien', async ({ page }) => {
  await open(page);
  await page.getByRole('link', { name: PRESENT }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Connexion' })).toBeFocused();
  await expect(page).toHaveURL(/\/connexion$/);
  await page.goBack();
  await expect(home(page)).toBeVisible();
  await expect(welcome(page)).toHaveCount(0);
});

test('ne clignote pas : l’accueil habituel n’apparaît jamais avant lui', async ({ page }) => {
  await page.addInitScript(() => {
    const titles: string[] = [];
    (window as unknown as { titles: string[] }).titles = titles;
    new MutationObserver(() => {
      const title = document.querySelector('h1')?.textContent;
      if (title && titles.at(-1) !== title) titles.push(title);
    }).observe(document, { childList: true, subtree: true });
  });
  await open(page);
  expect(await page.evaluate(() => (window as unknown as { titles: string[] }).titles)).toEqual([
    'Bienvenue sur Boutik224',
  ]);
});

test('hors ligne, l’application installée l’affiche et le ferme', async ({ page, context }) => {
  // Un lien direct installe l'application sans montrer l'accueil.
  await page.goto('/vitrines');
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await context.setOffline(true);
  await open(page);
  await page.getByRole('link', { name: SEEK }).click();
  await expect(home(page)).toBeVisible();
});

test('« Aller au contenu » ne le ferme pas', async ({ page }) => {
  await page.goto('/vitrines');
  await page.getByRole('link', { name: 'Accueil', exact: true }).click();
  await welcome(page).waitFor();
  await page.getByRole('link', { name: 'Aller au contenu' }).focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/#contenu$/);
  await expect(welcome(page)).toBeVisible();
});

const skipToContent = async (page: Page) => {
  await page.getByRole('link', { name: 'Aller au contenu' }).focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/#contenu$/);
};

for (const way of ['Passer', SEEK, 'Accueil']) {
  test(`après « ${way} », ni ancre, ni « Accueil », ni retour ou avance`, async ({ page }) => {
    await open(page);
    await page.getByRole('link', { name: way, exact: true }).click();
    await home(page).waitFor();
    await skipToContent(page);
    await expect(welcome(page)).toHaveCount(0);
    await page.getByRole('link', { name: 'Accueil', exact: true }).click();
    await expect(welcome(page)).toHaveCount(0);
    await skipToContent(page);
    await expect(welcome(page)).toHaveCount(0);
    for (const move of ['goBack', 'goBack', 'goForward'] as const) {
      await page[move]();
      await expect(welcome(page)).toHaveCount(0);
    }
  });
}

// Le dernier format oblige à défiler pour toucher le choix.
for (const [width, height] of [
  [360, 740],
  [1280, 800],
  [360, 420],
] as const) {
  for (const way of ['Passer', SEEK]) {
    test(`« ${way} » à ${width}×${height} : l’accueil s’ouvre en haut`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await open(page);
      await page.getByRole('link', { name: way }).click();
      await expect(home(page)).toBeFocused();
      await page.waitForTimeout(300);
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
    });
  }
}

test('« Découvrir » depuis le bas de l’accueil : l’écran s’ouvre en haut', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 500 });
  await open(page);
  await page.getByRole('link', { name: 'Passer' }).click();
  await page.getByRole('link', { name: 'Découvrir Boutik224' }).click();
  await expect(welcome(page)).toBeFocused();
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
});
