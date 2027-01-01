import { expect, test, type Page } from '@playwright/test';
import {
  mockRealizations,
  brokenWords,
  hiddenByNav,
  motifs,
  overflow,
  smallTargets,
  smallText,
  violations,
} from './helpers';

// « Vitrines », « Ma vitrine » et son formulaire dans le langage de la maquette : API simulée.
const SHOTS = process.env.SHOTS_DIR;
test.use({ deviceScaleFactor: 1 });

const LONG = 'Établissements Mamadou-Saliou Barry et Frères, couture et broderie de Haute-Banlieue';
const profile = {
  id: 42,
  full_name: 'Mariama Diallo',
  language: 'fr',
  role: 'pro',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
};
const names = [
  'Couture et stylisme',
  'Coiffure',
  'Menuiserie',
  'Maçonnerie',
  'Soudure',
  'Mécanique',
];
const trades = names.map((name, i) => ({ code: `t${i}`, name }));
const place = { code: 'kaloum-almamya', name: 'Almamya', centroid: { lat: 9.5, lng: -13.7 } };
const communes = [
  { code: 'kaloum', name: 'Kaloum', centroid: { lat: 9.5, lng: -13.7 }, quartiers: [place] },
];
const shop = {
  id: 7,
  name: 'Atelier Mariama',
  description:
    'Couture sur mesure et retouches, avec un essai avant chaque finition.\n\nMariama vous accueille dans son atelier près du marché.',
  status: 'active',
  trades: ['t0', 't1'],
  quartier: { code: place.code, name: place.name },
  commune: { code: 'kaloum', name: 'Kaloum' },
  location: { lat: 9.5092, lng: -13.7122 },
  opening_hours: {
    mon: [
      ['08:00', '12:30'],
      ['14:00', '18:00'],
    ],
  },
  phone: '+224622123456',
  whatsapp_url: 'https://wa.me/224622123456',
  photos: [],
};

async function open(page: Page, path: string, mine: object | null = shop) {
  await page.route('**/api/v1/auth/refresh/', (route) =>
    route.fulfill({
      json: { access: 'a1', refresh: 'r1', access_expires_in: 900, refresh_expires_in: 2592000 },
    }),
  );
  await page.route('**/api/v1/me/', (route) => route.fulfill({ json: profile }));
  await page.route('**/api/v1/ref/communes/', (route) => route.fulfill({ json: communes }));
  // Aucun texte publié : la version de l'information publique est lue à l'envoi (FE-043).
  await page.route('**/api/v1/legal/', (r) =>
    r.fulfill({
      json: {
        published: false,
        terms_version: null,
        privacy_version: null,
        public_profile_version: null,
      },
    }),
  );
  await page.route('**/api/v1/ref/trades/', (route) => route.fulfill({ json: trades }));
  await mockRealizations(page, ['Robe de mariée en bazin', '']);
  await page.route('**/api/v1/shops/mine/', (route) =>
    mine
      ? route.fulfill({ json: mine })
      : route.fulfill({ status: 404, json: { code: 'not_found', message: 'x', details: {} } }),
  );
  if (path !== '/vitrines') {
    await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  }
  await page.goto(path);
}

async function check(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
  expect(await overflow(page)).toEqual({ page: 0, spilled: [] });
  // Une case à cocher se touche par toute sa ligne.
  const checkboxes = await page.locator('main input[type=checkbox]').count();
  const small = await smallTargets(page);
  expect(small.filter((target) => target.trim() !== 'INPUT')).toEqual([]);
  expect(small.length).toBeLessThanOrEqual(checkboxes);
  expect(await smallText(page)).toEqual([]);
  expect(await hiddenByNav(page)).toBe(0);
  const size = page.viewportSize()!;
  const height = await page.evaluate(() => document.documentElement.scrollHeight + 100);
  await page.setViewportSize({ width: size.width, height });
  expect(await violations(page)).toEqual([]);
  await page.setViewportSize(size);
}

const PAGES = [
  { name: 'vitrines', path: '/vitrines', heading: 'Vitrines des artisans', mine: null, motif: 1 },
  { name: 'ma-vitrine', path: '/vitrine', heading: 'Atelier Mariama', mine: shop, motif: 1 },
  {
    name: 'sans-vitrine',
    path: '/vitrine',
    heading: "Vous n'avez pas encore de vitrine",
    mine: null,
    motif: 1,
  },
  {
    name: 'modifier',
    path: '/vitrine/modifier',
    heading: 'Modifier ma vitrine',
    mine: shop,
    motif: 0,
  },
];

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 768, 1280]) {
    test.describe(`${theme}, ${width} px`, () => {
      test.use({ colorScheme: theme, viewport: { width, height: 740 } });
      for (const { name, path, heading, mine, motif } of PAGES) {
        test(name, async ({ page }) => {
          await open(page, path, mine);
          await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible();
          if (name === 'modifier') await expect(page.getByLabel('Nom de la vitrine')).toBeVisible();
          if (name === 'ma-vitrine') await expect(page.getByText('Coiffure')).toBeVisible();
          expect(await motifs(page)).toBe(motif);
          await check(page, `${name}-${theme}-${width}`);
        });
      }
    });
  }
}

test.describe('cas difficiles à 360 px', () => {
  test.use({ viewport: { width: 360, height: 740 } });

  test('erreurs du formulaire : visibles, focus sur le premier champ', async ({ page }) => {
    await open(page, '/vitrine/nouvelle', null);
    await page.getByLabel('Latitude').fill('99');
    await page.getByRole('button', { name: 'Ajouter une plage le lundi' }).click();
    await page.getByRole('button', { name: 'Créer ma vitrine' }).click();
    await expect(page.getByLabel('Nom de la vitrine')).toBeFocused();
    await check(page, 'creer-erreurs-360');
  });

  for (const path of ['/vitrines', '/vitrine', '/vitrine/modifier']) {
    test(`nom très long et police à 200 % : ${path}`, async ({ page }) => {
      await page.addInitScript(() =>
        document.addEventListener('DOMContentLoaded', () => {
          document.documentElement.style.fontSize = '200%';
        }),
      );
      await open(page, path, { ...shop, name: LONG });
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      if (path.endsWith('modifier')) await expect(page.getByLabel('Latitude')).toBeVisible();
      const file = path.slice(1).replace('/', '-');
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/${file}-200.png`, fullPage: true });
      expect((await overflow(page)).page).toBe(0);
      expect(await brokenWords(page)).toEqual([]);
      if (path.endsWith('modifier')) {
        const cut = await page
          .getByLabel('Téléphone')
          .evaluate((el) => el.scrollWidth - el.clientWidth);
        expect(cut).toBe(0);
      }
    });
  }
});
