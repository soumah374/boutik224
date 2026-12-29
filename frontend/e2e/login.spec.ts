import { expect, test } from '@playwright/test';

const profile = {
  id: 42,
  full_name: 'Mariama Diallo',
  language: 'fr',
  role: 'client',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
};

test('connexion par code SMS puis profil, déconnexion', async ({ page }) => {
  let verifyBody: Record<string, string> = {};
  await page.route('**/api/v1/auth/otp/', (route) =>
    route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  await page.route('**/api/v1/auth/verify/', (route) => {
    verifyBody = route.request().postDataJSON();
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
  await page.route('**/api/v1/me/', (route) => route.fulfill({ json: profile }));
  await page.route('**/api/v1/auth/logout/', (route) => route.fulfill({ status: 204 }));

  await page.goto('/profil');
  await expect(page.getByRole('heading', { name: 'Connexion' })).toBeVisible();

  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();

  await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
  expect(verifyBody.challenge_id).toBe('demande-e2e');
  expect(verifyBody.device_id).toMatch(/^[0-9a-f-]{36}$/);

  await page.getByRole('button', { name: 'Se déconnecter' }).click();
  await expect(
    page.getByRole('heading', { name: 'Artisans et commerces de Conakry' }),
  ).toBeVisible();
});

test('rechargement pendant la lecture du SMS : numéro ressaisi, sans nouveau SMS', async ({
  page,
}) => {
  let otp = 0;
  let verifyBody: Record<string, string> = {};
  await page.route('**/api/v1/auth/otp/', (route) => {
    otp++;
    return route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } });
  });
  await page.route('**/api/v1/auth/verify/', (route) => {
    verifyBody = route.request().postDataJSON();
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
  await page.route('**/api/v1/me/', (route) => route.fulfill({ json: profile }));
  const stored = () => page.evaluate(() => JSON.stringify({ ...sessionStorage }));

  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await expect(page.getByLabel('Code reçu par SMS')).toBeVisible();
  await page.reload();

  expect(await stored()).toContain('demande-e2e');
  expect((await stored()).replace(/\s/g, '')).not.toContain('622123456');
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Saisir le code du SMS' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();

  await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
  expect(otp).toBe(1);
  expect(verifyBody.challenge_id).toBe('demande-e2e');
  expect(await stored()).not.toContain('demande-e2e');
});
