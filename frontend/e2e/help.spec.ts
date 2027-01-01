/** FE-042 : aide et contact. Aucun appel d'API, coordonnées de la configuration livrée. */
import { expect, test, type Page } from '@playwright/test';
import { brokenWords, hiddenByNav, overflow, smallTargets, smallText, violations } from './helpers';

const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

const title = (page: Page) => page.getByRole('heading', { level: 1, name: 'Aide et contact' });

async function open(page: Page, url = '/aide') {
  await page.goto(url);
  await title(page).waitFor();
  await page.evaluate(() => document.fonts.ready);
}

const openAll = (page: Page) =>
  page.evaluate(() => document.querySelectorAll('details').forEach((d) => (d.open = true)));

/** Page entière à l'écran : la navigation collée ne passe sur aucune cible pendant le contrôle. */
async function audit(page: Page) {
  const size = page.viewportSize()!;
  const height = await page.evaluate(() => document.documentElement.scrollHeight);
  await page.setViewportSize({ width: size.width, height: height + 200 });
  const found = await violations(page);
  await page.setViewportSize(size);
  return found;
}

async function fits(page: Page) {
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  expect(await brokenWords(page)).toEqual([]);
  expect(await hiddenByNav(page)).toBe(0);
}

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 1280]) {
    test(`aide ${theme} à ${width} px : repliée puis ouverte`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
      await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
      await open(page);
      await fits(page);
      expect(await smallTargets(page)).toEqual([]);
      expect(await smallText(page)).toEqual([]);
      expect(await audit(page)).toEqual([]);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/aide-${theme}-${width}.png` });
      await openAll(page);
      await fits(page);
      expect(await smallTargets(page)).toEqual([]);
      expect(await audit(page)).toEqual([]);
      if (SHOTS)
        await page.screenshot({ path: `${SHOTS}/aide-${theme}-${width}-tout.png`, fullPage: true });
    });
  }

  test(`police à 200 % à 360 px (${theme}) : rien ne déborde`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    await open(page);
    await page.addStyleTag({ content: 'html { font-size: 200%; }' });
    await fits(page);
    await openAll(page);
    await fits(page);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/aide-${theme}-200.png`, fullPage: true });
  });
}

test('au clavier : ouvrir, refermer, suivre le lien direct', async ({ page }) => {
  await open(page);
  const question = page.locator('#code-non-recu');
  const summary = question.locator('summary');
  await summary.focus();
  await page.keyboard.press('Enter');
  await expect(question).toHaveAttribute('open', '');
  await page.keyboard.press('Space');
  await expect(question).not.toHaveAttribute('open', '');
  await page.keyboard.press('Enter');
  await question.getByRole('link', { name: /Lien de cette réponse/ }).focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/aide#code-non-recu$/);
  await expect(summary).toBeFocused();
});

test('un lien direct ouvre la réponse, visible sous l’en-tête', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, '/aide#supprimer-mon-compte');
  const summary = page.locator('#supprimer-mon-compte summary');
  await expect(summary).toBeFocused();
  await expect(summary).toBeInViewport();
  const header = (await page.locator('header').first().boundingBox())!;
  expect((await summary.boundingBox())!.y).toBeGreaterThanOrEqual(header.y + header.height - 1);
});

test('depuis le bas de l’accueil : la page s’ouvre en haut', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 500 });
  await page.route('**/api/v1/ref/**', (r) => r.fulfill({ json: [] }));
  await page.goto('/');
  await page.getByRole('link', { name: 'Aide et contact' }).click();
  await expect(title(page)).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollTop)).toBe(0);
});

test('depuis la connexion', async ({ page }) => {
  await page.goto('/connexion');
  await page.getByRole('link', { name: 'Aide : code non reçu ou compte bloqué' }).click();
  await title(page).waitFor();
  await expect(page).toHaveURL(/\/aide#se-connecter$/);
});

test('aller lire l’aide pendant la saisie du code, puis y revenir', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  let asked = 0;
  await page.route('**/api/v1/auth/otp/', (r) => {
    asked++;
    return r.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } });
  });
  await page.goto('/connexion');
  await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').waitFor();
  await page.getByRole('link', { name: 'Aide : code non reçu ou compte bloqué' }).click();
  const back = page.locator('#code-non-recu').getByRole('link', { name: 'Revenir à la connexion' });
  await expect(page.locator('#code-non-recu summary')).toBeFocused();
  expect(await smallTargets(page)).toEqual([]);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/aide-retour-360.png` });
  await back.click();
  await expect(page.getByLabel('Code reçu par SMS')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Renvoyer le code' })).toBeVisible();
  expect(asked).toBe(1);
});

test('hors ligne, l’application installée la lit sans l’avoir ouverte', async ({
  page,
  context,
}) => {
  await page.goto('/vitrines');
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await context.setOffline(true);
  const api: string[] = [];
  page.on('request', (r) => r.url().includes('/api/') && api.push(r.url()));
  await open(page);
  await page.locator('#code-secret summary').click();
  await expect(page.locator('#code-secret p').first()).toBeVisible();
  expect(api).toEqual([]);
});
