import { expect, test } from '@playwright/test';

test('rechargement avec un refresh coupé : le jeton n’est envoyé qu’une fois', async ({ page }) => {
  const sent: unknown[] = [];
  await page.route('**/api/v1/auth/refresh/', (route) => {
    sent.push(route.request().postDataJSON());
    return route.abort('connectionreset');
  });
  await page.addInitScript(() => {
    // Seulement au premier chargement : le rechargement garde ce que l'application a écrit.
    if (!sessionStorage.getItem('seeded')) {
      localStorage.setItem('boutik224.refresh', 'r0');
      sessionStorage.setItem('seeded', '1');
    }
  });

  await page.goto('/profil');
  await expect(page.getByRole('alert').first()).toContainText('Pas de connexion');
  await page.reload();
  await expect(page.getByRole('heading', { level: 1, name: 'Connexion' })).toBeVisible();
  await expect(page.getByText('Votre session a expiré. Reconnectez-vous.')).toBeVisible();
  expect(sent).toEqual([{ refresh: 'r0' }]);
});
