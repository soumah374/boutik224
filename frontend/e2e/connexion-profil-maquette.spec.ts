import { expect, test, type Page } from '@playwright/test';
import {
  brokenWords,
  hiddenByNav,
  motifs,
  overflow,
  smallTargets,
  smallText,
  violations,
} from './helpers';

// Connexion et profil d'après la maquette : rendu réel, API simulée.
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

const profile = {
  id: 42,
  full_name: 'Mariama Diallo',
  language: 'fr',
  role: 'pro',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
};
const device = (id: string, name: string, is_current: boolean) => ({
  id,
  name,
  is_current,
  revoked: false,
  last_login_at: '2026-12-20T10:00:00Z',
  created_at: '2026-12-01T10:00:00Z',
});

async function mockApi(page: Page, name = profile.full_name) {
  await page.route('**/api/v1/auth/otp/', (route) =>
    route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  await page.route('**/api/v1/auth/refresh/', (route) =>
    route.fulfill({
      json: { access: 'a1', refresh: 'r1', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('**/api/v1/me/', (route) =>
    route.fulfill({ json: { ...profile, full_name: name } }),
  );
  await page.route('**/api/v1/me/consents/', (route) =>
    route.fulfill({ json: { marketing: false, marketing_updated_at: null } }),
  );
  await page.route('**/api/v1/auth/devices/', (route) =>
    route.fulfill({
      json: {
        next: null,
        previous: null,
        results: [device('d1', 'Chrome sur Android', true), device('d2', 'Firefox', false)],
      },
    }),
  );
}

const signIn = (page: Page) =>
  page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  // Une case à cocher se touche par toute sa ligne.
  const small = (await smallTargets(page)).filter((target) => !target.startsWith('INPUT'));
  expect(small).toEqual([]);
  expect(await smallText(page)).toEqual([]);
  expect(await hiddenByNav(page)).toBe(0);
  // axe juge ce qui est visible : fenêtre à la hauteur de la page, sinon la navigation collée en
  // bas recouvre à moitié un bouton que l'on atteint pourtant en faisant défiler.
  const size = page.viewportSize()!;
  const height = await page.evaluate(() => document.documentElement.scrollHeight + 100);
  await page.setViewportSize({ width: size.width, height });
  expect(await violations(page)).toEqual([]);
  await page.setViewportSize(size);
}

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 768, 1280]) {
    test.describe(`${theme}, ${width} px`, () => {
      test.use({ colorScheme: theme, viewport: { width, height: 740 } });

      test('connexion : numéro, erreur, puis code', async ({ page }) => {
        await mockApi(page);
        await page.goto('/connexion');
        await expect(page.getByLabel('Numéro de téléphone')).toBeVisible();
        expect(await motifs(page)).toBe(1);
        await check(page, `connexion-numero-${theme}-${width}`);

        await page.getByRole('button', { name: 'Recevoir le code' }).click();
        await expect(page.getByRole('alert')).toBeVisible();
        await check(page, `connexion-erreur-${theme}-${width}`);

        await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
        await page.getByRole('button', { name: 'Recevoir le code' }).click();
        await page.getByLabel('Code reçu par SMS').fill('0482');
        expect(await motifs(page)).toBe(1);
        await check(page, `connexion-code-${theme}-${width}`);
      });

      test('profil d’un professionnel', async ({ page }) => {
        await mockApi(page);
        await signIn(page);
        await page.goto('/profil');
        await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
        await expect(page.getByText('Chrome sur Android').first()).toBeVisible();
        expect(await motifs(page)).toBe(0);
        await check(page, `profil-${theme}-${width}`);
      });
    });
  }
}

test.describe('profil : états à 360 px', () => {
  test.use({ viewport: { width: 360, height: 740 } });

  test('chargement, erreur puis suppression du compte', async ({ page }) => {
    await mockApi(page);
    await signIn(page);
    let answer = () => {};
    const held = new Promise<void>((resolve) => (answer = resolve));
    let broken = true;
    await page.route('**/api/v1/me/', async (route) => {
      await held;
      await (broken
        ? route.fulfill({ status: 500, json: { code: 'server_error', message: 'x', details: {} } })
        : route.fulfill({ json: profile }));
    });
    await page.goto('/profil');
    await expect(page.getByRole('status', { name: /^Chargement/ }).first()).toBeVisible();
    // La liste des appareils arrive à part : la mesurer avant fausserait la hauteur de page.
    await expect(page.getByRole('button', { name: 'Déconnecter Firefox' })).toBeVisible();
    await check(page, 'profil-chargement-360');

    answer();
    const retry = page.getByRole('main').getByRole('button', { name: 'Réessayer' });
    await expect(retry).toBeVisible({ timeout: 15_000 });
    const button = (await retry.boundingBox())!;
    const card = (await page
      .getByRole('heading', { name: 'Communications' })
      .locator('xpath=..')
      .boundingBox())!;
    expect(card.y - (button.y + button.height)).toBeGreaterThanOrEqual(16);
    await check(page, 'profil-erreur-360');

    broken = false;
    await retry.click();
    await page.getByRole('button', { name: 'Supprimer mon compte' }).click();
    await expect(page.getByRole('alertdialog')).toBeVisible();
    await check(page, 'profil-suppression-360');
  });

  test('hors ligne après chargement', async ({ page, context }) => {
    await mockApi(page);
    await signIn(page);
    await page.goto('/profil');
    await expect(page.getByText('Chrome sur Android').first()).toBeVisible();
    await context.setOffline(true);
    await expect(page.getByText(/Hors ligne/).first()).toBeVisible();
    await check(page, 'profil-hors-ligne-360');
  });
});

test.describe('cas difficiles à 360 px', () => {
  test.use({ viewport: { width: 360, height: 740 } });

  test('nom très long et police agrandie à 200 % : rien ne déborde', async ({ page }) => {
    await mockApi(page, 'Mamadou-Saliou-Abdoulaye Barry-Camara de la Haute-Banlieue de Conakry');
    await signIn(page);
    await page.addInitScript(() =>
      document.addEventListener('DOMContentLoaded', () => {
        document.documentElement.style.fontSize = '200%';
      }),
    );
    await page.goto('/profil');
    await expect(page.getByText('Chrome sur Android').first()).toBeVisible();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/profil-200.png`, fullPage: true });
    expect((await overflow(page)).page).toBe(0);
    expect(await brokenWords(page)).toEqual([]);
  });

  test('connexion à 200 % : rien ne déborde', async ({ page }) => {
    await mockApi(page);
    await page.goto('/connexion');
    await page.addStyleTag({ content: 'html { font-size: 200% }' });
    await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
    expect((await overflow(page)).page).toBe(0);
    await page.getByRole('button', { name: 'Recevoir le code' }).click();
    await expect(page.getByLabel('Code reçu par SMS')).toBeVisible();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/connexion-200.png`, fullPage: true });
    expect((await overflow(page)).page).toBe(0);
    expect(await brokenWords(page)).toEqual([]);
  });
});
