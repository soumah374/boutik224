/** Photos de présentation sur la page publique et sur « Ma vitrine » : 0, 1 et 10 photos. */
import { expect, test, type Page } from '@playwright/test';
import { hiddenByNav, overflow, smallTargets, violations } from './helpers';

const SHOTS = process.env.SHOTS_DIR;
const PICTURE = (n: number) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="600" height="450"><rect width="600" height="450" fill="hsl(${n * 36} 45% 40%)"/><circle cx="300" cy="225" r="150" fill="hsl(${n * 36} 60% 75%)"/><text x="300" y="250" font-size="90" text-anchor="middle">${n}</text></svg>`;

const url = (n: number, width: number) => `https://media.example/${n}/${width}.webp`;
const shop = (count: number) => ({
  id: 7,
  name: 'Atelier de couture Mariama Diallo',
  description: 'Couture sur mesure et retouches.',
  status: 'active',
  trades: ['couture'],
  trade_details: [{ code: 'couture', name: 'Couture et stylisme' }],
  quartier: { code: 'kaloum-almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: null,
  opening_hours: { mon: [['08:00', '18:00']] },
  phone: '+224622123456',
  whatsapp_url: 'https://wa.me/224622123456',
  photos: Array.from({ length: count }, (_, i) => ({
    id: i + 1,
    key: `cle-${i + 1}`,
    images: Object.fromEntries(
      [200, 600, 1200].map((width) => [
        width,
        { url: url(i + 1, width), width, height: (width * 3) / 4 },
      ]),
    ),
  })),
});

/** Sert la vitrine et ses images ; rend la liste des images demandées. */
async function serve(page: Page, count: number, before: () => Promise<void> = async () => {}) {
  const asked: string[] = [];
  await page.route('https://media.example/**', async (r) => {
    const [, n, width] = /example\/(\d+)\/(\d+)/.exec(r.request().url())!;
    asked.push(`${n}/${width}`);
    await before();
    await r.fulfill({ contentType: 'image/svg+xml', body: PICTURE(Number(n)) });
  });
  const answer = (path: string, json: unknown) =>
    page.route(`**/api/v1/${path}/`, (r) => r.fulfill({ json }));
  await answer('ref/trades', [{ code: 'couture', name: 'Couture et stylisme' }]);
  await answer('shops/7', shop(count));
  await answer('shops/7/realizations', { next: null, previous: null, results: [] });
  await page.route('**/api/v1/shops/7/interactions/', (r) => r.fulfill({ status: 204 }));
  return asked;
}

const title = (page: Page) => page.getByRole('heading', { level: 1 });
const slot = (page: Page) => page.locator('[data-photo-slot]');
const loaded = (page: Page) =>
  page.waitForFunction(() =>
    [...document.querySelectorAll('main img')].every(
      (img) => (img as HTMLImageElement).complete && (img as HTMLImageElement).naturalWidth > 0,
    ),
  );

test.describe('écran de téléphone dense', () => {
  test.use({ viewport: { width: 360, height: 740 }, deviceScaleFactor: 2 });

  test('miniatures de 600 en tête et de 200 ensuite ; le texte n’attend pas les images', async ({
    page,
  }) => {
    let release = () => {};
    const held = new Promise<void>((resolve) => (release = resolve));
    const asked = await serve(page, 10, () => held);
    await page.goto('/shops/7');
    await expect(title(page)).toBeVisible();
    const before = await slot(page).boundingBox();
    const heading = await title(page).boundingBox();
    release();
    await loaded(page);
    // Rien ne bouge quand les images arrivent.
    expect(await slot(page).boundingBox()).toEqual(before);
    expect(await title(page).boundingBox()).toEqual(heading);
    expect(before!.height).toBeGreaterThanOrEqual(239);
    // La couverture remplit sa place : aucune bande de motif autour (au filet près).
    const image = (await slot(page).locator('img').boundingBox())!;
    expect(Math.abs(image.y - before!.y)).toBeLessThanOrEqual(1);
    expect(Math.abs(image.x - before!.x)).toBeLessThanOrEqual(1);
    expect(before!.height - image.height).toBeLessThanOrEqual(2);
    expect(before!.width - image.width).toBeLessThanOrEqual(2);
    expect(asked[0]).toBe('1/600');
    expect(asked.filter((a) => a !== '1/600').every((a) => a.endsWith('/200'))).toBe(true);
    await expect(slot(page).locator('img')).toHaveAttribute('fetchpriority', 'high');
  });

  test('couverture introuvable : le motif, à la même place', async ({ page }) => {
    await serve(page, 1);
    await page.route('https://media.example/**', (r) => r.abort());
    await page.goto('/shops/7');
    await expect(slot(page)).toHaveAttribute('data-photo-slot', 'empty');
    await expect(slot(page).locator('pattern')).toHaveCount(1);
    expect((await slot(page).boundingBox())!.height).toBeGreaterThanOrEqual(239);
  });
});

test('en grand au clavier, le focus reste dans la fenêtre puis revient', async ({ page }) => {
  await serve(page, 3);
  await page.goto('/shops/7');
  const cover = page.getByRole('button', { name: /Agrandir la photo principale/ });
  await cover.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog');
  await expect(dialog).toHaveAccessibleName('Photo 1 sur 3');
  const next = dialog.getByRole('button', { name: 'Photo suivante' });
  await next.focus();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  await expect(dialog).toHaveAccessibleName('Photo 3 sur 3');
  await expect(next).toBeFocused();
  await page.keyboard.press('Tab');
  expect(await dialog.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(cover).toBeFocused();
});

for (const look of [
  { name: 'clair-360', width: 360, height: 740, scheme: 'light', text: 100 },
  { name: 'sombre-360', width: 360, height: 740, scheme: 'dark', text: 100 },
  { name: 'clair-1280', width: 1280, height: 900, scheme: 'light', text: 100 },
  { name: 'police200-360', width: 360, height: 740, scheme: 'light', text: 200 },
] as const)
  for (const count of [0, 1, 10])
    test(`vitrine publique à ${count} photo(s) : ${look.name}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: look.scheme, reducedMotion: 'reduce' });
      await page.setViewportSize({ width: look.width, height: look.height });
      await serve(page, count);
      await page.goto('/shops/7');
      await expect(title(page)).toBeVisible();
      if (look.text === 200) {
        await page.addStyleTag({ content: 'html { font-size: 200% !important }' });
      }
      await page.evaluate(() => document.fonts.ready);
      // Les vignettes différées sont demandées en parcourant la page.
      await page.mouse.wheel(0, 5000);
      await loaded(page);
      await page.evaluate(() => scrollTo(0, 0));
      expect(await violations(page)).toEqual([]);
      expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
      expect(await smallTargets(page)).toEqual([]);
      if (SHOTS) {
        await page.screenshot({
          path: `${SHOTS}/public-${look.name}-${count}.png`,
          fullPage: true,
        });
      }
      await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
      expect(await hiddenByNav(page)).toBeFalsy();
      if (count === 10) {
        await page.getByRole('button', { name: 'Agrandir la photo 2 sur 10' }).click();
        await loaded(page);
        expect(await violations(page)).toEqual([]);
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/grand-${look.name}.png` });
        const dialog = page.getByRole('dialog');
        for (const button of await dialog.getByRole('button').all()) {
          await expect(button).toBeInViewport({ ratio: 1 });
        }
        // Aucun libellé ni pictogramme ne sort de la fenêtre.
        const clipped = await dialog.evaluate((el) => {
          const frame = el.getBoundingClientRect();
          return [...el.querySelectorAll('h2, button, button > *')].filter((part) => {
            const box = part.getBoundingClientRect();
            const inside = box.left >= frame.left - 0.5 && box.right <= frame.right + 0.5;
            return box.width > 0 && (!inside || part.scrollWidth > part.clientWidth + 1);
          }).length;
        });
        expect(clipped).toBe(0);
      }
    });

test('le retour du téléphone ferme la vue en grand, sans quitter la vitrine', async ({ page }) => {
  await serve(page, 3);
  await page.goto('/shops/7');
  const thumb = page.getByRole('button', { name: 'Agrandir la photo 2 sur 3' });
  await thumb.click();
  await page.getByRole('button', { name: 'Photo suivante' }).click();
  await page.goBack();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page).toHaveURL(/\/shops\/7$/);
  await expect(title(page)).toBeVisible();
  await expect(thumb).toBeFocused();
  // « Fermer » ne recule qu'une fois, même touché deux fois.
  await thumb.click();
  await page.getByRole('button', { name: 'Fermer' }).dblclick();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page).toHaveURL(/\/shops\/7$/);
});
