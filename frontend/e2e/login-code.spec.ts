import { expect, test, type Page } from '@playwright/test';

const PHONE = '622 12 34 56';

/** API simulée : la demande de SMS répond 503, la vérification accepte le code. */
async function mockApi(page: Page) {
  const calls = { otp: 0, verify: [] as Record<string, string>[], urls: [] as string[] };
  page.on('request', (request) => calls.urls.push(request.url()));
  await page.route('**/api/v1/auth/otp/', (route) => {
    calls.otp++;
    return route.fulfill({
      status: 503,
      json: { code: 'otp_unavailable', message: 'Indisponible.', details: {} },
    });
  });
  await page.route('**/api/v1/auth/verify/', (route) => {
    calls.verify.push(route.request().postDataJSON());
    return route.fulfill({
      json: {
        access: 'a1',
        refresh: 'r1',
        access_expires_in: 900,
        refresh_expires_in: 2592000,
        is_new_user: false,
      },
    });
  });
  await page.route('**/api/v1/me/', (route) =>
    route.fulfill({
      json: {
        id: 42,
        full_name: 'Mariama Diallo',
        language: 'fr',
        role: 'client',
        phone_masked: '+224 ******56',
        marketing_consent: false,
        marketing_consent_at: null,
      },
    }),
  );
  return calls;
}

async function enterCode(page: Page) {
  await page.getByRole('button', { name: 'J’ai un code de l’équipe' }).click();
  await expect(page.getByLabel('Code donné par l’équipe')).toBeFocused();
  await page.getByLabel('Code donné par l’équipe').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
  await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
}

test('SMS en échec (503), « J’ai un code de l’équipe », puis connexion', async ({ page }) => {
  const calls = await mockApi(page);
  const logs: string[] = [];
  page.on('console', (message) => logs.push(message.text()));
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill(PHONE);
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await expect(page.getByRole('alert')).toContainText('momentanément impossible');
  await expect(page.getByRole('button', { name: 'J’ai un code de l’équipe' })).toBeInViewport();

  await enterCode(page);

  // La seule demande de SMS est celle qui a échoué, avant « J’ai un code de l’équipe ».
  expect(calls.otp).toBe(1);
  expect(calls.verify).toEqual([expect.objectContaining({ phone: PHONE, code: '048213' })]);
  // Le code de l’équipe part sans identifiant de demande.
  expect(calls.verify[0]).not.toHaveProperty('challenge_id');
  const exposed = decodeURIComponent([...calls.urls, page.url(), ...logs].join(' '));
  expect(exposed).not.toContain('048213');
  expect(exposed.replace(/\s/g, '')).not.toContain(PHONE.replace(/\s/g, ''));
});

test('« J’ai un code de l’équipe » directement : aucun appel à /auth/otp/', async ({ page }) => {
  const calls = await mockApi(page);
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill(PHONE);

  await enterCode(page);

  expect(calls.otp).toBe(0);
});
