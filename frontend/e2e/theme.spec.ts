import { expect, test, type Page } from '@playwright/test';

async function fontRequests(page: Page) {
  const fonts: string[] = [];
  page.on('request', (r) => {
    if (r.resourceType() === 'font') fonts.push(new URL(r.url()).pathname);
  });
  await page.goto('/connexion');
  await page.getByRole('heading', { level: 1 }).waitFor();
  await page.evaluate(() => document.fonts.ready);
  return fonts;
}

const background = (page: Page) =>
  page.evaluate(() => getComputedStyle(document.body).backgroundColor);
const themeColors = (page: Page) =>
  page
    .locator('meta[name="theme-color"]')
    .evaluateAll((metas) => metas.map((m) => [m.getAttribute('content'), m.getAttribute('media')]));

test('polices locales, latin seul pour une page en français', async ({ page, baseURL }) => {
  const external: string[] = [];
  page.on('request', (r) => {
    if (!r.url().startsWith(baseURL!)) external.push(r.url());
  });
  const fonts = await fontRequests(page);
  expect(fonts.length).toBeGreaterThan(0);
  expect(fonts.filter((f) => f.includes('latin-ext'))).toEqual([]);
  expect(external).toEqual([]);
});

test('latin-ext se charge dès qu’un caractère étendu s’affiche', async ({ page }) => {
  const fonts = await fontRequests(page);
  await page.evaluate(async () => {
    document.body.append('ɓ ɗ ŋ ɲ ƴ');
    await document.fonts.ready;
  });
  await expect.poll(() => fonts.filter((f) => f.includes('noto-sans-latin-ext')).length).toBe(1);
});

test('suit le thème du téléphone', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/connexion');
  expect(await background(page)).toBe('rgb(251, 245, 234)');
  await page.emulateMedia({ colorScheme: 'dark' });
  expect(await background(page)).toBe('rgb(23, 17, 16)');
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'light'));
  expect(await background(page)).toBe('rgb(251, 245, 234)');
  expect(await themeColors(page)).toEqual([
    ['#FBF5EA', '(prefers-color-scheme: light)'],
    ['#171110', '(prefers-color-scheme: dark)'],
  ]);
});

test('une case à cocher garde une taille de case', async ({ page }) => {
  await page.goto('/connexion');
  await page.getByRole('heading', { level: 1 }).waitFor();
  const size = await page.evaluate(() => {
    const box = Object.assign(document.createElement('input'), { type: 'checkbox' });
    document.querySelector('main')!.append(box);
    const { width, height } = box.getBoundingClientRect();
    return [width, height];
  });
  expect(size).toEqual([28, 28]);
});
