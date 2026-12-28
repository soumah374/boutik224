import { expect, test } from '@playwright/test';

/** Vrai navigateur, réseau lent : le code de la page suivante tarde, l'accueil reste affiché. */
test.use({ serviceWorkers: 'block' });

test('une position arrivée après avoir quitté l’accueil ne ramène pas en arrière', async ({
  page,
}) => {
  await page.addInitScript(() => {
    navigator.geolocation.getCurrentPosition = (ok) => {
      (window as unknown as { give: () => void }).give = () =>
        ok({
          coords: { latitude: 9.5049, longitude: -13.7151, accuracy: 30 },
        } as GeolocationPosition);
    };
  });
  await page.route('**/api/v1/ref/communes/', (route) =>
    route.fulfill({
      json: [
        {
          code: 'kaloum',
          name: 'Kaloum',
          centroid: { lat: 9.509, lng: -13.712 },
          quartiers: [
            { code: 'kaloum-boulbinet', name: 'Boulbinet', centroid: { lat: 9.505, lng: -13.715 } },
          ],
        },
      ],
    }),
  );
  await page.route('**/api/v1/ref/trades/', (route) => route.fulfill({ json: [] }));
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/assets/CardsPage-*.js', async (route) => {
    await held;
    await route.continue();
  });

  await page.goto('/');
  await page.getByRole('button', { name: 'Près de chez moi' }).click();
  await page.getByRole('link', { name: 'Mes cartes' }).first().click();
  await expect(page).toHaveURL(/\/cartes$/);
  // L'accueil attend toujours le code de la page demandée.
  await expect(page.getByRole('heading', { name: 'Votre quartier' })).toBeVisible();
  await page.evaluate(() => (window as unknown as { give: () => void }).give());
  release();
  await expect(page.getByRole('heading', { name: /cartes de fidélité/ })).toBeVisible();
  await expect(page).toHaveURL(/\/cartes$/);
});

test('connexion quittée puis retrouvée avant la réponse : on arrive au profil', async ({
  page,
}) => {
  await page.route('**/api/v1/auth/otp/', (route) =>
    route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route('**/api/v1/auth/verify/', async (route) => {
    await held;
    await route.fulfill({ json: { access: 'a', refresh: 'r' } });
  });
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
  await page.getByRole('link', { name: 'Mes cartes' }).first().click();
  // La page des cartes affichée : celle qui a envoyé le code a disparu.
  await expect(page.getByRole('heading', { name: /cartes de fidélité/ })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/connexion$/);
  release();
  await expect(page).toHaveURL(/\/profil$/);
});
