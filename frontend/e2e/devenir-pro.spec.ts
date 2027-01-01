/** FE-030 : un client devient professionnel en créant sa vitrine. API simulée. */
import { expect, test, type Page } from '@playwright/test';
import { brokenWords, mockRealizations, overflow, smallTargets, violations } from './helpers';

const SHOTS = process.env.SHOTS_DIR;
const CONSENT = 'J’ai compris : je deviens professionnel et ces informations seront publiques.';

const shop = {
  id: 7,
  name: 'Atelier Mariama',
  status: 'phone_verified',
  trades: ['couture'],
  trade_details: [{ code: 'couture', name: 'Couture et stylisme', is_active: true }],
  quartier: { code: 'kaloum-almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: null,
  opening_hours: {},
  phone: '+224622123456',
  whatsapp_url: null,
  photos: [],
};

/** Un compte client dont le serveur change le rôle à la création. */
async function mockApi(
  page: Page,
  create: 'created' | 'lost' | 'refused' = 'created',
  created = false,
) {
  const state = { role: 'client', created, posts: 0 };
  await page.route('**/api/v1/auth/otp/', (r) =>
    r.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  await page.route('**/api/v1/auth/verify/', (r) =>
    r.fulfill({
      json: {
        access: 'a1',
        refresh: 'r1',
        access_expires_in: 900,
        refresh_expires_in: 2592000,
        is_new_user: false,
      },
    }),
  );
  await page.route('**/api/v1/me/', (r) =>
    r.fulfill({
      json: {
        id: 42,
        full_name: 'Mariama Diallo',
        language: 'fr',
        role: state.role,
        phone_masked: '+224 ******56',
        marketing_consent: false,
        marketing_consent_at: null,
      },
    }),
  );
  await page.route('**/api/v1/auth/refresh/', (r) =>
    r.fulfill({
      json: {
        access: 'a2',
        refresh: 'r2',
        access_expires_in: 900,
        refresh_expires_in: 2592000,
        is_new_user: false,
      },
    }),
  );
  await page.route('**/api/v1/me/consents/', (r) =>
    r.fulfill({ json: { marketing: false, marketing_updated_at: null } }),
  );
  await page.route('**/api/v1/auth/devices/', (r) =>
    r.fulfill({ json: { next: null, previous: null, results: [] } }),
  );
  await page.route('**/api/v1/ref/communes/', (r) =>
    r.fulfill({
      json: [
        {
          code: 'kaloum',
          name: 'Kaloum',
          centroid: { lat: 9.509, lng: -13.712 },
          quartiers: [
            { code: 'kaloum-almamya', name: 'Almamya', centroid: { lat: 9.512, lng: -13.708 } },
          ],
        },
      ],
    }),
  );
  // Aucun texte publié : la version de l'information publique est lue à l'envoi (FE-043).
  await page.route('**/api/v1/legal/', (r) =>
    r.fulfill({
      json: {
        published: false,
        terms_version: null,
        privacy_version: null,
        public_profile_version: null,
      },
    }),
  );
  await page.route('**/api/v1/ref/trades/', (r) =>
    r.fulfill({ json: [{ code: 'couture', name: 'Couture et stylisme' }] }),
  );
  await mockRealizations(page);
  await page.route('**/api/v1/shops/mine/', (r) =>
    state.created
      ? r.fulfill({ json: shop })
      : r.fulfill({
          status: 404,
          json: { code: 'not_found', message: 'Aucune vitrine.', details: {} },
        }),
  );
  await page.route('**/api/v1/shops/', async (r) => {
    state.posts++;
    if (create === 'refused') {
      return r.fulfill({
        status: 403,
        json: {
          code: 'not_professional',
          message: 'Refusé.',
          details: { reason: 'removed_by_admin' },
        },
      });
    }
    state.created = true;
    state.role = 'pro';
    // La vitrine est créée, la réponse n'arrive pas.
    if (create === 'lost') return r.abort('connectionreset');
    return r.fulfill({ status: 201, json: shop });
  });
  return state;
}

async function signInFromVitrines(page: Page) {
  await page.goto('/vitrines');
  await page.getByRole('link', { name: 'Présenter mon activité' }).click();
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
  await expect(page.getByRole('heading', { name: 'Présenter mon activité' })).toBeVisible();
}

async function fill(page: Page) {
  await page.getByLabel('Nom de la vitrine').fill('Atelier Mariama');
  await page.getByLabel('Couture et stylisme').check();
  await page.getByLabel('Commune').selectOption('kaloum');
  await page.getByLabel('Quartier').selectOption('kaloum-almamya');
  await page.getByLabel('Téléphone').fill('622 12 34 56');
}

const mainNav = (page: Page) => page.getByRole('navigation', { name: 'Navigation principale' });

test('un visiteur devient professionnel en créant sa vitrine, au clavier pour l’accord', async ({
  page,
}) => {
  const state = await mockApi(page);
  await signInFromVitrines(page);
  await expect(page).toHaveURL(/\/vitrine\/nouvelle$/);
  await fill(page);

  const create = page.getByRole('button', { name: 'Créer ma vitrine' });
  await create.click();
  const consent = page.getByRole('checkbox', { name: CONSENT });
  await expect(consent).toBeFocused();
  expect(state.posts).toBe(0);
  await page.keyboard.press('Space');
  await expect(consent).toBeChecked();
  await page.keyboard.press('Tab');
  await expect(create).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Atelier Mariama' })).toBeVisible();
  await expect(page.getByText(/Votre compte est maintenant professionnel/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Ajouter une photo', exact: true })).toBeVisible();
  await expect(mainNav(page).getByRole('link', { name: 'Vitrine' })).toHaveAttribute(
    'href',
    '/vitrine',
  );
  await page.getByRole('link', { name: 'Profil' }).first().click();
  await expect(page.getByText('Professionnel', { exact: true })).toBeVisible();
  expect(state.posts).toBe(1);
});

test('réponse perdue : la vitrine créée est retrouvée', async ({ page }) => {
  const state = await mockApi(page, 'lost');
  await signInFromVitrines(page);
  await fill(page);
  await page.getByRole('checkbox', { name: CONSENT }).check();
  await page.getByRole('button', { name: 'Créer ma vitrine' }).dblclick();
  await expect(page.getByRole('heading', { name: 'Atelier Mariama' })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(state.posts).toBe(1);
});

/** Contrôles communs puis capture de la page entière. */
async function inspect(page: Page, name: string, targets = true) {
  expect(await overflow(page), name).toEqual({ page: 0, spilled: [] });
  expect(await brokenWords(page), name).toEqual([]);
  const size = page.viewportSize()!;
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width: size.width, height: Math.max(height, size.height) });
  expect(await violations(page), name).toEqual([]);
  if (targets) expect(await smallTargets(page), name).toEqual([]);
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
  test(`écrans de FE-030 : ${look.name}`, async ({ page }) => {
    await page.setViewportSize({ width: look.width, height: 740 });
    await page.emulateMedia({ colorScheme: look.theme });
    if (look.font !== 16) {
      const cdp = await page.context().newCDPSession(page);
      await cdp.send('Page.setFontSizes', { fontSizes: { standard: look.font } });
    }
    const plain = look.font === 16;
    await mockApi(page);
    await page.goto('/vitrines');
    await expect(page.getByRole('link', { name: 'Présenter mon activité' })).toBeVisible();
    await inspect(page, `${look.name}-vitrines`, plain);
    await signInFromVitrines(page);
    await expect(page.getByLabel('Nom de la vitrine')).toBeVisible();
    await page.getByRole('button', { name: 'Créer ma vitrine' }).click();
    await inspect(page, `${look.name}-formulaire`, false);
    await page.getByRole('link', { name: 'Profil' }).first().click();
    await expect(page.getByRole('link', { name: 'Présenter mon activité' })).toBeVisible();
    await inspect(page, `${look.name}-profil`, false);
    await page.getByRole('link', { name: 'Présenter mon activité' }).click();
    await fill(page);
    await page.getByRole('checkbox', { name: CONSENT }).check();
    await page.getByRole('button', { name: 'Créer ma vitrine' }).click();
    await expect(page.getByRole('link', { name: 'Ajouter une photo', exact: true })).toBeVisible();
    await inspect(page, `${look.name}-creee`, false);
  });

  test(`refus du serveur : ${look.name}`, async ({ page }) => {
    await page.setViewportSize({ width: look.width, height: 740 });
    await page.emulateMedia({ colorScheme: look.theme });
    if (look.font !== 16) {
      const cdp = await page.context().newCDPSession(page);
      await cdp.send('Page.setFontSizes', { fontSizes: { standard: look.font } });
    }
    await mockApi(page, 'refused');
    await signInFromVitrines(page);
    await fill(page);
    await page.getByRole('checkbox', { name: CONSENT }).check();
    await page.getByRole('button', { name: 'Créer ma vitrine' }).click();
    await expect(page.getByRole('alert')).toContainText('remis ce compte en client');
    await expect(page.getByRole('alert')).toBeFocused();
    await inspect(page, `${look.name}-refus`, false);
  });
}

/** Comptes clients : avec la vitrine gardée après une remise en client, ou sans vitrine. */
for (const look of LOOKS) {
  for (const kept of [true, false]) {
    const name = kept ? 'remis-en-client' : 'sans-vitrine';
    test(`${name} : ${look.name}`, async ({ page }) => {
      await page.setViewportSize({ width: look.width, height: 740 });
      await page.emulateMedia({ colorScheme: look.theme });
      if (look.font !== 16) {
        const cdp = await page.context().newCDPSession(page);
        await cdp.send('Page.setFontSizes', { fontSizes: { standard: look.font } });
      }
      await mockApi(page, 'created', kept);
      await page.goto('/connexion');
      await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
      await page.getByRole('button', { name: 'Recevoir le code' }).click();
      await page.getByLabel('Code reçu par SMS').fill('048213');
      await page.getByRole('button', { name: 'Se connecter' }).click();
      await expect(page).not.toHaveURL(/connexion/);
      if (kept) {
        await page.getByRole('link', { name: 'Profil' }).first().click();
        await page.getByRole('link', { name: 'Ma vitrine' }).click();
        await expect(page.getByText(/vous ne pouvez pas ajouter de photos/)).toBeVisible();
      } else {
        // Aucun menu n'y mène pour un client : adresse saisie, la session est reprise.
        await page.goto('/vitrine');
        await expect(page.getByRole('link', { name: 'Créer ma vitrine' })).toBeVisible();
      }
      await inspect(page, `${look.name}-${name}`, false);
    });
  }
}
