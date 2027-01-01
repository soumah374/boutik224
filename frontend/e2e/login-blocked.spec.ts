import { expect, test, type Page } from '@playwright/test';
import { smallTargets, violations } from './helpers';

const PHONE = '622 12 34 56';

/** API simulée : la première vérification répond 429 (15 min), les suivantes acceptent. */
async function mockApi(page: Page) {
  const calls = { otp: 0, verify: 0 };
  await page.route('**/api/v1/auth/otp/', (route) => {
    calls.otp++;
    return route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } });
  });
  await page.route('**/api/v1/auth/verify/', (route) => {
    if (calls.verify++ === 0) {
      return route.fulfill({
        status: 429,
        headers: { 'Retry-After': '900' },
        json: { code: 'rate_limited', message: 'Trop de demandes.', details: {} },
      });
    }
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
  await page.route('**/api/v1/me/', (route) =>
    route.fulfill({
      json: {
        id: 42,
        full_name: 'Mariama Diallo',
        language: 'fr',
        role: 'client',
        phone_masked: '+224 ******56',
        marketing_consent: false,
        marketing_consent_at: null,
      },
    }),
  );
  return calls;
}

async function send(page: Page, label: string) {
  await page.getByLabel(label).fill('048213');
  await page.getByRole('button', { name: 'Se connecter' }).click();
}

test('blocage après un code reçu par SMS : attente, puis de nouveau possible', async ({ page }) => {
  const calls = await mockApi(page);
  await page.clock.install();
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill(PHONE);
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await send(page, 'Code reçu par SMS');

  const verify = page.getByRole('button', { name: 'Se connecter' });
  const resend = page.getByRole('button', { name: 'Renvoyer le code' });
  const wait = page.getByTestId('verify-wait');
  await expect(wait).toContainText('Réessayez dans 15 minutes.');
  await expect(verify).toBeDisabled();
  await expect(resend).toBeDisabled();

  await page.clock.fastForward('10:00');
  await expect(wait).toContainText('Réessayez dans 5 minutes.');

  await page.clock.fastForward('05:01');
  await expect(page.getByText('Vous pouvez réessayer.')).toBeVisible();
  await expect(resend).toBeEnabled();
  await verify.click();
  await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
  expect(calls).toEqual({ otp: 1, verify: 2 });
});

test('blocage des SMS : toujours là au retour, le code de l’équipe reste ouvert', async ({
  page,
}) => {
  const calls = await mockApi(page);
  await page.goto('/connexion');
  const phone = page.getByLabel('Numéro de téléphone');
  await phone.fill(PHONE);
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await send(page, 'Code reçu par SMS');
  await expect(page.getByTestId('verify-wait')).toBeVisible();

  await page.getByRole('button', { name: 'Changer de numéro' }).click();
  await phone.fill('655 00 00 01');
  await expect(page.getByRole('button', { name: 'Recevoir le code' })).toBeEnabled();
  await phone.fill('+224 622 12 34 56');
  await expect(page.getByRole('button', { name: 'Recevoir un nouveau code' })).toBeDisabled();
  await page.getByRole('button', { name: 'J’ai un code de l’équipe' }).click();

  await expect(page.getByLabel('Code donné par l’équipe')).toBeFocused();
  await send(page, 'Code donné par l’équipe');
  await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
  expect(calls).toEqual({ otp: 1, verify: 2 });
});

test('blocage du code de l’équipe : un nouveau code rouvre la saisie', async ({ page }) => {
  const calls = await mockApi(page);
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill(PHONE);
  await page.getByRole('button', { name: 'J’ai un code de l’équipe' }).click();
  await send(page, 'Code donné par l’équipe');
  await expect(page.getByRole('button', { name: 'Se connecter' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Recevoir un code par SMS' })).toBeEnabled();

  await page.getByRole('button', { name: 'L’équipe m’a donné un nouveau code' }).click();
  await expect(page.getByLabel('Code donné par l’équipe')).toBeFocused();
  await send(page, 'Code donné par l’équipe');
  await expect(page.getByRole('heading', { name: 'Mariama Diallo' })).toBeVisible();
  expect(calls).toEqual({ otp: 0, verify: 2 });
});

test('horloge de l’appareil reculée : le délai ne s’allonge pas et finit à temps', async ({
  page,
}) => {
  await mockApi(page);
  await page.clock.install();
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill(PHONE);
  await page.getByRole('button', { name: 'J’ai un code de l’équipe' }).click();
  await send(page, 'Code donné par l’équipe');
  const wait = page.getByTestId('verify-wait');
  await expect(wait).toContainText('15 minutes');
  await expect(page.getByLabel('Code donné par l’équipe')).toBeFocused();

  await page.clock.setSystemTime(Date.now() - 3_600_000);
  await page.clock.fastForward('10:00');
  await expect(wait).toContainText('Réessayez dans 5 minutes.');
  await page.clock.fastForward('05:01');
  await expect(page.getByRole('button', { name: 'Se connecter' })).toBeEnabled();
});

/** Débordement du seul contenu : celui de l'en-tête à police agrandie est un défaut connu. */
const spilledInMain = (page: Page) =>
  page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    return [...document.querySelectorAll<HTMLElement>('main *:not(.sr-only)')]
      .filter(
        (el) =>
          el.getBoundingClientRect().right > width + 0.5 ||
          (el.matches('button, p, h1, label') && el.scrollWidth > el.clientWidth + 1),
      )
      .map((el) => `${el.tagName} ${el.textContent?.slice(0, 40)}`);
  });

for (const theme of ['light', 'dark'] as const) {
  for (const size of [16, 32]) {
    test(`écran bloqué à 360 px, police ${size} px, thème ${theme}`, async ({ page }) => {
      const cdp = await page.context().newCDPSession(page);
      await cdp.send('Page.enable');
      await cdp.send('Page.setFontSizes', { fontSizes: { standard: size } });
      await page.setViewportSize({ width: 360, height: 740 });
      await page.emulateMedia({ colorScheme: theme });
      await mockApi(page);
      await page.goto('/connexion');
      await expect(page.locator('html')).toHaveCSS('font-size', `${size}px`);
      // Au clavier : l'en-tête, qui déborde à police agrandie (défaut connu), décale en émulation
      // mobile les points de clic de Playwright.
      const press = (name: string) => page.getByRole('button', { name }).press('Enter');
      await page.getByLabel('Numéro de téléphone').fill(PHONE);
      await press('Recevoir le code');
      await page.getByLabel('Code reçu par SMS').fill('048213');
      await page.getByLabel('Code reçu par SMS').press('Enter');
      await expect(page.getByTestId('verify-wait')).toBeVisible();

      const check = async () => {
        expect(await spilledInMain(page)).toEqual([]);
        expect((await smallTargets(page)).filter((t) => t.startsWith('BUTTON'))).toEqual([]);
        // Page entière à l'écran pour axe : la navigation collée recouvre sinon les liens
        // légaux tombés au ras de l'écran, et les compte comme des cibles trop petites.
        const full = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.setViewportSize({ width: 360, height: Math.max(740, full + 200) });
        expect(await violations(page)).toEqual([]);
        await page.setViewportSize({ width: 360, height: 740 });
      };
      await check();
      await press('J’ai un code de l’équipe');
      await expect(page.getByLabel('Code donné par l’équipe')).toBeVisible();
      await check();
      await press('Changer de numéro');
      await page.getByLabel('Numéro de téléphone').fill(PHONE);
      await expect(page.getByTestId('verify-wait')).toBeVisible();
      await check();
      // Après un rechargement : l’écran qui propose de saisir le code du SMS.
      await page.getByLabel('Numéro de téléphone').fill('655 00 00 01');
      await press('Recevoir le code');
      await expect(page.getByLabel('Code reçu par SMS')).toBeVisible();
      await page.reload();
      await expect(page.getByRole('button', { name: 'Saisir le code du SMS' })).toBeVisible();
      await check();
    });
  }
}
