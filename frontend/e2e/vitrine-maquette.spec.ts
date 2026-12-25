/**
 * La vitrine aux cotes de la maquette (`vitrine-mobile.png` 360x1200, `vitrine-desktop (1).png`
 * 1280x1800) : valeurs relevées sur les images, à 2 px près.
 */
import { expect, test, type Locator, type Page } from '@playwright/test';
import { mockRealizations } from './helpers';

const DEMO = 'http://localhost:4174';
test.use({ deviceScaleFactor: 1 });
// Une vitrine sans réalisation, sauf quand un test en donne.
test.beforeEach(({ page }) => mockRealizations(page));

async function box(locator: Locator) {
  const b = (await locator.boundingBox())!;
  const round = Math.round;
  return {
    x: round(b.x),
    y: round(b.y),
    w: round(b.width),
    h: round(b.height),
    right: round(b.x + b.width),
    bottom: round(b.y + b.height),
    middle: round(b.y + b.height / 2),
  };
}

/** Compare des mesures, et les montre toutes en cas d'écart. */
function near(measured: Record<string, number>, expected: Record<string, number>) {
  const off = Object.entries(expected)
    .filter(([key, value]) => Math.abs(measured[key]! - value) > 2)
    .map(([key, value]) => `${key} : ${measured[key]} au lieu de ${value}`);
  expect(off).toEqual([]);
}

async function openDemo(page: Page, width: number, height: number) {
  await page.setViewportSize({ width, height });
  await page.goto(`${DEMO}/shops/demo-aissatou`);
  await page.getByRole('heading', { name: 'Avis de démonstration' }).waitFor();
  await page.evaluate(() => document.fonts.ready);
}

/** Les repères de la fiche et des sections. */
async function measure(page: Page) {
  const main = page.locator('main');
  const h1 = main.getByRole('heading', { level: 1 });
  const card = h1.locator('xpath=../..');
  const section = (name: string) => main.getByRole('region', { name });
  const work = section('Réalisations').getByRole('listitem').first();
  const listing = section('Ses annonces').getByRole('article').first();
  const media = listing.locator('> div').first();
  const tag = listing.getByText('Couture', { exact: true }).locator('xpath=..');
  const title = listing.getByRole('heading');
  const price = listing.getByText(/GNF/);
  const place = listing.getByText('Madina · Service');
  const c = await box(card);
  const t = await box(tag);
  return {
    backIcon: (await box(page.getByRole('button', { name: 'Retour' }).locator('svg'))).w,
    backTop: (await box(page.getByRole('button', { name: 'Retour' }))).y,
    cardX: c.x,
    cardTop: c.y,
    cardWidth: c.w,
    cardBottom: c.bottom,
    photoWidth: (await box(card.locator('> div').first())).w,
    photoHeight: (await box(card.locator('> div').first())).h,
    nameSize: await h1.evaluate((el) => parseFloat(getComputedStyle(el).fontSize)),
    nameMiddle: (await box(h1)).middle,
    ratingValueX: (await box(main.getByText('4,8/5'))).x,
    ratingCountX: (await box(main.getByText('(32 avis)'))).x,
    badgesTop: (await box(main.getByText('Numéro vérifié'))).y,
    descriptionTop: (await box(main.getByText(/^Couture sur mesure/))).y,
    placeMiddle: (await box(main.getByText('Madina, Matam'))).middle,
    hoursMiddle: (await box(main.getByText('Lun–Sam · 09:00–18:00'))).middle,
    noteTop: (await box(main.getByText(/^Le numéro est fictif/))).y,
    workTitleAfterCard:
      (await box(main.getByRole('heading', { name: 'Réalisations' }))).middle - c.bottom,
    workHeight: (await box(work)).h,
    workMedia: (await box(work.locator('> div').first())).h,
    listingTagAfterMedia: t.middle - (await box(media)).bottom,
    listingTagWidth: t.w,
    listingTitleAfterTag: (await box(title)).middle - t.middle,
    listingPriceAfterTitle: (await box(price)).middle - (await box(title)).middle,
    listingPlaceAfterPrice: (await box(place)).middle - (await box(price)).middle,
  };
}

test('téléphone 360 x 1200 : la fiche et les sections aux cotes de la maquette', async ({
  page,
}) => {
  await openDemo(page, 360, 1200);
  // À 360 px le titre d’annonce passe à la ligne, et l’image ne le montre pas : vérifié à 1280.
  near(await measure(page), {
    backIcon: 20,
    backTop: 97,
    cardX: 16,
    cardTop: 161,
    cardWidth: 328,
    cardBottom: 918,
    photoHeight: 240,
    nameSize: 28,
    nameMiddle: 481,
    badgesTop: 548,
    descriptionTop: 629,
    placeMiddle: 757,
    hoursMiddle: 793,
    noteTop: 825,
    workTitleAfterCard: 45,
    workHeight: 230,
    workMedia: 180,
    listingTagAfterMedia: 33,
    listingTagWidth: 107,
    listingPlaceAfterPrice: 40,
  });

  // Contacts puis navigation, chacun sous son filet.
  const bar = page.getByRole('region', { name: 'Contacter' });
  near(await box(bar), { x: 0, y: 1071, w: 360, h: 65 });
  await expect(bar).toHaveCSS('border-top-width', '1px');
  near(await box(page.getByRole('navigation')), { y: 1135, bottom: 1200 });
  near(await box(page.getByRole('link', { name: 'Boutik224' })), { x: 16, right: 170 });
});

test('ordinateur 1280 x 1800 : la fiche et les sections aux cotes de la maquette', async ({
  page,
}) => {
  await openDemo(page, 1280, 1800);
  near(await measure(page), {
    backIcon: 20,
    backTop: 105,
    cardX: 56,
    cardTop: 169,
    cardWidth: 1168,
    cardBottom: 611,
    photoWidth: 424,
    nameSize: 36,
    nameMiddle: 265,
    ratingValueX: 619,
    ratingCountX: 665,
    badgesTop: 337,
    descriptionTop: 382,
    placeMiddle: 462,
    hoursMiddle: 498,
    noteTop: 530,
    workTitleAfterCard: 48,
    workHeight: 230,
    workMedia: 180,
    listingTagAfterMedia: 33,
    listingTagWidth: 107,
    listingTitleAfterTag: 39,
    listingPriceAfterTitle: 34,
    listingPlaceAfterPrice: 40,
  });

  const bar = page.getByRole('region', { name: 'Contacter' });
  near(await box(bar.getByRole('button', { name: 'Appeler' })), { x: 829, y: 1715, w: 203, h: 48 });
  near(await box(bar.getByRole('button', { name: 'WhatsApp' })), { x: 1040, w: 203 });
});

test('ordinateur : en-tête, hauteur des annonces et avis aux cotes de la maquette', async ({
  page,
}) => {
  // Thème de la maquette : le mot du bouton (« Clair ») fixe la place de la navigation.
  await page.emulateMedia({ colorScheme: 'dark' });
  await openDemo(page, 1280, 1800);
  const nav = page.getByRole('navigation');
  near(await box(nav.getByRole('link', { name: 'Accueil' })), { x: 475 });
  near(await box(nav.getByRole('link', { name: 'Vitrine' })), { x: 678, right: 755 });
  near(await box(page.getByRole('banner').getByText('Clair')), {
    right: 1208,
  });
  // Le profil, absent de la maquette, reste visible et ne fait pas déborder la page.
  const profile = await box(page.getByRole('link', { name: 'Profil' }));
  expect(profile.right).toBeLessThanOrEqual(1265);
  expect(profile.w).toBe(48);

  const listing = page.getByRole('region', { name: 'Ses annonces' }).getByRole('article').first();
  near(await box(listing), { y: 1027, bottom: 1422 });
  near(await box(listing.getByText('Voir la vitrine')), { x: 73, middle: 1381 });
  near(await box(page.getByRole('heading', { name: 'Avis de démonstration' })), { middle: 1469 });
});

for (const [size, width] of [
  [18, 1280],
  [20, 1280],
  [24, 1280],
  [20, 1440],
  [20, 1600],
] as const)
  test(`police du navigateur à ${size} px, fenêtre de ${width} px : aucun débordement`, async ({
    page,
  }) => {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Page.setFontSizes', { fontSizes: { standard: size } });
    await openDemo(page, width, 900);
    const root = page.locator('html');
    await expect(root).toHaveCSS('font-size', `${size}px`);
    expect(await root.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
    await expect(page.getByRole('link', { name: 'Profil' })).toBeInViewport({ ratio: 1 });
  });

test('les pastilles des pictogrammes font 64 px, filet compris', async ({ page }) => {
  await openDemo(page, 1280, 1800);
  const main = page.locator('main');
  const work = main.getByRole('region', { name: 'Réalisations' }).locator('li svg').first();
  const listing = main.getByRole('region', { name: 'Ses annonces' }).locator('article svg').first();
  const medallion = main.locator('[data-photo-slot] > span');
  for (const disc of [medallion, work.locator('xpath=..'), listing.locator('xpath=..')])
    expect((await box(disc)).w).toBe(64);
});

test('les réalisations n’ont pas de filet entre la photo et la légende', async ({ page }) => {
  await openDemo(page, 360, 1200);
  const media = page.getByRole('region', { name: 'Réalisations' }).locator('li > div').first();
  await expect(media).toHaveCSS('border-bottom-width', '0px');
});

const all = Object.fromEntries(
  ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((day) => [day, [['08:00', '19:00']]]),
);

test('la vitrine nourrie par l’API reprend la même mise en page', async ({ page }) => {
  await page.route('**/api/v1/ref/trades/', (r) =>
    r.fulfill({ json: [{ code: 'couture', name: 'Couture' }] }),
  );
  await page.route('**/api/v1/shops/7/', (r) =>
    r.fulfill({
      json: {
        id: 7,
        name: 'Atelier Mariama',
        status: 'active',
        trades: ['couture'],
        quartier: { code: 'matam-madina', name: 'Madina' },
        commune: { code: 'matam', name: 'Matam' },
        location: null,
        opening_hours: all,
        phone: '+224622123456',
        whatsapp_url: null,
        photos: [],
      },
    }),
  );
  await page.setViewportSize({ width: 360, height: 1200 });
  await page.clock.setFixedTime('2026-12-23T10:00:00Z');
  await page.goto('http://localhost:4173/shops/7');
  const main = page.locator('main');
  const trade = main.getByRole('listitem').filter({ hasText: 'Couture' });
  await trade.waitFor();
  await page.evaluate(() => document.fonts.ready);
  const h1 = main.getByRole('heading', { level: 1 });
  const tag = await box(trade);
  const name = await box(h1);
  near(
    {
      tagHeight: tag.h,
      tagToName: name.y - tag.bottom,
      nameSize: await h1.evaluate((el) => parseFloat(getComputedStyle(el).fontSize)),
      nameToStatus: (await box(main.getByText('Ouvert maintenant'))).y - name.bottom,
    },
    { tagHeight: 32, tagToName: 12, nameSize: 28, nameToStatus: 20 },
  );
});

async function signInWithShop(page: Page) {
  await page.addInitScript(() => localStorage.setItem('boutik224.refresh', 'r1'));
  const answer = (path: string, json: object) =>
    page.route(`**/api/v1/${path}/`, (route) => route.fulfill({ json }));
  await answer('auth/refresh', {
    access: 'a1',
    refresh: 'r1',
    access_expires_in: 900,
    refresh_expires_in: 2592000,
  });
  await answer('me', { id: 42, full_name: 'Mariama', language: 'fr', role: 'pro' });
  await answer('ref/trades', [{ code: 'couture', name: 'Couture' }]);
  await answer('shops/mine', {
    id: 7,
    name: 'Atelier Mariama',
    status: 'active',
    trades: ['couture'],
    quartier: { code: 'matam-madina', name: 'Madina' },
    commune: { code: 'matam', name: 'Matam' },
    location: null,
    opening_hours: all,
    phone: '+224622123456',
    whatsapp_url: null,
    photos: [],
  });
}

for (const [width, expected] of [
  [360, { cardX: 16, cardTop: 161, cardWidth: 328, photoWidth: 326, photoHeight: 240, name: 28 }],
  [1280, { cardX: 56, cardTop: 169, cardWidth: 1168, photoWidth: 424, name: 36 }],
] as const)
  test(`« Ma vitrine » reprend la fiche du modèle, ${width} px`, async ({ page }) => {
    await signInWithShop(page);
    await page.setViewportSize({ width, height: 1200 });
    await page.goto('http://localhost:4173/vitrine');
    const h1 = page.getByRole('heading', { level: 1, name: 'Atelier Mariama' });
    await h1.waitFor();
    await page.evaluate(() => document.fonts.ready);
    const card = await box(h1.locator('xpath=../..'));
    const photo = await box(page.locator('[data-photo-slot]'));
    near(
      {
        cardX: card.x,
        cardTop: card.y,
        cardWidth: card.w,
        photoWidth: photo.w,
        photoHeight: photo.h,
        name: await h1.evaluate((el) => parseFloat(getComputedStyle(el).fontSize)),
      },
      expected,
    );
    // La barre du modèle, avec les actions du propriétaire.
    const bar = page.getByRole('region', { name: 'Gérer ma vitrine' });
    await expect(bar).toBeInViewport({ ratio: 1 });
    // Une seule ligne par bouton, comme « Appeler » et « WhatsApp ».
    for (const link of await bar.getByRole('link').all()) expect((await box(link)).h).toBe(48);
  });

for (const width of [320, 360])
  test(`police à 200 %, ${width} px : les actions collées en bas tiennent dans leurs boutons`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 740 });
    await signInWithShop(page);
    for (const path of ['http://localhost:4173/vitrine', `${DEMO}/shops/demo-aissatou`]) {
      await page.goto(path);
      await page.addStyleTag({ content: 'html { font-size: 200% !important }' });
      const bar = page.locator('[data-contact-bar]');
      await bar.waitFor();
      const spilled = await bar.locator('a, button').evaluateAll((all) =>
        all
          .filter((el) => {
            const frame = el.getBoundingClientRect();
            return [...el.children].some((child) => {
              // Pictogramme masqué : aucune boîte à mesurer.
              if (child.getClientRects().length === 0) return false;
              const range = document.createRange();
              range.selectNodeContents(child);
              const text = range.getBoundingClientRect();
              const own = child.getBoundingClientRect();
              return (
                Math.min(own.left, text.left || own.left) < frame.left ||
                Math.max(own.right, text.right) > frame.right
              );
            });
          })
          .map((el) => el.textContent),
      );
      expect(spilled).toEqual([]);
      const inside = await bar.boundingBox();
      expect(inside!.x + inside!.width).toBeLessThanOrEqual(width);
    }
  });

for (const [width, height] of [
  [768, 900],
  [812, 375],
] as const)
  test(`police à 200 %, ${width} x ${height} : la boîte flottante reste dans l’écran`, async ({
    page,
  }) => {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Page.setFontSizes', { fontSizes: { standard: 32 } });
    await page.setViewportSize({ width, height });
    await signInWithShop(page);
    await page.goto('http://localhost:4173/vitrine');
    const bar = page.getByRole('region', { name: 'Gérer ma vitrine' });
    await bar.waitFor();
    await expect(page.locator('html')).toHaveCSS('font-size', '32px');
    const links = await bar.getByRole('link').all();
    expect(links).toHaveLength(2);
    for (const link of links) {
      const { x, right } = await box(link);
      expect(x).toBeGreaterThanOrEqual(0);
      expect(right).toBeLessThanOrEqual(width);
    }
  });

for (const width of [360, 1280])
  test(`description de la vitrine : lignes gardées, mots longs contenus, ${width} px`, async ({
    page,
  }) => {
    await page.route('**/api/v1/ref/trades/', (r) => r.fulfill({ json: [] }));
    await page.route('**/api/v1/shops/7/', (r) =>
      r.fulfill({
        json: {
          id: 7,
          name: 'Atelier Mariama',
          description: `Robes\nRetouches ${'w'.repeat(480)}`,
          status: 'active',
          trades: [],
          quartier: null,
          commune: null,
          location: null,
          opening_hours: all,
          phone: '+224622123456',
          whatsapp_url: null,
          photos: [],
        },
      }),
    );
    await page.setViewportSize({ width, height: 900 });
    await page.goto('http://localhost:4173/shops/7');
    const text = page.getByText(/^Robes/);
    await expect(text).toHaveCSS('white-space-collapse', 'preserve-breaks');
    const card = await box(page.getByRole('heading', { level: 1 }).locator('xpath=../..'));
    expect((await box(text)).right).toBeLessThanOrEqual(card.right);
    expect(await page.locator('html').evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
  });

for (const [width, columns] of [
  [360, 1],
  [768, 2],
  [1280, 3],
] as const)
  test(`réalisations de l’API : les cartes du modèle, ${width} px`, async ({ page }) => {
    await signInWithShop(page);
    await mockRealizations(page, ['Robe de mariée', 'Boubou brodé', 'Retouche']);
    await page.setViewportSize({ width, height: 900 });
    await page.goto('http://localhost:4173/vitrine');
    const cards = page.getByRole('region', { name: 'Réalisations' }).getByRole('listitem');
    await expect(cards).toHaveCount(3);
    await cards.last().scrollIntoViewIfNeeded();
    await page.evaluate(() => document.fonts.ready);
    const boxes = await Promise.all((await cards.all()).map(box));
    expect(new Set(boxes.map((b) => b.x)).size).toBe(columns);
    const first = cards.first();
    const photo = first.getByRole('img');
    // La photo est chargée et remplit sa place, même en hauteur, sans déformer la carte.
    await expect
      .poll(() => photo.evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth > 0))
      .toBe(true);
    const card = await box(first);
    near(
      { card: card.h, photo: (await box(photo)).h, photoWidth: (await box(photo)).w },
      { card: 230, photo: 180, photoWidth: card.w - 2 },
    );
  });
