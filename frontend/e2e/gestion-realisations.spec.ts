import { expect, test, type Page } from '@playwright/test';
import { brokenWords, hiddenByNav, overflow, smallTargets, smallText, violations } from './helpers';

// Gérer ses réalisations (FE-022) : API et stockage simulés, galerie tenue en mémoire.
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

const MEDIA_ID = '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11';
const STORAGE = 'https://s3.example/boutik224-media';
const PHOTO = 'https://media.example/robe.webp';
const PICTURE =
  '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400"><rect width="600" height="400" fill="#7a3b2e"/></svg>';
const LONG = 'Boubou-brodé-main-pour-cérémonie '.repeat(6).trim();
const shop = {
  id: 7,
  name: 'Atelier Mariama',
  description: '',
  status: 'active',
  trades: [],
  quartier: null,
  commune: null,
  location: null,
  opening_hours: {},
  phone: '+224622123456',
  whatsapp_url: null,
  photos: [],
};
const work = (id: number, caption: string) => ({
  id,
  caption,
  position: id,
  images: { 200: { url: PHOTO, width: 200, height: 133 } },
});

async function open(page: Page, captions: string[], status = 'active') {
  let items = captions.map((caption, i) => work(i + 1, caption));
  const writes: string[] = [];
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  await page.route('**/api/v1/auth/refresh/', (r) =>
    r.fulfill({
      json: { access: 'a1', refresh: 'r1', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('https://media.example/**', (r) =>
    r.fulfill({ contentType: 'image/svg+xml', body: PICTURE }),
  );
  await page.route('**/api/v1/ref/**', (r) => r.fulfill({ json: [] }));
  await page.route('**/api/v1/shops/mine/', (r) => r.fulfill({ json: { ...shop, status } }));
  await page.route('**/api/v1/media/upload-url/', (r) =>
    r.fulfill({
      status: 201,
      json: {
        media_id: MEDIA_ID,
        upload: { url: STORAGE, fields: { key: `uploads/7/${MEDIA_ID}` } },
        expires_in: 600,
        max_bytes: 5242880,
      },
    }),
  );
  await page.route(STORAGE, (r) =>
    r.fulfill({
      status: 204,
      headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' },
    }),
  );
  const media = (state: string) => ({
    id: MEDIA_ID,
    status: state,
    width: 600,
    height: 400,
    variants: state === 'ready' ? { 200: PHOTO, 600: PHOTO } : {},
  });
  await page.route(`**/api/v1/media/${MEDIA_ID}/complete/`, (r) =>
    r.fulfill({ json: media('uploaded') }),
  );
  await page.route(`**/api/v1/media/${MEDIA_ID}/`, (r) => r.fulfill({ json: media('ready') }));
  await page.route('**/api/v1/shops/7/realizations/**', (r) => {
    const request = r.request();
    const method = request.method();
    const id = Number(/realizations\/(\d+)\//.exec(request.url())?.[1]);
    if (method === 'GET')
      return r.fulfill({ json: { next: null, previous: null, results: items } });
    writes.push(`${method} ${request.postData() ?? id}`);
    if (method === 'DELETE') {
      items = items.filter((item) => item.id !== id);
      return r.fulfill({ status: 204 });
    }
    const body = request.postDataJSON() as { ids: number[]; caption: string };
    if (method === 'PUT') {
      items = body.ids.map((wanted) => items.find((item) => item.id === wanted)!);
      return r.fulfill({ json: { results: items } });
    }
    const saved = work(method === 'POST' ? 99 : id, body.caption);
    items =
      method === 'POST' ? [...items, saved] : items.map((item) => (item.id === id ? saved : item));
    return r.fulfill({ status: method === 'POST' ? 201 : 200, json: saved });
  });
  await page.goto('/vitrine/realisations');
  await expect(page.getByRole('heading', { level: 1, name: 'Mes réalisations' })).toBeVisible();
  return writes;
}

const list = (page: Page) => page.getByRole('list', { name: 'Vos réalisations' });
const pick = (page: Page) =>
  page.getByLabel('Choisir une photo').setInputFiles({
    name: 'robe.jpg',
    mimeType: 'image/jpeg',
    buffer: Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]),
  });

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  // Le champ de fichier est caché : on touche son libellé.
  const small = await smallTargets(page);
  expect(small.filter((target) => target.trim() !== 'INPUT')).toEqual([]);
  expect(await smallText(page)).toEqual([]);
  expect(await hiddenByNav(page)).toBe(0);
  const size = page.viewportSize()!;
  const height = await page.evaluate(() => document.documentElement.scrollHeight + 100);
  await page.setViewportSize({ width: size.width, height });
  expect(await violations(page)).toEqual([]);
  await page.setViewportSize(size);
}

test('ajouter, ordonner au clavier, corriger, retirer ; tout reste après rechargement', async ({
  page,
}) => {
  const writes = await open(page, ['Robe', 'Boubou']);
  await pick(page);
  await page.getByLabel('Légende', { exact: true }).fill('Pagne');
  await page.getByRole('button', { name: 'Ajouter à ma vitrine' }).click();
  await expect(list(page).getByRole('listitem')).toHaveCount(3);

  await page.getByRole('button', { name: 'Monter la réalisation 3' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Monter la réalisation 2' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Descendre la réalisation 1' })).toBeFocused();
  await page.getByRole('button', { name: 'Enregistrer l’ordre' }).click();
  await expect(page.getByText('Ordre enregistré.')).toBeVisible();

  await page.getByRole('button', { name: 'Modifier la légende de la réalisation 2' }).click();
  await page.getByLabel('Légende de la réalisation 2').fill('Robe de mariée');
  await page.keyboard.press('Enter');
  await expect(list(page).getByText('Robe de mariée')).toBeVisible();

  await page.getByRole('button', { name: 'Retirer la réalisation 3' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Retirer' }).click();
  await expect(list(page).getByRole('listitem')).toHaveCount(2);
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  expect(writes).toEqual([
    `POST {"media_id":"${MEDIA_ID}","caption":"Pagne"}`,
    'PUT {"ids":[99,1,2]}',
    'PATCH {"caption":"Robe de mariée"}',
    'DELETE 2',
  ]);

  await page.reload();
  await expect(list(page).locator('p')).toHaveText(['Pagne', 'Robe de mariée']);
});

for (const theme of ['light', 'dark'] as const) {
  for (const width of [320, 360, 768, 1280]) {
    test.describe(`${theme}, ${width} px`, () => {
      test.use({ colorScheme: theme, viewport: { width, height: 740 } });
      test('liste, photo prête, légende ouverte et ordre à enregistrer', async ({ page }) => {
        await open(page, ['Robe de mariée en bazin', '', LONG]);
        await pick(page);
        await expect(page.getByLabel('Légende', { exact: true })).toBeVisible();
        await page.getByRole('button', { name: 'Descendre la réalisation 1' }).click();
        await page.getByRole('button', { name: 'Modifier la légende de la réalisation 3' }).click();
        await check(page, `realisations-${theme}-${width}`);
      });
    });
  }
}

test.describe('états à 360 px', () => {
  test.use({ viewport: { width: 360, height: 740 } });
  test('galerie vide', async ({ page }) => {
    await open(page, []);
    await expect(page.getByText(/Ajoutez une première photo/)).toBeVisible();
    await check(page, 'realisations-vide');
  });
  test('30 réalisations', async ({ page }) => {
    await open(
      page,
      Array.from({ length: 30 }, (_, i) => `Pièce ${i + 1}`),
    );
    await expect(page.getByText(/le maximum/)).toBeVisible();
    await check(page, 'realisations-30');
  });
  test('vitrine fermée', async ({ page }) => {
    await open(page, ['Robe'], 'closed');
    await expect(page.getByText(/Votre vitrine est fermée/)).toBeVisible();
    await check(page, 'realisations-fermee');
  });
  test('police à 200 %', async ({ page }) => {
    await page.addInitScript(() =>
      document.addEventListener('DOMContentLoaded', () => {
        document.documentElement.style.fontSize = '200%';
      }),
    );
    await open(page, ['Robe de mariée en bazin', '']);
    await pick(page);
    await expect(page.getByLabel('Légende', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Descendre la réalisation 1' }).click();
    expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
    expect(await brokenWords(page)).toEqual([]);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/realisations-200.png`, fullPage: true });
  });
});

// Le retrait rend le focus au titre une fois la fenêtre fermée : jamais par une minuterie, qui peut
// passer avant que la page ne soit de nouveau utilisable. Ici les minuteries nulles passent au plus tôt.
test('retrait : le focus revient au titre, quel que soit l’ordre des minuteries', async ({
  page,
}) => {
  await page.addInitScript(() => {
    const later = window.setTimeout.bind(window);
    window.setTimeout = ((run: () => void, ms?: number, ...args: unknown[]) => {
      if (ms) return later(run, ms, ...args);
      queueMicrotask(run);
      return 0;
    }) as typeof window.setTimeout;
  });
  await open(page, ['Robe', 'Boubou']);
  await page.getByRole('button', { name: 'Retirer la réalisation 2' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Retirer' }).click();
  await expect(list(page).getByRole('listitem')).toHaveCount(1);
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
});
