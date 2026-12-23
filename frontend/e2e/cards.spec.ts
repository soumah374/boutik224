import { expect, test, type Page } from '@playwright/test';
import { hiddenByNav, motifs, overflow, smallTargets, smallText, violations } from './helpers';

const DEMO = 'http://localhost:4174';
const PROD = 'http://localhost:4173';
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

async function open(page: Page, url: string) {
  await page.goto(url);
  await page.getByRole('heading', { level: 1 }).waitFor();
  await expect(page.getByRole('status', { name: /^Chargement/ })).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
}

async function check(page: Page, width: number) {
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  expect(await smallTargets(page)).toEqual([]);
  expect(await smallText(page)).toEqual([]);
  expect(await motifs(page)).toBe(1);
  expect(await hiddenByNav(page)).toBe(0);
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width, height });
  expect(await violations(page)).toEqual([]);
}

const rows = (page: Page) => page.getByRole('list', { name: 'Mes cartes' }).getByRole('link');
const firstCard = (page: Page) => page.getByRole('article').first();
const stamp = (page: Page) =>
  page.getByRole('button', { name: 'Recevoir un tampon de démonstration' });

/**
 * Ce que le bouton recouvre ou ce qui le recouvre, amené au milieu de l'écran : texte, titre, carte
 * ou navigation qui se croisent avec lui, et points du bouton qu'un autre élément intercepte.
 */
const overlaps = (page: Page) =>
  stamp(page).evaluate((button) => {
    button.scrollIntoView({ block: 'center' });
    const box = button.getBoundingClientRect();
    const crossed = [...document.querySelectorAll('article, nav, h1, h2, h3, p, a, button, img')]
      .filter((el) => el !== button && !el.contains(button) && !button.contains(el))
      .filter((el) => !el.closest('.sr-only'))
      .filter((el) => {
        const other = el.getBoundingClientRect();
        return (
          other.width > 0 &&
          other.height > 0 &&
          Math.min(box.right, other.right) - Math.max(box.left, other.left) > 0.5 &&
          Math.min(box.bottom, other.bottom) - Math.max(box.top, other.top) > 0.5
        );
      })
      .map((el) => `${el.tagName} ${el.textContent?.slice(0, 40)}`);
    const hidden = [
      [box.left + box.width / 2, box.top + box.height / 2],
      [box.left + 8, box.top + 8],
      [box.right - 8, box.top + 8],
      [box.left + 8, box.bottom - 8],
      [box.right - 8, box.bottom - 8],
    ].filter(([x, y]) => !button.contains(document.elementFromPoint(x!, y!))).length;
    return { crossed, hidden };
  });

async function shoot(page: Page, name: string, width: number) {
  if (!SHOTS || width === 768) return;
  await page.screenshot({ path: `${SHOTS}/${name}.png`, animations: 'disabled' });
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width, height });
  await page.screenshot({ path: `${SHOTS}/${name}-entier.png`, animations: 'disabled' });
  await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
}

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 768, 1280]) {
    test.describe(`cartes ${theme} à ${width} px`, () => {
      test.beforeEach(async ({ page }) => {
        await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
        await page.emulateMedia({ colorScheme: theme });
      });

      test('production', async ({ page }) => {
        const calls: string[] = [];
        page.on('request', (r) => {
          if (r.url().includes('/api/')) calls.push(r.url());
        });
        await open(page, `${PROD}/cartes`);
        await expect(page.getByRole('article')).toHaveCount(0);
        await shoot(page, `cartes-production-${theme}-${width}`, width);
        await check(page, width);
        expect(calls).toEqual([]);
      });

      test('démonstration', async ({ page }) => {
        await open(page, `${DEMO}/cartes`);
        await firstCard(page).waitFor();
        // La première carte commence à l'écran, sans défiler.
        await expect(firstCard(page).getByRole('heading')).toBeInViewport({ ratio: 1 });
        await shoot(page, `cartes-demonstration-${theme}-${width}`, width);
        await check(page, width);
      });

      test('détail en démonstration', async ({ page }) => {
        await open(page, `${DEMO}/cartes`);
        await rows(page).last().click();
        await page.getByRole('link', { name: 'Toutes mes cartes' }).waitFor();
        await shoot(page, `carte-detail-demonstration-${theme}-${width}`, width);
        await check(page, width);
      });
    });
  }
}

test('à 320 px, les cartes et leur détail tiennent', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await open(page, `${DEMO}/cartes`);
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  await rows(page).last().click();
  await page.getByRole('link', { name: 'Toutes mes cartes' }).waitFor();
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
});

for (const [width, height] of [
  [320, 568],
  [640, 360],
] as const) {
  test(`à ${width} x ${height}, le tampon d’essai s’atteint sans rien recouvrir`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await open(page, `${DEMO}/cartes`);
    await firstCard(page).waitFor();
    expect(await overlaps(page)).toEqual({ crossed: [], hidden: 0 });
    await stamp(page).click();
    await expect(page.getByText('Tampon ajouté. Votre carte est à jour.')).toBeInViewport({
      ratio: 1,
    });
    expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
    expect(await smallTargets(page)).toEqual([]);
    expect(await smallText(page)).toEqual([]);
  });
}

test('au clavier : détail annoncé, puis retour sur la carte d’origine, à la même hauteur', async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await open(page, `${DEMO}/cartes`);
  const row = rows(page).last();
  await row.focus();
  const top = await page.evaluate(() => window.scrollY);
  expect(top).toBeGreaterThan(0);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  await expect(page).toHaveTitle(/– Boutik224$/);
  await page.goBack();
  await expect(row).toBeFocused();
  expect(await page.evaluate(() => window.scrollY)).toBe(top);
});

test('le tampon se pose ; animation coupée quand on la réduit', async ({ page }) => {
  const animation = () =>
    page.locator('[data-new="true"]').evaluate((el) => getComputedStyle(el).animationName);
  await open(page, `${DEMO}/cartes`);
  await firstCard(page).waitFor();
  await stamp(page).click();
  expect(await animation()).not.toBe('none');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await animation()).toBe('none');
});

test('service worker actif : la démonstration des cartes s’ouvre sans réseau', async ({
  page,
  context,
}) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, `${DEMO}/cartes`);
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await firstCard(page).waitFor();
  await context.setOffline(true);
  await page.reload();
  await expect(firstCard(page)).toBeVisible();
  await expect(page.getByText('Vos cartes restent consultables sans réseau.')).toBeVisible();
  // Même avec le bandeau, la première carte commence à l'écran.
  await expect(firstCard(page).getByRole('heading')).toBeInViewport({ ratio: 1 });
  if (SHOTS)
    await page.screenshot({
      path: `${SHOTS}/cartes-hors-ligne-demonstration-360.png`,
      animations: 'disabled',
    });
  await rows(page).first().click();
  await expect(page.getByRole('link', { name: 'Toutes mes cartes' })).toBeVisible();
});
