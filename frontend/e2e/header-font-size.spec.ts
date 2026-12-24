/** L'en-tête quand la personne change la taille de police de son navigateur. */
import { expect, test } from '@playwright/test';

const DEMO = 'http://localhost:4174';
// Largeurs courantes, et voisinage des seuils de l'en-tête (libellé du thème, place du profil).
const WIDTHS = [
  320, 339, 340, 343, 344, 360, 412, 600, 720, 740, 767, 768, 800, 815, 816, 880, 887, 888, 900,
  1024, 1279, 1280, 1440,
];

for (const size of [9, 10, 11, 16, 20, 24, 32])
  test(`police à ${size} px : l'en-tête tient à l'écran, sans chevauchement`, async ({ page }) => {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Page.setFontSizes', { fontSizes: { standard: size } });
    await page.goto(DEMO);
    await expect(page.locator('html')).toHaveCSS('font-size', `${size}px`);
    const header = page.getByRole('banner');
    await expect(header.getByRole('link', { name: 'Profil' })).toBeVisible();

    const faults: string[] = [];
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 800 });
      const wide = width >= 768;
      // La navigation change de place par script : attendue avant de mesurer.
      await expect(header.getByRole('navigation')).toHaveCount(wide ? 1 : 0);
      const { overflow, outside, overlaps } = await header.evaluate((el) => {
        const root = document.documentElement;
        const boxes = [...el.querySelectorAll('a, button')].map((x) => x.getBoundingClientRect());
        const cross = (a: DOMRect, b: DOMRect) =>
          Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
          Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
        return {
          // L'en-tête seul : le contenu de la page a ses propres limites à 32 px.
          overflow: el.scrollWidth - el.clientWidth,
          outside: boxes.filter((b) => b.left < 0 || b.right > root.clientWidth + 0.5).length,
          overlaps: boxes.flatMap((a, i) => boxes.slice(i + 1).filter((b) => cross(a, b))).length,
        };
      });
      if (overflow || outside || overlaps)
        faults.push(
          `${width} : déborde de ${overflow}, ${outside} hors écran, ${overlaps} croisés`,
        );
    }
    expect(faults).toEqual([]);
  });

test('police normale : une seule ligne de 72 px à toutes les largeurs', async ({ page }) => {
  await page.goto(`${DEMO}/shops/demo-aissatou`);
  const row = page.getByRole('banner').locator('> div').first();
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 800 });
    await expect(row).toHaveCSS('height', '72px');
  }
});

test('le mot du bouton de thème cède la place quand la police grandit, pas son nom', async ({
  page,
}) => {
  const cdp = await page.context().newCDPSession(page);
  await page.setViewportSize({ width: 360, height: 800 });
  for (const [size, shown] of [
    [16, true],
    [20, false],
  ] as const) {
    await cdp.send('Page.setFontSizes', { fontSizes: { standard: size } });
    await page.goto(DEMO);
    const button = page.getByRole('banner').getByRole('button', { name: 'Sombre' });
    const word = (await button.getByText('Sombre').boundingBox())!;
    expect(word.width > 1).toBe(shown);
  }
});
