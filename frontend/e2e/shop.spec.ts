import { expect, test } from '@playwright/test';
import { mockRealizations, overflow, violations } from './helpers';

const tokens = {
  access: 'a1',
  refresh: 'r1',
  access_expires_in: 900,
  refresh_expires_in: 2592000,
  is_new_user: false,
};
const profile = {
  id: 42,
  full_name: 'Mariama Diallo',
  language: 'fr',
  role: 'pro',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
};
const communes = [
  {
    code: 'kaloum',
    name: 'Kaloum',
    centroid: { lat: 9.509, lng: -13.712 },
    quartiers: [
      { code: 'kaloum-almamya', name: 'Almamya', centroid: { lat: 9.512, lng: -13.708 } },
    ],
  },
];
const trades = [{ code: 'couture', name: 'Couture et stylisme' }];
const shop = {
  id: 7,
  name: 'Atelier Mariama',
  status: 'phone_verified',
  trades: ['couture'],
  trade_details: [{ code: 'couture', name: 'Couture et stylisme', is_active: true }],
  quartier: { code: 'kaloum-almamya', name: 'Almamya' },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: { lat: 9.5092, lng: -13.7122 },
  opening_hours: { mon: [['08:00', '18:00']] },
  phone: '+224622123456',
  whatsapp_url: 'https://wa.me/224622123456',
  photos: [],
};

test('un professionnel crée sa vitrine', async ({ page }) => {
  let created = false;
  let postBody: Record<string, unknown> = {};
  await page.route('**/api/v1/auth/otp/', (r) =>
    r.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  await page.route('**/api/v1/auth/verify/', (r) => r.fulfill({ json: tokens }));
  await page.route('**/api/v1/me/', (r) => r.fulfill({ json: profile }));
  await page.route('**/api/v1/ref/communes/', (r) => r.fulfill({ json: communes }));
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
  await page.route('**/api/v1/ref/trades/', (r) => r.fulfill({ json: trades }));
  await mockRealizations(page);
  await page.route('**/api/v1/shops/mine/', (r) =>
    created
      ? r.fulfill({ json: shop })
      : r.fulfill({
          status: 404,
          json: { code: 'not_found', message: 'Aucune vitrine.', details: {} },
        }),
  );
  await page.route('**/api/v1/shops/', async (r) => {
    postBody = r.request().postDataJSON();
    created = true;
    await r.fulfill({ status: 201, json: shop });
  });

  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();

  await page.getByRole('link', { name: 'Ma vitrine' }).click();
  await expect(
    page.getByRole('heading', { name: "Vous n'avez pas encore de vitrine" }),
  ).toBeVisible();
  await page.getByRole('link', { name: 'Créer ma vitrine' }).click();

  await page.getByRole('button', { name: 'Créer ma vitrine' }).click();
  await expect(page.getByLabel('Nom de la vitrine')).toBeFocused();

  await page.getByLabel('Nom de la vitrine').fill('Atelier Mariama');
  await page.getByLabel('Couture et stylisme').check();
  await page.getByLabel('Commune').selectOption('kaloum');
  await page.getByLabel('Quartier').selectOption('kaloum-almamya');
  await page.getByLabel('Latitude').fill('9.5092');
  await page.getByLabel('Longitude').fill('-13.7122');
  await page.getByRole('button', { name: 'Ajouter une plage le lundi' }).click();
  await page.getByLabel('Lundi, plage 1, ouverture').fill('08:00');
  await page.getByLabel('Lundi, plage 1, fermeture').fill('18:00');
  await page.getByLabel('Téléphone').fill('622 12 34 56');
  await page.getByRole('checkbox', { name: /J’ai compris/ }).check();
  await page.getByRole('button', { name: 'Créer ma vitrine' }).click();

  await expect(page.getByRole('heading', { name: 'Atelier Mariama' })).toBeVisible();
  await expect(page.getByText('Pas encore en ligne', { exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: /WhatsApp/ })).toHaveAttribute(
    'href',
    'https://wa.me/224622123456',
  );
  expect(postBody).toMatchObject({
    name: 'Atelier Mariama',
    trades: ['couture'],
    quartier: 'kaloum-almamya',
    location: { lat: 9.5092, lng: -13.7122 },
    opening_hours: { mon: [['08:00', '18:00']] },
  });
});

const SHOTS = process.env.SHOTS_DIR;

for (const theme of ['light', 'dark'] as const) {
  test(`métier désactivé détenu : affiché, signalé, puis retiré (${theme}, 360 px)`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    // « Broderie » n'est plus au référentiel ; la vitrine le détient encore.
    let mine = {
      ...shop,
      trades: ['couture', 'broderie'],
      trade_details: [
        ...shop.trade_details,
        { code: 'broderie', name: 'Broderie', is_active: false },
      ],
    };
    let patchBody: unknown;
    await page.route('**/api/v1/auth/otp/', (r) =>
      r.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
    );
    await page.route('**/api/v1/auth/verify/', (r) => r.fulfill({ json: tokens }));
    await page.route('**/api/v1/me/', (r) => r.fulfill({ json: profile }));
    await page.route('**/api/v1/ref/communes/', (r) => r.fulfill({ json: communes }));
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
    await page.route('**/api/v1/ref/trades/', (r) => r.fulfill({ json: trades }));
    await mockRealizations(page);
    await page.route('**/api/v1/shops/mine/', (r) => r.fulfill({ json: mine }));
    await page.route('**/api/v1/shops/7/', async (r) => {
      patchBody = r.request().postDataJSON();
      mine = { ...shop };
      await r.fulfill({ json: mine });
    });

    await page.goto('/connexion');
    await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
    await page.getByRole('button', { name: 'Recevoir le code' }).click();
    await page.getByLabel('Code reçu par SMS').fill('048213');
    await page.getByRole('button', { name: 'Se connecter' }).click();
    await page.getByRole('link', { name: 'Ma vitrine' }).click();

    const shown = page.getByRole('list', { name: 'Métiers' });
    await expect(shown.getByRole('listitem')).toHaveText(['Couture et stylisme', 'Broderie']);
    await page.getByRole('link', { name: 'Modifier ma vitrine' }).click();

    const retired = page.getByRole('checkbox', { name: 'Broderie (désactivé)' });
    await expect(retired).toBeChecked();
    expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
    // Page entière : la navigation collée en bas ne recouvre alors aucun champ.
    const height = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.setViewportSize({ width: 360, height });
    expect(await violations(page)).toEqual([]);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/metier-desactive-${theme}-360.png` });

    await retired.uncheck();
    await page.getByRole('button', { name: 'Enregistrer' }).click();
    await expect(shown.getByRole('listitem')).toHaveText(['Couture et stylisme']);
    expect(patchBody).toEqual({ trades: ['couture'] });
  });
}
