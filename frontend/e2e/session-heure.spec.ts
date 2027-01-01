/**
 * FE-049-a : après un renouvellement resté sans réponse, une heure reculée puis un rechargement ne
 * font pas repartir le jeton. Vérifie dans un vrai navigateur que le départ de la page est vu.
 */
import { expect, test, type Page } from '@playwright/test';

/** `Date.now` réglable, comme l'heure du téléphone ; le réglage survit au rechargement. */
async function settableClock(page: Page) {
  await page.addInitScript(() => {
    const now = Date.now.bind(Date);
    Date.now = () => now() + Number(sessionStorage.getItem('e2e.offset') ?? 0);
    if (!sessionStorage.getItem('e2e.started')) {
      sessionStorage.setItem('e2e.started', '1');
      localStorage.setItem('boutik224.refresh', 'r1');
    }
  });
}

async function cutRefresh(page: Page) {
  const sends: string[] = [];
  await page.route('**/api/v1/auth/refresh/', (route) => {
    sends.push(route.request().postData() ?? '');
    return route.abort();
  });
  await page.goto('/profil');
  // Les trois envois d'une demande : à 0, 1 et 4 s.
  await expect.poll(() => sends.length, { timeout: 15_000 }).toBe(3);
  await expect(page.getByRole('button', { name: 'Réessayer' }).first()).toBeVisible();
  return sends;
}

test('heure stable : après rechargement, le jeton repart', async ({ page }) => {
  await settableClock(page);
  const sends = await cutRefresh(page);
  await page.reload();
  await expect.poll(() => sends.length, { timeout: 15_000 }).toBeGreaterThan(3);
});

test('heure reculée puis rechargement : aucun envoi, reconnexion demandée', async ({ page }) => {
  await settableClock(page);
  const sends = await cutRefresh(page);
  // Assez loin du dernier envoi pour que lui seul ne trahisse pas le recul : il faut le regard
  // porté au départ de la page.
  await page.waitForTimeout(6_000);
  await page.evaluate(() => sessionStorage.setItem('e2e.offset', '-3000'));
  await page.reload();
  await expect(page.getByRole('heading', { level: 1, name: 'Connexion' })).toBeVisible();
  expect(sends).toHaveLength(3);
});
