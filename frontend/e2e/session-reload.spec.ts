import { expect, test, type BrowserContext, type Page } from '@playwright/test';

/**
 * Renouvellement interrompu (FE-014). API simulée : le refresh suit le script du test, le profil
 * répond toujours. La page a son horloge, pour passer le délai de grâce sans attendre.
 */
const account = {
  id: 1,
  full_name: 'Compte Alpha',
  role: 'client',
  language: 'fr',
  phone_masked: '+224 ******01',
  marketing_consent: false,
  marketing_consent_at: null,
};

async function mockApi(target: BrowserContext) {
  const state = {
    sent: [] as string[],
    online: true,
    delayMs: 0,
    running: 0,
    most: 0,
  };
  await target.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.endsWith('/auth/refresh/')) {
      const { refresh } = request.postDataJSON() as { refresh: string };
      state.sent.push(refresh);
      if (!state.online) return route.abort('connectionreset');
      state.most = Math.max(state.most, ++state.running);
      await new Promise((resolve) => setTimeout(resolve, state.delayMs));
      state.running--;
      return route.fulfill({
        json: {
          access: 'access',
          refresh: `${refresh}+`,
          access_expires_in: 900,
          refresh_expires_in: 2592000,
        },
      });
    }
    if (path.endsWith('/me/')) return route.fulfill({ json: account });
    if (path.endsWith('/me/consents/'))
      return route.fulfill({ json: { marketing: false, marketing_updated_at: null } });
    return route.fulfill({ json: { next: null, previous: null, results: [] } });
  });
  return state;
}

/** Session enregistrée avant le premier chargement seulement. */
const seed = (target: BrowserContext) =>
  target.addInitScript(() => {
    if (!sessionStorage.getItem('seeded')) {
      if (!localStorage.getItem('boutik224.refresh'))
        localStorage.setItem('boutik224.refresh', 'r0');
      sessionStorage.setItem('seeded', '1');
    }
  });

const profile = (page: Page) => page.getByRole('heading', { name: account.full_name });
const login = (page: Page) => page.getByRole('heading', { level: 1, name: 'Connexion' });
const stored = (page: Page) => page.evaluate(() => localStorage.getItem('boutik224.refresh'));
const resumeText = 'Réessayez tout de suite';
const patient = { timeout: 15_000 };

test.beforeEach(async ({ context }) => {
  await seed(context);
});

test('coupure pendant le renouvellement : la session reprend toute seule', async ({
  page,
  context,
}) => {
  const api = await mockApi(context);
  api.online = false;
  await page.goto('/profil');
  await expect.poll(() => api.sent.length).toBe(1);
  api.online = true;
  await expect(profile(page)).toBeVisible(patient);
  expect(api.sent.slice(0, 2)).toEqual(['r0', 'r0']);
});

test('réseau coupé plus longtemps : un rechargement dans le délai reprend la session', async ({
  page,
  context,
}) => {
  const api = await mockApi(context);
  api.online = false;
  await page.goto('/profil');
  await expect(page.getByRole('alert').first()).toContainText(resumeText, patient);
  expect(api.sent).toEqual(['r0', 'r0', 'r0']);
  api.online = true;
  await page.reload();
  // Le rechargement attend le créneau suivant, 8 s au plus.
  await expect(profile(page)).toBeVisible(patient);
  expect(api.sent).toEqual(['r0', 'r0', 'r0', 'r0']);
});

test('« Réessayer » pendant la coupure ne condamne pas la session', async ({ page, context }) => {
  const api = await mockApi(context);
  api.online = false;
  await page.goto('/profil');
  const alert = page.getByRole('alert').first();
  await expect(alert).toContainText(resumeText, patient);
  await page.getByRole('button', { name: 'Réessayer', exact: true }).first().click();
  await expect.poll(() => api.sent.length, patient).toBe(4);
  await expect(alert).toContainText(resumeText);
  api.online = true;
  await page.getByRole('button', { name: 'Réessayer', exact: true }).first().click();
  await expect(profile(page)).toBeVisible({ timeout: 20_000 });
  expect(api.sent).toEqual(Array(5).fill('r0'));
});

test('au-delà du délai : aucun renvoi, il faut se reconnecter', async ({ page, context }) => {
  await page.clock.install();
  const api = await mockApi(context);
  api.online = false;
  await page.goto('/profil');
  await expect(page.getByRole('alert').first()).toContainText(resumeText, patient);
  api.online = true;
  await page.clock.fastForward(60_000);
  await page.reload();
  await expect(login(page)).toBeVisible();
  await expect(page.getByText('Votre session a expiré. Reconnectez-vous.')).toBeVisible();
  expect(api.sent).toEqual(['r0', 'r0', 'r0']);
  expect(await stored(page)).toBeNull();
});

test('navigateur sans Web Locks : un seul envoi, « Se reconnecter »', async ({ page, context }) => {
  await context.addInitScript(() =>
    Object.defineProperty(navigator, 'locks', { value: undefined }),
  );
  const api = await mockApi(context);
  api.online = false;
  await page.goto('/vitrine');
  await page.getByRole('button', { name: 'Se reconnecter' }).click();
  await expect(login(page)).toBeVisible();
  expect(api.sent).toEqual(['r0']);
});

test('deux onglets ouverts ensemble : un seul envoi à la fois', async ({ page, context }) => {
  const api = await mockApi(context);
  api.delayMs = 700;
  const other = await context.newPage();
  await Promise.all([page.goto('/profil'), other.goto('/profil')]);
  await expect(profile(page)).toBeVisible(patient);
  await expect(profile(other)).toBeVisible(patient);
  expect(api.most).toBe(1);
  expect(api.sent.filter((token) => token === 'r0')).toHaveLength(1);
});
