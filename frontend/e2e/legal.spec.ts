/** FE-043 : conditions, confidentialité et demande d'accord. API simulée. */
import { writeFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { LEGAL } from '../src/config/legal';
import { brokenWords, hiddenByNav, overflow, smallTargets, violations } from './helpers';

const SHOTS = process.env.SHOTS_DIR;
const DEMO = 'http://localhost:4174';
test.use({ deviceScaleFactor: 1 });

const PAGES = [
  { path: '/conditions', title: 'Conditions d’utilisation', document: LEGAL.documents.terms },
  {
    path: '/confidentialite',
    title: 'Politique de confidentialité',
    document: LEGAL.documents.privacy,
  },
];

const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name });
// Le bandeau, pas le rappel réservé à l'impression.
const banner = (page: Page) => page.getByRole('note').getByText('Projet, non validé');

async function open(page: Page, path: string, title: string) {
  await page.goto(path);
  await heading(page, title).waitFor();
  await page.evaluate(() => document.fonts.ready);
}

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

const shot = async (page: Page, name: string, fullPage = false) => {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage });
};

for (const { path, title, document } of PAGES) {
  const slug = path.slice(1);
  for (const theme of ['light', 'dark'] as const) {
    for (const width of [360, 1280]) {
      test(`${slug} ${theme} à ${width} px`, async ({ page }) => {
        await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
        await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
        await open(page, path, title);
        await expect(banner(page)).toBeVisible({ visible: !document.validated });
        await fits(page);
        expect(await smallTargets(page)).toEqual([]);
        expect(await audit(page)).toEqual([]);
        await shot(page, `${slug}-${theme}-${width}`);
        await shot(page, `${slug}-${theme}-${width}-tout`, true);
      });
    }

    test(`${slug} ${theme} à 360 px, police à 200 % : rien ne déborde`, async ({ page }) => {
      await page.setViewportSize({ width: 360, height: 740 });
      await page.emulateMedia({ colorScheme: theme });
      await open(page, path, title);
      await page.addStyleTag({ content: 'html { font-size: 200%; }' });
      await fits(page);
      await shot(page, `${slug}-${theme}-200`);
      await shot(page, `${slug}-${theme}-200-tout`, true);
    });
  }

  test(`${slug} à l’impression : chaque page porte « Projet », rien ne recouvre le texte`, async ({
    page,
  }) => {
    await open(page, path, title);
    await page.emulateMedia({ media: 'print' });
    await expect(banner(page)).toBeVisible({ visible: !document.validated });
    await expect(page.getByRole('link', { name: 'Aller au contenu' })).toBeHidden();
    await expect(page.getByRole('contentinfo')).toHaveCount(0);
    // L'en-tête et la navigation de l'application, ainsi que le sommaire, ne sont pas imprimés. Le
    // rôle ne suffirait pas : un élément masqué en sort, absent ou non.
    for (const chrome of ['header', 'nav']) {
      const found = page.locator(chrome);
      expect(await found.count()).toBeGreaterThan(0);
      for (const element of await found.all()) await expect(element).toBeHidden();
    }
    // Rien de posé par-dessus le texte : aucun élément visible hors du fil de la page.
    const floating = await page.evaluate(() =>
      [...window.document.body.querySelectorAll<HTMLElement>('*')]
        .filter((el) => el.checkVisibility({ visibilityProperty: true }))
        .filter((el) => ['fixed', 'sticky', 'absolute'].includes(getComputedStyle(el).position))
        .map((el) => `${el.tagName} ${el.textContent?.slice(0, 40)}`),
    );
    expect(floating).toEqual([]);
    // Un en-tête de tableau : le navigateur le répète et lui réserve sa place sur chaque page.
    const stamp = page.getByTestId('print-stamp');
    await expect(stamp).toHaveText('Projet, non validé');
    await expect(stamp).toHaveCSS('display', 'table-header-group');
    const pdf = await page.pdf({ format: 'A4' });
    expect(pdf.toString('latin1').match(/\/Type \/Page\b/g)!.length).toBeGreaterThan(1);
    if (SHOTS) writeFileSync(`${SHOTS}/${slug}.pdf`, pdf);
  });
}

test('un lien du sommaire mène à la partie, visible sous l’en-tête', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, '/confidentialite', 'Politique de confidentialité');
  await page.getByRole('link', { name: 'Combien de temps' }).press('Enter');
  const section = page.getByRole('heading', { level: 2, name: 'Combien de temps' });
  await expect(section).toBeFocused();
  await expect(section).toBeInViewport();
});

for (const theme of ['light', 'dark'] as const) {
  test(`pied de page public ${theme} à 360 px`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    await page.goto('/vitrines');
    const footer = page.getByRole('contentinfo');
    await footer.scrollIntoViewIfNeeded();
    await fits(page);
    await shot(page, `pied-${theme}-360`, true);
    await footer.getByRole('link', { name: 'Confidentialité' }).click();
    await expect(heading(page, 'Politique de confidentialité')).toBeFocused();
  });

  test(`connexion avec les liens ${theme} à 360 px et 200 %`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    await page.goto('/connexion');
    await page.getByRole('link', { name: 'Conditions d’utilisation' }).waitFor();
    await fits(page);
    await shot(page, `connexion-${theme}-360`, true);
    await page.addStyleTag({ content: 'html { font-size: 200%; }' });
    await fits(page);
    await shot(page, `connexion-${theme}-200`, true);
  });
}

test('hors ligne, l’application installée lit les deux textes sans les avoir ouverts', async ({
  page,
  context,
}) => {
  await page.goto('/vitrines');
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload();
  await context.setOffline(true);
  const api: string[] = [];
  page.on('request', (r) => r.url().includes('/api/') && api.push(r.url()));
  for (const { path, title } of PAGES) await open(page, path, title);
  expect(api).toEqual([]);
});

// ---------------------------------------------------------------------------- demande d'accord
type Pending = { document: 'terms' | 'privacy'; version: string };
const BOTH: Pending[] = [
  { document: 'terms', version: LEGAL.documents.terms.version },
  { document: 'privacy', version: LEGAL.documents.privacy.version },
];
const BOX = 'J’accepte les conditions d’utilisation et la politique de confidentialité.';

/** La case se touche par son libellé : c'est lui qui est mesuré. */
const targets = async (page: Page) =>
  (await smallTargets(page)).filter((found) => found !== 'INPUT ');

/** Un serveur qui attend un accord ; la première réponse peut se perdre. */
async function mockApi(page: Page, pending = BOTH, lost = false) {
  const state = { pending, sent: [] as unknown[] };
  const legal = () => ({ published: true, pending: state.pending });
  await page.route('**/api/v1/auth/otp/', (r) =>
    r.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } }),
  );
  await page.route('**/api/v1/auth/verify/', (r) =>
    r.fulfill({
      json: {
        access: 'a1',
        refresh: 'r1',
        access_expires_in: 900,
        refresh_expires_in: 2592000,
        is_new_user: true,
      },
    }),
  );
  await page.route('**/api/v1/auth/refresh/', (r) =>
    r.fulfill({
      json: {
        access: 'a2',
        refresh: 'r2',
        access_expires_in: 900,
        refresh_expires_in: 2592000,
        is_new_user: false,
      },
    }),
  );
  await page.route('**/api/v1/me/', (r) =>
    r.fulfill({
      json: {
        id: 42,
        full_name: 'Mariama Diallo',
        language: 'fr',
        role: 'client',
        phone_masked: '+224 ******56',
        marketing_consent: false,
        marketing_consent_at: null,
        legal: legal(),
      },
    }),
  );
  await page.route('**/api/v1/me/legal-acceptances/', (r) => {
    state.sent.push(r.request().postDataJSON());
    state.pending = [];
    return lost ? r.abort() : r.fulfill({ json: legal() });
  });
  await page.route('**/api/v1/me/consents/', (r) =>
    r.fulfill({ json: { marketing: false, marketing_updated_at: null } }),
  );
  await page.route('**/api/v1/auth/devices/', (r) =>
    r.fulfill({ json: { next: null, previous: null, results: [] } }),
  );
  await page.route('**/api/v1/shops/mine/', (r) =>
    r.fulfill({ status: 404, json: { code: 'not_found', message: '', details: {} } }),
  );
  return state;
}

/** Version de démonstration seulement : les textes y sont tenus pour validés. */
const preview = (page: Page) =>
  page.addInitScript(() => {
    (window as { __LEGAL_PREVIEW__?: boolean }).__LEGAL_PREVIEW__ = true;
  });

async function logIn(page: Page, origin = '') {
  await page.goto(`${origin}/connexion`);
  await page.getByLabel('Numéro de téléphone').fill('620000000');
  await page.getByRole('button', { name: 'Recevoir le code' }).click();
  await page.getByLabel('Code reçu par SMS').fill('123456');
  await page.getByRole('button', { name: 'Se connecter' }).click();
}

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 1280]) {
    test(`connexion, accord puis profil, ${theme} à ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width === 360 ? 740 : 800 });
      await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
      await preview(page);
      const api = await mockApi(page);
      await logIn(page, DEMO);
      await expect(heading(page, 'Avant de continuer')).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await fits(page);
      expect(await targets(page)).toEqual([]);
      const label = (await page.getByText(BOX).boundingBox())!;
      expect(label.height).toBeGreaterThanOrEqual(47.5);
      expect(await audit(page)).toEqual([]);
      await shot(page, `accord-${theme}-${width}`);
      await shot(page, `accord-${theme}-${width}-tout`, true);
      await page.getByRole('button', { name: 'Aller à mon accord' }).press('Enter');
      const box = page.getByRole('checkbox', { name: BOX });
      await expect(box).toBeFocused();
      await expect(box).not.toBeChecked();
      await page.keyboard.press('Space');
      await shot(page, `accord-case-${theme}-${width}`);
      await page.getByRole('button', { name: 'Accepter et continuer' }).press('Enter');
      await expect(heading(page, 'Mariama Diallo')).toBeVisible();
      expect(api.sent).toEqual([
        { terms_version: BOTH[0]!.version, privacy_version: BOTH[1]!.version },
      ]);
    });
  }

  test(`accord ${theme} à 360 px, police à 200 % : rien ne déborde`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    await preview(page);
    await mockApi(page);
    await logIn(page, DEMO);
    await heading(page, 'Avant de continuer').waitFor();
    await page.addStyleTag({ content: 'html { font-size: 200%; }' });
    await fits(page);
    await shot(page, `accord-${theme}-200`);
    await page.getByRole('button', { name: 'Accepter et continuer' }).click();
    await expect(page.getByText('Cochez la case pour continuer.')).toBeVisible();
    await page.getByRole('button', { name: 'Supprimer mon compte' }).click();
    await fits(page);
    await shot(page, `accord-${theme}-200-sortie`);
  });

  test(`mise à jour proposée, ${theme} à 360 px`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.emulateMedia({ colorScheme: theme });
    const api = await mockApi(page, [{ document: 'terms', version: '2099-01-01' }]);
    await logIn(page);
    await expect(heading(page, 'Mettez l’application à jour')).toBeVisible();
    await expect(page.getByRole('checkbox')).toHaveCount(0);
    await fits(page);
    expect(await audit(page)).toEqual([]);
    await shot(page, `mise-a-jour-${theme}-360`, true);
    // La page se recharge avec la même version : même message, sans boucle.
    await expect(page.getByRole('button', { name: 'Continuer pour le moment' })).toBeVisible();
    const reloaded = page.waitForEvent('load');
    await page.getByRole('button', { name: 'Mettre à jour' }).click();
    await reloaded;
    await expect(heading(page, 'Mettez l’application à jour')).toBeVisible();
    expect(api.sent).toEqual([]);
    await page.getByRole('button', { name: 'Continuer pour le moment' }).click();
    await expect(heading(page, 'Mariama Diallo')).toBeVisible();
    expect(api.sent).toEqual([]);
  });
}

test('réponse perdue : le profil relu confirme l’accord', async ({ page }) => {
  await preview(page);
  const api = await mockApi(page, BOTH, true);
  await logIn(page, DEMO);
  await page.getByRole('checkbox', { name: BOX }).check();
  await page.getByRole('button', { name: 'Accepter et continuer' }).click();
  await expect(heading(page, 'Mariama Diallo')).toBeVisible();
  expect(api.sent).toHaveLength(1);
});
