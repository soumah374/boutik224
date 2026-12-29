import { expect, test, type Page } from '@playwright/test';

// Un geste, un SMS : de vrais touchers, doubles et rapides, sur les boutons qui en demandent un.
const viewports = [
  { width: 320, height: 568 },
  { width: 360, height: 640 },
  { width: 360, height: 740 },
  { width: 412, height: 800 },
];

async function mockOtp(page: Page) {
  const calls = { otp: 0 };
  await page.route('**/api/v1/auth/otp/', async (route) => {
    calls.otp++;
    await new Promise((resolve) => setTimeout(resolve, 60));
    await route.fulfill({ status: 202, json: { expires_in: 300, challenge_id: 'demande-e2e' } });
  });
  return calls;
}

/** Touchers répétés au même point, comme un pouce impatient. */
async function hammer(page: Page, name: string, taps: number, gap: number) {
  const button = page.getByRole('button', { name, exact: true });
  await button.scrollIntoViewIfNeeded();
  const box = (await button.boundingBox())!;
  for (let i = 0; i < taps; i++) {
    if (i > 0 && gap > 0) await page.waitForTimeout(gap);
    await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
  }
  await page.waitForTimeout(400);
}

for (const viewport of viewports) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport, hasTouch: true });

    for (const [taps, gap] of [
      [2, 0],
      [2, 350],
      [3, 150],
    ] as const) {
      test(`${taps} touchers à ${gap} ms : un seul SMS à chaque geste`, async ({ page }) => {
        const calls = await mockOtp(page);
        const phone = page.getByLabel('Numéro de téléphone');
        await page.clock.install();
        await page.goto('/connexion');
        await phone.fill('622 12 34 56');

        await hammer(page, 'Recevoir le code', taps, gap);
        expect(calls.otp).toBe(1);

        // Après un rechargement : « Recevoir un nouveau code », puis « Renvoyer le code ».
        await page.reload();
        await page.clock.fastForward('00:46');
        await phone.fill('622 12 34 56');
        await hammer(page, 'Recevoir un nouveau code', taps, gap);
        expect(calls.otp).toBe(2);

        await page.clock.fastForward('00:46');
        await hammer(page, 'Renvoyer le code', taps, gap);
        expect(calls.otp).toBe(3);
      });
    }
  });
}
