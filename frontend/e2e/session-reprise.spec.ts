/**
 * FE-014 : un renouvellement resté sans réponse est repris après un rechargement, dans un vrai
 * navigateur.
 */
import { expect, test } from '@playwright/test';

test('après rechargement, le jeton resté sans réponse repart', async ({ page }) => {
  await page.addInitScript(() => {
    if (!sessionStorage.getItem('e2e.started')) {
      sessionStorage.setItem('e2e.started', '1');
      localStorage.setItem('boutik224.refresh', 'r1');
    }
  });
  let sends = 0;
  await page.route('**/api/v1/auth/refresh/', (route) => {
    sends++;
    return route.abort();
  });
  await page.goto('/profil');
  // Les trois envois d'une demande : à 0, 1 et 4 s.
  await expect.poll(() => sends, { timeout: 15_000 }).toBe(3);
  await expect(page.getByRole('button', { name: 'Réessayer' }).first()).toBeVisible();
  await page.reload();
  await expect.poll(() => sends, { timeout: 15_000 }).toBeGreaterThan(3);
});
