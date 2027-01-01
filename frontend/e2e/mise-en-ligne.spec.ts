import { expect, test, type Page } from '@playwright/test';
import {
  brokenWords,
  hiddenByNav,
  mockRealizations,
  overflow,
  smallTargets,
  violations,
} from './helpers';

// Photos de présentation, mise en ligne puis QR code (FE-049) : API et stockage simulés, en mémoire.
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1, serviceWorkers: 'block' });

const MEDIA_ID = '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11';
const STORAGE = 'https://s3.example/boutik224-media';
const PUBLISH = 'Mettre ma vitrine en ligne';

const photo = (id: number, key = `media-${id}`) => ({
  id,
  key,
  images: Object.fromEntries(
    [200, 600, 1200].map((width) => [
      width,
      { url: `https://media.example/${id}/${width}.webp`, width, height: width },
    ]),
  ),
});
const shop = {
  id: 7,
  name: 'Atelier de couture Mariama Diallo',
  description: 'Couture sur mesure et retouches.',
  trades: ['couture'],
  trade_details: [{ code: 'couture', name: 'Couture et stylisme', is_active: true }],
  quartier: { code: 'kaloum-almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: null,
  opening_hours: { mon: [['08:00', '18:00']] },
  phone: '+224622123456',
  whatsapp_url: null,
};

async function mockApi(page: Page, { count = 0, status = 'phone_verified', lost = false } = {}) {
  const state = {
    status,
    photos: Array.from({ length: count }, (_, i) => photo(i + 1)),
    publishes: 0,
    version: 1,
  };
  const current = () => ({ ...shop, status: state.status, photos: state.photos });
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  await page.route('**/api/v1/auth/refresh/', (r) =>
    r.fulfill({
      json: { access: 'a1', refresh: 'r1', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('**/api/v1/me/', (r) =>
    r.fulfill({
      json: {
        id: 42,
        full_name: 'Mariama',
        language: 'fr',
        role: 'pro',
        phone_masked: '+224 **56',
      },
    }),
  );
  await page.route('**/api/v1/ref/**', (r) => r.fulfill({ json: [] }));
  await mockRealizations(page);
  await page.route('**/api/v1/shops/7/interactions/', (r) => r.fulfill({ status: 202 }));
  await page.route('**/api/v1/shops/mine/', (r) => r.fulfill({ json: current() }));
  await page.route('**/api/v1/shops/7/', (r) => r.fulfill({ json: current() }));
  await page.route('**/api/v1/media/upload-url/', (r) =>
    r.fulfill({
      status: 201,
      json: {
        media_id: MEDIA_ID,
        upload: { url: STORAGE, fields: { key: 'uploads/7/x', 'Content-Type': 'image/jpeg' } },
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
  const media = (value: string) => ({
    id: MEDIA_ID,
    status: value,
    width: 600,
    height: 600,
    variants: value === 'ready' ? { 200: 'https://media.example/9/200.webp' } : {},
  });
  await page.route(`**/api/v1/media/${MEDIA_ID}/complete/`, (r) =>
    r.fulfill({ json: media('uploaded') }),
  );
  await page.route(`**/api/v1/media/${MEDIA_ID}/`, (r) => r.fulfill({ json: media('ready') }));
  await page.route('**/api/v1/shops/7/photos/**', (r) => {
    const request = r.request();
    const method = request.method();
    if (method === 'DELETE') {
      const id = Number(/photos\/(\d+)\//.exec(request.url())?.[1]);
      state.photos = state.photos.filter((item) => item.id !== id);
      return r.fulfill({ status: 204 });
    }
    const body = request.postDataJSON() as { ids: number[]; media_id: string };
    if (method === 'PUT') {
      state.photos = body.ids.map((id) => state.photos.find((item) => item.id === id)!);
      return r.fulfill({ json: { results: state.photos } });
    }
    const added = photo(9, body.media_id);
    state.photos = [...state.photos, added];
    return r.fulfill({ status: 201, json: added });
  });
  await page.route('**/api/v1/shops/7/activate/', async (r) => {
    state.publishes++;
    state.status = 'active';
    await new Promise((resolve) => setTimeout(resolve, 300));
    return lost ? r.abort() : r.fulfill({ json: current() });
  });
  const links = () => ({
    short_code: 'k7m2xq9d',
    short_url: 'https://boutik224.example/s/k7m2xq9d/',
    qr_url: `https://boutik224.example/q/7.${state.version}.Zm9vYmFyYmF6cXV4MTIzNA/`,
    version: state.version,
    rotated_at: null,
  });
  await page.route('**/api/v1/shops/7/qr/', (r) => r.fulfill({ json: links() }));
  await page.route('**/api/v1/shops/7/qr/rotate/', (r) => {
    state.version++;
    return r.fulfill({ json: links() });
  });
  await page.route('**/api/v1/shops/7/qr/image.png', (r) =>
    r.fulfill({ contentType: 'image/png', body: Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]) }),
  );
  return state;
}

const title = (page: Page) => page.getByRole('heading', { level: 1 });
const pick = (page: Page) =>
  page.getByLabel('Choisir une photo').setInputFiles({
    name: 'facade.jpg',
    mimeType: 'image/jpeg',
    buffer: Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]),
  });
const qr = (page: Page) => page.getByRole('img', { name: 'QR code de votre vitrine' });

test('vitrine, photo, mise en ligne, QR code', async ({ page }) => {
  const state = await mockApi(page);
  await page.goto('/vitrine');
  const publish = page.getByRole('button', { name: PUBLISH });
  await expect(publish).toBeDisabled();
  await page.getByRole('link', { name: 'Ajouter une photo de présentation' }).click();
  await pick(page);
  await expect(page.getByText('1 photo sur 10')).toBeVisible({ timeout: 15_000 });
  await page.getByRole('link', { name: 'Continuer vers la mise en ligne' }).click();

  await publish.dblclick();
  const done = page.getByRole('heading', { name: 'Votre vitrine est en ligne' });
  await expect(done).toBeFocused();
  expect(state.publishes).toBe(1);

  const view = page.getByRole('link', { name: 'Voir la page publique' });
  // Un bouton, comme ailleurs : pas de soulignement de lien.
  await expect(view).toHaveCSS('text-decoration-line', 'none');
  await view.click();
  // « Ma vitrine » porte le même titre : attendre que la page publique l'ait remplacée.
  await expect(page).toHaveURL(/\/shops\/7$/);
  await expect(page.getByRole('region', { name: 'Gérer ma vitrine' })).toHaveCount(0);
  await expect(title(page)).toHaveText(shop.name);
  await page.goBack();

  await page.getByRole('link', { name: 'Mon QR code', exact: true }).click();
  await expect(qr(page)).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Télécharger' }).click(),
  ]);
  expect(download.suggestedFilename()).toBe('qr-atelier-de-couture-mariama-diallo.png');

  const before = await qr(page).locator('path').getAttribute('d');
  await page.getByRole('button', { name: 'Renouveler le QR code' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Renouveler' }).click();
  await expect(page.getByText(/Nouveau QR code prêt/)).toBeVisible();
  expect(await qr(page).locator('path').getAttribute('d')).not.toBe(before);
});

test('réponse perdue à la mise en ligne : l’état est relu', async ({ page }) => {
  const state = await mockApi(page, { count: 1, lost: true });
  await page.goto('/vitrine');
  await page.getByRole('button', { name: PUBLISH }).click();
  await expect(page.getByRole('heading', { name: 'Votre vitrine est en ligne' })).toBeFocused();
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(state.publishes).toBe(1);
});

test('feuille imprimée : le nom et le QR code, rien d’autre', async ({ page }) => {
  await mockApi(page, { count: 1, status: 'active' });
  await page.goto('/vitrine/qr');
  await expect(qr(page)).toBeVisible();
  for (const theme of ['light', 'dark'] as const) {
    await page.emulateMedia({ media: 'print', colorScheme: theme });
    const sheet = page.locator('[data-sheet]');
    await expect(sheet).toBeVisible();
    await expect(sheet.locator('svg path')).toBeVisible();
    await expect(page.getByRole('navigation').first()).toBeHidden();
    await expect(page.getByRole('button', { name: 'Imprimer' })).toBeHidden();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/qr-imprime-${theme}.png`, fullPage: true });
  }
  if (SHOTS) await page.pdf({ path: `${SHOTS}/qr-imprime.pdf`, format: 'A4' });
  // Un autre écran s'imprime normalement.
  await page.emulateMedia({ media: 'screen' });
  await page.getByRole('link', { name: 'Retour à ma vitrine' }).click();
  await expect(title(page)).toHaveText(shop.name);
  await page.emulateMedia({ media: 'print' });
  await expect(title(page)).toBeVisible();
});

// Comme pour les réalisations : le focus ne dépend pas de l'ordre des minuteries.
test('retrait d’une photo : le focus revient au titre', async ({ page }) => {
  await page.addInitScript(() => {
    const later = window.setTimeout.bind(window);
    window.setTimeout = ((run: () => void, ms?: number, ...args: unknown[]) => {
      if (ms) return later(run, ms, ...args);
      queueMicrotask(run);
      return 0;
    }) as typeof window.setTimeout;
  });
  await mockApi(page, { count: 2 });
  await page.goto('/vitrine/photos');
  await page.getByRole('button', { name: 'Retirer la photo 2' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Retirer' }).click();
  await expect(page.getByText('1 photo sur 10')).toBeVisible();
  await expect(title(page)).toBeFocused();
});

/** Contrôles communs puis capture de la page entière. */
async function inspect(page: Page, name: string, plain: boolean) {
  await page.evaluate(() => document.fonts.ready);
  expect(await overflow(page), name).toEqual({ page: 0, spilled: [] });
  expect(await brokenWords(page), name).toEqual([]);
  if (plain) {
    // Le champ de fichier est caché : on touche son libellé.
    const small = await smallTargets(page);
    expect(
      small.filter((target) => target.trim() !== 'INPUT'),
      name,
    ).toEqual([]);
    expect(await hiddenByNav(page), name).toBe(0);
  }
  const size = page.viewportSize()!;
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width: size.width, height: Math.max(height, size.height) });
  expect(await violations(page), name).toEqual([]);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` });
  await page.setViewportSize(size);
}

const LOOKS = [
  { name: 'clair-360', theme: 'light', width: 360, font: 16 },
  { name: 'sombre-360', theme: 'dark', width: 360, font: 16 },
  { name: 'clair-1280', theme: 'light', width: 1280, font: 16 },
  { name: 'sombre-1280', theme: 'dark', width: 1280, font: 16 },
  { name: 'police200-360', theme: 'light', width: 360, font: 32 },
] as const;

for (const look of LOOKS) {
  test(`écrans de FE-049 : ${look.name}`, async ({ page }) => {
    // Une douzaine d'écrans, chacun passé à axe : trop pour le délai ordinaire sous charge.
    test.slow();
    await page.setViewportSize({ width: look.width, height: 740 });
    await page.emulateMedia({ colorScheme: look.theme });
    if (look.font !== 16) {
      const cdp = await page.context().newCDPSession(page);
      await cdp.send('Page.setFontSizes', { fontSizes: { standard: look.font } });
    }
    const plain = look.font === 16;
    const state = await mockApi(page);
    await page.goto('/vitrine');
    await expect(page.getByRole('button', { name: PUBLISH })).toBeVisible();
    await inspect(page, `${look.name}-a-completer`, plain);

    await page.goto('/vitrine/photos');
    await expect(page.getByText(/Aucune photo/)).toBeVisible();
    await inspect(page, `${look.name}-photos-vide`, plain);
    state.photos = [photo(1), photo(2)];
    await page.reload();
    await expect(page.getByText('2 photos sur 10')).toBeVisible();
    await page.getByRole('button', { name: 'Descendre la photo 1' }).click();
    await inspect(page, `${look.name}-photos`, plain);
    await page.getByRole('button', { name: 'Retirer la photo 1' }).click();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/${look.name}-retrait.png` });
    await page.keyboard.press('Escape');

    await page.getByRole('link', { name: 'Continuer vers la mise en ligne' }).click();
    await expect(page.getByText('Tout est prêt.')).toBeVisible();
    await inspect(page, `${look.name}-prete`, plain);
    await page.getByRole('button', { name: PUBLISH }).click();
    await expect(page.getByRole('link', { name: 'Afficher mon QR code' })).toBeVisible();
    await inspect(page, `${look.name}-en-ligne`, plain);

    await page.getByRole('link', { name: 'Afficher mon QR code' }).click();
    await expect(qr(page)).toBeVisible();
    await inspect(page, `${look.name}-qr`, plain);
    await page.getByRole('button', { name: 'Renouveler le QR code' }).click();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/${look.name}-renouveler.png` });
  });
}

test('vitrine en ligne avec une seule photo, puis suspendue', async ({ page }) => {
  const state = await mockApi(page, { count: 1, status: 'active' });
  await page.goto('/vitrine/photos');
  await expect(page.getByRole('button', { name: 'Retirer la photo 1' })).toBeDisabled();
  await inspect(page, 'clair-360-derniere-photo', true);
  state.status = 'suspended';
  await page.goto('/vitrine');
  await expect(page.getByRole('heading', { name: 'Votre vitrine est suspendue' })).toBeVisible();
  await inspect(page, 'clair-360-suspendue', true);
});
