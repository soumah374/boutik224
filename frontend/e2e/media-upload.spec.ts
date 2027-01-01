import { expect, test } from '@playwright/test';

const MEDIA_ID = '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11';
const STORAGE = 'https://s3.example/boutik224-media';
const CORS = {
  'access-control-allow-origin': '*',
  'access-control-allow-methods': 'POST, OPTIONS',
  'access-control-allow-headers': '*',
};

const shop = {
  id: 7,
  name: 'Atelier Mariama',
  status: 'active',
  trades: ['couture'],
  quartier: { code: 'almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: { lat: 9.5092, lng: -13.7122 },
  opening_hours: {},
  phone: '+224622123456',
  whatsapp_url: null,
  photos: [
    {
      id: 3,
      key: '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11',
      images: {
        '200': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/200.webp',
          width: 200,
          height: 150,
        },
        '600': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/600.webp',
          width: 600,
          height: 450,
        },
        '1200': {
          url: 'https://media.example/media/5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11/1200.webp',
          width: 1200,
          height: 900,
        },
      },
    },
  ],
};

test('envoi d’une photo : URL présignée, stockage, confirmation, miniatures, rattachement', async ({
  page,
}) => {
  const calls: string[] = [];
  let storageBody = '';
  let storageAuth: string | undefined;
  let polls = 0;

  // Session : le jeton de rafraîchissement est conservé, l'accès est obtenu au chargement.
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  await page.route('**/api/v1/auth/refresh/', (route) =>
    route.fulfill({
      json: { access: 'a1', refresh: 'r2', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('**/api/v1/shops/mine/', (route) => route.fulfill({ json: shop }));
  await page.route('**/api/v1/media/upload-url/', (route) => {
    calls.push('upload-url');
    return route.fulfill({
      status: 201,
      json: {
        media_id: MEDIA_ID,
        upload: {
          url: STORAGE,
          fields: { key: `uploads/7/${MEDIA_ID}`, 'Content-Type': 'image/jpeg' },
        },
        expires_in: 600,
        max_bytes: 5242880,
      },
    });
  });
  // Le stockage est sur une autre origine : le navigateur envoie une requête préalable (CORS),
  // car on écoute la progression de l'envoi.
  await page.route(STORAGE, (route) => {
    const request = route.request();
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: CORS });
    calls.push('storage');
    storageBody = request.postData() ?? '';
    storageAuth = request.headers()['authorization'];
    return route.fulfill({ status: 204, headers: CORS });
  });
  await page.route(`**/api/v1/media/${MEDIA_ID}/complete/`, (route) => {
    calls.push('complete');
    return route.fulfill({
      json: { id: MEDIA_ID, status: 'uploaded', width: null, height: null, variants: {} },
    });
  });
  await page.route(`**/api/v1/media/${MEDIA_ID}/`, (route) => {
    calls.push('detail');
    const ready = ++polls >= 2;
    return route.fulfill({
      json: {
        id: MEDIA_ID,
        status: ready ? 'ready' : 'uploaded',
        width: ready ? 1600 : null,
        height: ready ? 1200 : null,
        variants: ready
          ? {
              '200': 'data:image/gif;base64,R0lGODlhAQABAAAAACw=',
              '600': 'data:image/gif;base64,R0lGODlhAQABAAAAACw=',
            }
          : {},
      },
    });
  });

  let photos = shop.photos;
  let attached: unknown;
  await page.route('**/api/v1/shops/7/photos/', (route) => {
    calls.push('attach');
    attached = route.request().postDataJSON();
    const added = { ...shop.photos[0]!, id: 4, key: MEDIA_ID };
    photos = [...photos, added];
    return route.fulfill({ status: 201, json: added });
  });
  await page.route('**/api/v1/shops/mine/', (route) =>
    route.fulfill({ json: { ...shop, photos } }),
  );

  await page.goto('/vitrine/photos');
  await expect(page.getByRole('heading', { name: 'Photos de ma vitrine' })).toBeVisible();
  await expect(page.getByText('1 photo sur 10')).toBeVisible();

  await page.getByLabel('Choisir une photo').setInputFiles({
    name: 'facade.jpg',
    mimeType: 'image/jpeg',
    buffer: Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]),
  });

  await expect(page.getByText('2 photos sur 10')).toBeVisible({ timeout: 15_000 });
  expect(attached).toEqual({ media_id: MEDIA_ID });
  expect(calls.at(-1)).toBe('attach');
  expect(calls.slice(0, 3)).toEqual(['upload-url', 'storage', 'complete']);
  expect(calls.filter((c) => c === 'detail').length).toBeGreaterThanOrEqual(2);
  expect(storageAuth).toBeUndefined();
  expect(storageBody).toContain(`uploads/7/${MEDIA_ID}`);
  expect(storageBody.lastIndexOf('name="file"')).toBeGreaterThan(
    storageBody.lastIndexOf('name="key"'),
  );
});
