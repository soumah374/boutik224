import { expect, test } from '@playwright/test';

// Le service worker servirait le fichier depuis son cache : on le bloque pour simuler la coupure.
test.use({ serviceWorkers: 'block' });

test('page impossible à télécharger : message, puis « Réessayer » recharge', async ({ page }) => {
  await page.route(/\/assets\/LoginPage-.*\.js$/, (route) => route.abort());
  await page.goto('/connexion');
  await expect(page.getByRole('alert')).toContainText('Impossible d’afficher la page');

  await page.unroute(/\/assets\/LoginPage-.*\.js$/);
  await page.getByRole('button', { name: 'Réessayer' }).click();
  await expect(page.getByLabel('Numéro de téléphone')).toBeVisible();
});
