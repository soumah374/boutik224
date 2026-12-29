import { expect, test, type Page } from '@playwright/test';

/** API simulée à deux comptes : la réponse dépend du jeton présenté. */
const PROD = 'http://localhost:4173';

const account = (id: number, full_name: string, role: string) => ({
  id,
  full_name,
  role,
  language: 'fr',
  phone_masked: `+224 ******0${id}`,
  marketing_consent: false,
  marketing_consent_at: null,
});
const A = account(1, 'Compte Alpha', 'pro');
const B = account(2, 'Compte Bravo', 'client');
const pair = (who: string) => ({
  access: `access-${who}`,
  refresh: `refresh-${who}`,
  access_expires_in: 900,
  refresh_expires_in: 2592000,
  is_new_user: false,
});

async function mockApi(page: Page) {
  const state = { expired: false, next: 'a', meDelay: 0, meStatus: 200 };
  await page.context().route('**/api/v1/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const who = request.headers()['authorization'] === 'Bearer access-b' ? 'b' : 'a';
    const refuse = (code: string) =>
      route.fulfill({ status: 401, json: { code, message: 'x', details: {} } });
    if (path.endsWith('/auth/otp/'))
      return route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } });
    if (path.endsWith('/auth/verify/')) return route.fulfill({ json: pair(state.next) });
    if (path.endsWith('/auth/refresh/')) {
      const { refresh } = request.postDataJSON() as { refresh: string };
      if (state.expired && refresh.startsWith('refresh-a')) return refuse('invalid_token');
      return route.fulfill({ json: pair(refresh.slice('refresh-'.length)) });
    }
    if (path.includes('/ref/')) return route.fulfill({ json: [] });
    if (state.expired && who === 'a') return refuse('invalid_token');
    if (path.endsWith('/me/')) {
      await new Promise((resolve) => setTimeout(resolve, state.meDelay));
      if (state.meStatus !== 200)
        return route.fulfill({
          status: state.meStatus,
          json: { code: 'server_error', message: 'x', details: {} },
        });
      return route.fulfill({ json: who === 'a' ? A : B });
    }
    if (path.endsWith('/me/consents/'))
      return route.fulfill({ json: { marketing: false, marketing_updated_at: null } });
    if (path.endsWith('/auth/devices/'))
      return route.fulfill({ json: { next: null, previous: null, results: [] } });
    return route.fulfill({
      status: 404,
      json: { code: 'not_found', message: 'x', details: {} },
    });
  });
  return state;
}

async function signIn(page: Page) {
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
}

const vitrine = (page: Page) => page.getByRole('navigation').getByRole('link', { name: 'Vitrine' });
const heading = (page: Page, name: string) => page.getByRole('heading', { name });

test('même onglet : après la session expirée de A, B ne voit rien de A', async ({ page }) => {
  const api = await mockApi(page);
  await page.goto(`${PROD}/connexion`);
  await signIn(page);
  await expect(heading(page, A.full_name)).toBeVisible();
  await expect(vitrine(page)).toHaveAttribute('href', '/vitrine');

  api.expired = true;
  await page.getByRole('button', { name: 'Enregistrer' }).click();
  await expect(heading(page, 'Connexion')).toBeVisible();
  await expect(vitrine(page)).toHaveAttribute('href', '/vitrines');

  api.next = 'b';
  api.meDelay = 500;
  await signIn(page);
  // Pendant que le profil de B arrive, rien du précédent.
  await expect(page.getByRole('button', { name: 'Se déconnecter' })).toBeVisible();
  await expect(page.getByText(A.full_name)).toHaveCount(0);
  await expect(heading(page, B.full_name)).toBeVisible();
  await expect(page.getByText(A.phone_masked)).toHaveCount(0);
  await expect(vitrine(page)).toHaveAttribute('href', '/vitrines');
});

test('deux onglets : la connexion de B dans l’un fait passer l’autre à B', async ({
  page,
  context,
}) => {
  const api = await mockApi(page);
  await page.goto(`${PROD}/connexion`);
  await signIn(page);
  await expect(heading(page, A.full_name)).toBeVisible();

  api.next = 'b';
  const other = await context.newPage();
  // Connecté, pas de formulaire (FE-015) : pour changer de compte, on se déconnecte.
  await other.goto(`${PROD}/connexion`);
  await expect(heading(other, A.full_name)).toBeVisible();
  await other.getByRole('button', { name: 'Se déconnecter' }).click();
  await expect(heading(page, 'Connexion')).toBeVisible();
  await other.goto(`${PROD}/connexion`);
  await signIn(other);
  await expect(heading(other, B.full_name)).toBeVisible();

  await expect(heading(page, B.full_name)).toBeVisible();
  await expect(page.getByText(A.full_name)).toHaveCount(0);
  await other.getByRole('button', { name: 'Se déconnecter' }).click();
  await expect(heading(page, 'Connexion')).toBeVisible();
  await expect(page.getByText(B.full_name)).toHaveCount(0);
});

test('deux onglets : A remplacé directement par B dans l’un, l’autre passe à B', async ({
  page,
  context,
}) => {
  await mockApi(page);
  await page.goto(`${PROD}/connexion`);
  // Second onglet : B a envoyé son code, la réponse tarde.
  const other = await context.newPage();
  let answer = () => {};
  const held = new Promise<void>((resolve) => (answer = resolve));
  await other.route('**/auth/verify/', async (route) => {
    await held;
    await route.fulfill({ json: pair('b') });
  });
  await other.goto(`${PROD}/connexion`);
  await signIn(other);
  await signIn(page);
  await expect(heading(page, A.full_name)).toBeVisible();

  // Aucune déconnexion entre A et B.
  answer();
  await expect(heading(other, B.full_name)).toBeVisible();
  await expect(heading(page, B.full_name)).toBeVisible();
  await expect(page.getByText(A.full_name)).toHaveCount(0);
  await expect(page.getByText(A.phone_masked)).toHaveCount(0);
  await expect(vitrine(page)).toHaveAttribute('href', '/vitrines');
});

test('« Ma vitrine » avant le rôle : un seul « Retour » quitte les vitrines', async ({ page }) => {
  const api = await mockApi(page);
  api.meStatus = 500;
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'refresh-a'));
  await page.goto(`${PROD}/`);
  await vitrine(page).click();
  await page.getByRole('main').getByRole('link', { name: 'Ma vitrine' }).click();
  await expect(page).toHaveURL(`${PROD}/vitrine`);
  await page.goBack();
  await expect(page).toHaveURL(`${PROD}/`);
});
