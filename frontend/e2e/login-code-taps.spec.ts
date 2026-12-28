import { expect, test } from '@playwright/test';

// Après un échec d'envoi, des touchers répétés au même endroit sur « J'ai déjà un code » ne doivent
// jamais demander un SMS : cela annulerait le code donné par l'équipe.
const viewports = [
  { width: 320, height: 640 },
  { width: 360, height: 640 },
  { width: 393, height: 727 },
  { width: 412, height: 800 },
];

for (const viewport of viewports) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport, hasTouch: true });

    for (const state of ['à l’arrivée', 'demande en cours'] as const) {
      test(`3 touchers, ${state} : aucun nouvel appel`, async ({ page }) => {
        let calls = 0;
        // La demande en cours ne reçoit jamais de réponse.
        await page.route('**/api/v1/auth/otp/', () => void calls++);
        await page.goto('/connexion');
        await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
        const expected = state === 'demande en cours' ? 1 : 0;
        if (expected) await page.getByRole('button', { name: 'Recevoir le code' }).tap();

        const box = (await page
          .getByRole('button', { name: 'J’ai un code de l’équipe' })
          .boundingBox())!;
        for (let i = 0; i < 3; i++) {
          await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
        }
        await page.waitForTimeout(300);

        expect(calls).toBe(expected);
        await expect(page.getByLabel('Code donné par l’équipe')).toBeVisible();
      });
    }

    for (const taps of [2, 3]) {
      for (const gap of [0, 100, 250]) {
        test(`${taps} touchers espacés de ${gap} ms : aucun nouvel appel`, async ({ page }) => {
          let calls = 0;
          await page.route('**/api/v1/auth/otp/', (route) => {
            calls++;
            return calls === 1
              ? route.fulfill({
                  status: 503,
                  json: { code: 'otp_unavailable', message: 'x', details: {} },
                })
              : route.fulfill({
                  status: 202,
                  json: { expires_in: 300, challenge_id: 'demande-e2e' },
                });
          });
          await page.goto('/connexion');
          await page.getByLabel('Numéro de téléphone').fill('622 12 34 56');
          await page.getByRole('button', { name: 'Recevoir le code' }).tap();
          await expect(page.getByRole('alert')).toBeVisible();

          const button = page.getByRole('button', { name: 'J’ai un code de l’équipe' });
          await button.scrollIntoViewIfNeeded();
          const box = (await button.boundingBox())!;
          for (let i = 0; i < taps; i++) {
            if (i > 0 && gap > 0) await page.waitForTimeout(gap);
            await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height / 2);
          }
          await page.waitForTimeout(300);

          expect(calls).toBe(1);
          await expect(page.getByLabel('Code donné par l’équipe')).toBeVisible();
        });
      }
    }
  });
}
