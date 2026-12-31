/** Contrôles de rendu communs aux écrans publics. */
import type { Page } from '@playwright/test';
import { createRequire } from 'node:module';

const axePath = createRequire(import.meta.url).resolve('axe-core/axe.min.js');

export async function violations(page: Page) {
  await page.addScriptTag({ path: axePath });
  return page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (o: object) => Promise<unknown> } }).axe;
    const result = (await axe.run({
      runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'],
    })) as { violations: { id: string; nodes: { target: string[] }[] }[] };
    return result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' '))}`);
  });
}

/** Photo d'exemple servie à toute adresse `media.example`. */
const PICTURE = `<svg xmlns="http://www.w3.org/2000/svg" width="600" height="800"><rect width="600" height="800" fill="#7a3b2e"/></svg>`;

/** Les réalisations d'une vitrine : une légende par photo ; aucune par défaut. */
export async function mockRealizations(page: Page, captions: string[] = []) {
  await page.route('https://media.example/**', (r) =>
    r.fulfill({ contentType: 'image/svg+xml', body: PICTURE }),
  );
  const results = captions.map((caption, i) => ({
    id: i + 1,
    caption,
    position: i,
    images: Object.fromEntries(
      [200, 600, 1200].map((width) => [
        width,
        { url: `https://media.example/${i}/${width}.webp`, width, height: (width * 4) / 3 },
      ]),
    ),
  }));
  await page.route('**/api/v1/shops/*/realizations/', (r) =>
    r.fulfill({ json: { next: null, previous: null, results } }),
  );
}

/** Débordement de la page, puis de chaque élément qui dépasse de son cadre. */
export const overflow = (page: Page) =>
  page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const spilled = [
      ...document.querySelectorAll<HTMLElement>('main *, header *, nav *, [data-contact-bar] *'),
    ]
      // Les formes d'un dessin recadré (motif) dépassent de leur SVG sans rien élargir.
      .filter((el) => !el.parentElement?.closest('svg'))
      .filter(
        (el) =>
          el.getBoundingClientRect().right > width + 0.5 ||
          (el.matches('li, li span, button, a, h1, h2, p') &&
            el.scrollWidth > el.clientWidth + 1 &&
            el.clientWidth > 0),
      )
      .map((el) => `${el.tagName} ${el.textContent?.slice(0, 40)}`);
    return { page: document.documentElement.scrollWidth - width, spilled };
  });

export const smallTargets = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('button, select, input, nav a, header a, main a')]
      // Le lien d'une annonce couvre toute sa carte : c'est elle qu'on touche.
      .filter((el) => (el.closest('article') ?? el).getBoundingClientRect().height < 47.5)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

export const smallText = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll('p, label, button, li, a, span, input, select')]
      .filter((el) => !el.closest('.sr-only'))
      .filter((el) => parseFloat(getComputedStyle(el).fontSize) < 16)
      .map((el) => `${el.tagName} ${el.textContent}`),
  );

/** Défilé jusqu'en bas, le dernier contenu reste au-dessus de la navigation. */
export const hiddenByNav = (page: Page) =>
  page.evaluate(() => {
    window.scrollTo(0, document.body.scrollHeight);
    // Seule la navigation collée en bas peut cacher le contenu : sur grand écran elle est en haut.
    const nav = [...document.querySelectorAll('nav')].find(
      (el) => el.getBoundingClientRect().bottom >= window.innerHeight - 1,
    );
    if (!nav) {
      window.scrollTo(0, 0);
      return 0;
    }
    const top = nav.getBoundingClientRect().top;
    const bottom = Math.max(
      ...[...document.querySelectorAll('main *')]
        // Le texte d'une aide repliée garde une boîte sans être affiché.
        .filter((el) => el.checkVisibility())
        .map((el) => el.getBoundingClientRect().bottom),
    );
    window.scrollTo(0, 0);
    return Math.max(0, Math.round(bottom - top));
  });

/** Nombre de motifs dessinés sur l'écran. */
export const motifs = (page: Page) => page.locator('svg pattern').count();

/** Mots coupés en deux lignes, trait d'union à part (titres, boutons et libellés). */
export const brokenWords = (page: Page) =>
  page.evaluate(() => {
    const broken: string[] = [];
    for (const el of document.querySelectorAll('main :is(h1, h2, button, a, label)')) {
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode;
        if (node.parentElement?.closest('.sr-only')) continue;
        for (const word of node.textContent!.matchAll(/[\p{L}\p{N}’']+/gu)) {
          const range = document.createRange();
          range.setStart(node, word.index);
          range.setEnd(node, word.index + word[0].length);
          const tops = [...range.getClientRects()].map((r) => Math.round(r.top));
          if (new Set(tops).size > 1) broken.push(word[0]);
        }
      }
    }
    return broken;
  });
