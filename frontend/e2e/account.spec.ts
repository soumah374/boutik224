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

test('suppression du compte avec double confirmation', async ({ page }) => {
  let deleteCalls = 0;
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  await page.route('**/api/v1/auth/refresh/', (route) =>
    route.fulfill({
      json: { access: 'a1', refresh: 'r1', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('**/api/v1/me/consents/', (route) =>
    route.fulfill({ json: { marketing: false, marketing_updated_at: null } }),
  );
  await page.route('**/api/v1/auth/devices/', (route) =>
    route.fulfill({ json: { next: null, previous: null, results: [] } }),
  );
  await page.route('**/api/v1/me/', (route) => {
    if (route.request().method() === 'DELETE') {
      deleteCalls++;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: profile });
  });

  await page.goto('/profil');
  await page.getByRole('button', { name: 'Supprimer mon compte' }).click();
  const confirm = page.getByRole('button', { name: 'Supprimer définitivement' });
  await expect(confirm).toBeDisabled();
  expect(deleteCalls).toBe(0);
  await page.getByRole('checkbox', { name: /Je comprends/ }).check();
  await confirm.click();

  await expect(
    page.getByRole('heading', { name: 'Artisans et commerces de Conakry' }),
  ).toBeVisible();
  expect(deleteCalls).toBe(1);
  expect(await page.evaluate(() => localStorage.getItem('boutik224.refresh'))).toBeNull();
});
