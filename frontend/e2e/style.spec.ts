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
  await page
    .getByRole('img', { name: /QR code/ })
    .first()
    .waitFor();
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

/** Éléments à toucher qui mesurent moins de 48 px (les cases à cocher comptent par leur libellé). */
const smallTargets = (page: Page) =>
  page.evaluate(() =>
    [
      ...document.querySelectorAll(
        'button, select, textarea, nav a, label:has(input[type=radio]), ' +
          'input:not([type=radio]):not([type=checkbox])',
      ),
    ]
      .filter((el) => el.getBoundingClientRect().height < 47.5)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

const smallText = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('p, td, th, label, button, li, a, span, input, select')]
      .filter((el) => !el.closest('.sr-only'))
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
        await page.getByRole('button', { name: 'Message de succès' }).first().click();
        await page.getByRole('status').filter({ hasText: 'Annonce publiée' }).waitFor();
        await page.screenshot({ path: `${SHOTS}/message-${theme}-${width}.png` });
      }

      for (const [trigger, role, name] of [
        ['Filtrer', 'dialog', 'filtres'],
        ['Retirer l’annonce', 'alertdialog', 'confirmation'],
      ] as const) {
        await page.getByRole('button', { name: trigger, exact: true }).first().click();
        await expect(page.getByRole(role)).toBeVisible();
        await page.waitForTimeout(250);
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${theme}-${width}.png` });
        expect(await violations(page)).toEqual([]);
        await page.keyboard.press('Escape');
        await expect(page.getByRole(role)).toBeHidden();
        await expect(
          page.getByRole('button', { name: trigger, exact: true }).first(),
        ).toBeFocused();
      }
    });
  }
}

test('la bascule force le thème, barre du navigateur comprise', async ({ page }) => {
  await openStyle(page, 'light');
  await page.getByRole('button', { name: 'Sombre', exact: true }).click();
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
  await page.getByRole('button', { name: 'Ajouter un tampon' }).first().click();
  expect(await animation()).toContain('stamp');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await animation()).toBe('none');
});

test('le code se colle dans la saisie à 6 chiffres', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: DEMO });
  await openStyle(page, 'light');
  await page.evaluate(() => navigator.clipboard.writeText('048 213'));
  const input = page.getByRole('textbox', { name: 'Code à 6 chiffres', exact: true }).first();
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
  await expect(
    page.getByRole('heading', { level: 1, name: 'Artisans et commerces de Conakry' }),
  ).toBeVisible();
  expect(await (await request.get('/sw.js')).text()).not.toContain('StylePage');
});

test('le message temporaire reste à l’écran, où que l’on soit dans la page', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await openStyle(page, 'light');
  const trigger = page.getByRole('button', { name: 'Message de succès' }).first();
  // Le déclencheur en bas de l'écran : un message placé à sa suite serait hors de vue.
  await trigger.evaluate((el) => el.scrollIntoView({ block: 'end' }));
  await trigger.click();
  await expect(page.getByText('Annonce publiée (démonstration).')).toBeInViewport({ ratio: 1 });
});

test.describe('au doigt', () => {
  const code = (page: Page) =>
    page.getByRole('textbox', { name: 'Code à 6 chiffres', exact: true }).first();
  /** Les chiffres que l'on voit dans les six cases. */
  const shown = (page: Page) => code(page).evaluate((el) => el.nextElementSibling!.textContent);
  const tapAt = async (page: Page, position: number) => {
    await code(page).scrollIntoViewIfNeeded();
    const box = (await code(page).boundingBox())!;
    await page.touchscreen.tap(box.x + box.width * position, box.y + box.height / 2);
  };
  const expectCode = async (page: Page, value: string) => {
    await expect(code(page)).toHaveValue(value);
    expect(await shown(page)).toBe(value);
  };

  test('toucher une case du code puis taper ou effacer agit à la fin', async ({ page }) => {
    await openStyle(page, 'light');
    await tapAt(page, 0.5);
    await page.keyboard.type('123');
    await tapAt(page, 0.02);
    await page.keyboard.type('4');
    await expectCode(page, '1234');
    await tapAt(page, 0.02);
    await page.keyboard.press('Backspace');
    await page.keyboard.press('Backspace');
    await expectCode(page, '12');
    await page.keyboard.press('Home');
    await page.keyboard.type('3');
    await expectCode(page, '123');
  });

  test('code complet : toucher puis taper ne perd aucun chiffre', async ({ page }) => {
    await openStyle(page, 'light');
    await tapAt(page, 0.5);
    await page.keyboard.type('048213');
    await tapAt(page, 0.02);
    await page.keyboard.type('9');
    await expectCode(page, '048213');
    // Appui répété : le curseur ne reste pas au milieu.
    await tapAt(page, 0.2);
    await tapAt(page, 0.2);
    await page.keyboard.press('Backspace');
    await expectCode(page, '04821');
  });

  test('saisie insérée d’un bloc, comme un clavier qui propose le code', async ({ page }) => {
    await openStyle(page, 'light');
    await tapAt(page, 0.5);
    await page.keyboard.type('12');
    await tapAt(page, 0.02);
    await page.keyboard.insertText('048213');
    await expectCode(page, '048213');
  });

  test('message fermé au doigt : le suivant disparaît', async ({ page }) => {
    await page.clock.install();
    await openStyle(page, 'light');
    const show = page.getByRole('button', { name: 'Message de succès' }).first();
    const message = page.getByText('Annonce publiée (démonstration).');
    await show.tap();
    await page.getByRole('button', { name: 'Fermer' }).tap();
    await show.tap();
    await expect(message).toBeVisible();
    await page.clock.runFor(8000);
    await expect(message).toBeHidden();
  });

  test('toucher l’indicatif ou le bord d’un champ donne le focus à la saisie', async ({ page }) => {
    await openStyle(page, 'light');
    const phone = page.getByRole('textbox', { name: 'Numéro de téléphone' }).first();
    await phone.locator('xpath=..').getByText('+224', { exact: true }).tap();
    await expect(phone).toBeFocused();
    await phone.blur();
    await phone.scrollIntoViewIfNeeded();
    const box = (await phone.boundingBox())!;
    expect(box.height).toBeGreaterThanOrEqual(48);
    await page.touchscreen.tap(box.x + box.width / 2, box.y + 1);
    await expect(phone).toBeFocused();
  });
});

/** Contraste du texte sur le fond du bouton, opacité comprise, calculé sur ce qui est affiché. */
const loadingContrast = (page: Page) =>
  page
    .locator('button[aria-busy="true"]')
    .first()
    .evaluate((button) => {
      const rgba = (value: string) => {
        const [r = 0, g = 0, b = 0, a = 1] = (value.match(/[\d.]+/g) ?? []).map(Number);
        return [r, g, b, a] as const;
      };
      type Color = ReturnType<typeof rgba>;
      const over = (top: Color, under: Color, alpha: number): Color => {
        const mix = (i: 0 | 1 | 2) => top[i] * alpha + under[i] * (1 - alpha);
        return [mix(0), mix(1), mix(2), 1];
      };
      let parent = button.parentElement!;
      while (rgba(getComputedStyle(parent).backgroundColor)[3] === 0)
        parent = parent.parentElement!;
      const page = rgba(getComputedStyle(parent).backgroundColor);
      const style = getComputedStyle(button);
      const opacity = Number(style.opacity);
      const fill = rgba(style.backgroundColor);
      const back = over(over(fill, page, fill[3]), page, opacity);
      const text = over(rgba(style.color), page, opacity);
      const light = (color: Color) => {
        const [r = 0, g = 0, b = 0] = color.slice(0, 3).map((c) => {
          const v = c / 255;
          return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const [high, low] = [light(text), light(back)].sort((a, b) => b - a) as [number, number];
      return (high + 0.05) / (low + 0.05);
    });

for (const theme of ['light', 'dark'] as const) {
  test(`/style ${theme} : le bouton en chargement reste lisible (AA)`, async ({ page }) => {
    await openStyle(page, theme);
    expect(await loadingContrast(page)).toBeGreaterThanOrEqual(4.5);
  });
}
