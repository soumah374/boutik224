import { expect, test, type Page } from '@playwright/test';
import { createRequire } from 'node:module';

// Version de démonstration (port 4174) : la seule, avec le développement, à proposer /style.
const DEMO = 'http://localhost:4174';
const axePath = createRequire(import.meta.url).resolve('axe-core/axe.min.js');
const SHOTS = process.env.SHOTS_DIR;
// Captures à l'échelle 1 : lisibles et légères.
test.use({ deviceScaleFactor: 1 });

async function openStyle(page: Page, theme: 'light' | 'dark') {
  await page.emulateMedia({ colorScheme: theme });
  await page.goto(`${DEMO}/style`);
  await page.getByRole('img', { name: /QR code/ }).waitFor();
  await page.evaluate(() => document.fonts.ready);
}

async function violations(page: Page) {
  await page.addScriptTag({ path: axePath });
  return page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (o: object) => Promise<unknown> } }).axe;
    const result = (await axe.run({
      runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'],
    })) as { violations: { id: string; nodes: { target: string[] }[] }[] };
    return result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' '))}`);
  });
}

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** Éléments à toucher qui mesurent moins de 48 px (cases et champs posés sur leur zone exclus). */
const smallTargets = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('button, select, nav a, label:has(input[type=radio])')]
      .filter((el) => el.getBoundingClientRect().height < 47.5)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

const smallText = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('p, td, th, label, button, li, a')]
      .filter((el) => parseFloat(getComputedStyle(el).fontSize) < 16)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

for (const theme of ['light', 'dark'] as const) {
  for (const width of [360, 1280]) {
    test(`/style ${theme} à ${width} px : axe, sans débordement`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await openStyle(page, theme);
      expect(await overflow(page)).toBe(0);
      expect(await smallTargets(page)).toEqual([]);
      expect(await smallText(page)).toEqual([]);
      if (SHOTS) {
        await page.screenshot({ path: `${SHOTS}/style-${theme}-${width}.png`, fullPage: true });
      }
      expect(await violations(page)).toEqual([]);
      if (SHOTS) {
        await page.getByRole('button', { name: 'Message de succès' }).click();
        await page.getByRole('status').filter({ hasText: 'Annonce publiée' }).waitFor();
        await page.screenshot({ path: `${SHOTS}/message-${theme}-${width}.png` });
      }

      for (const [trigger, role, name] of [
        ['Filtrer', 'dialog', 'filtres'],
        ['Retirer l’annonce', 'alertdialog', 'confirmation'],
      ] as const) {
        await page.getByRole('button', { name: trigger, exact: true }).click();
        await expect(page.getByRole(role)).toBeVisible();
        await page.waitForTimeout(250);
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${theme}-${width}.png` });
        expect(await violations(page)).toEqual([]);
        await page.keyboard.press('Escape');
        await expect(page.getByRole(role)).toBeHidden();
        await expect(page.getByRole('button', { name: trigger, exact: true })).toBeFocused();
      }
    });
  }
}

test('la bascule force le thème, barre du navigateur comprise', async ({ page }) => {
  await openStyle(page, 'light');
  await page.getByRole('button', { name: 'Thème sombre' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  expect(
    await page
      .locator('meta[name="theme-color"]')
      .evaluateAll((metas) => metas.map((m) => m.getAttribute('content')!.toUpperCase())),
  ).toEqual(['#171110', '#171110']);
});

test('le tampon se pose avec une animation, coupée si on les réduit', async ({ page }) => {
  const animation = () =>
    page.locator('[data-new="true"]').evaluate((el) => getComputedStyle(el).animationName);
  await openStyle(page, 'light');
  await page.getByRole('button', { name: 'Ajouter un tampon' }).click();
  expect(await animation()).toContain('stamp');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await animation()).toBe('none');
});

test('le code se colle dans la saisie à 6 chiffres', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: DEMO });
  await openStyle(page, 'light');
  await page.evaluate(() => navigator.clipboard.writeText('048 213'));
  const input = page.getByRole('textbox', { name: 'Code reçu par SMS', exact: true });
  await input.focus();
  await page.keyboard.press('ControlOrMeta+V');
  await expect(input).toHaveValue('048213');
});

test('/style : hors du précache, chargé à la demande', async ({ page, request }) => {
  const sw = await (await request.get(`${DEMO}/sw.js`)).text();
  expect(sw).toContain('index.html');
  expect(sw).not.toContain('StylePage');
  const scripts: string[] = [];
  page.on('request', (r) => scripts.push(r.url()));
  await page.goto(`${DEMO}/connexion`);
  await page.getByRole('heading', { level: 1 }).waitFor();
  expect(scripts.filter((url) => url.includes('StylePage'))).toEqual([]);
});

test('la version de production ne propose pas /style', async ({ page, request }) => {
  await page.goto('/style');
  await expect(page.getByRole('heading', { level: 1, name: 'Connexion' })).toBeVisible();
  expect(await (await request.get('/sw.js')).text()).not.toContain('StylePage');
});

test('le message temporaire reste à l’écran, où que l’on soit dans la page', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await openStyle(page, 'light');
  const trigger = page.getByRole('button', { name: 'Message de succès' });
  // Le déclencheur en bas de l'écran : un message placé à sa suite serait hors de vue.
  await trigger.evaluate((el) => el.scrollIntoView({ block: 'end' }));
  await trigger.click();
  await expect(page.getByText('Annonce publiée (démonstration).')).toBeInViewport({ ratio: 1 });
});
