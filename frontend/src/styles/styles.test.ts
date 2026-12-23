// @vitest-environment node
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { findColors, usesAccentAsText } from '../test/findColors';
import { publicFiles, read, ROOT, sourceFiles, withoutComments } from '../test/sources';

const styleSheets = sourceFiles(/\.css$/);
const coloured = [
  ...sourceFiles(/\.(css|tsx?|svg)$/).filter((path) => path !== 'src/styles/tokens.css'),
  ...publicFiles(/\.(css|svg|html)$/),
  'index.html',
  'vite.config.ts',
];

describe('couleurs', () => {
  it.each(coloured)('aucune couleur en dur dans %s', (path) => {
    expect(findColors(path, read(path))).toEqual([]);
  });

  it('toute variable utilisée est définie', () => {
    const all = styleSheets.map((path) => read(path)).join('\n');
    const defined = new Set([...all.matchAll(/(--[\w-]+)\s*:/g)].map((m) => m[1]));
    const used = [...all.matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]!);
    expect(used.length).toBeGreaterThan(0);
    expect(used.filter((name) => !defined.has(name))).toEqual([]);
  });
});

/** Déclarations des règles dont le sélecteur contient exactement `selector`. */
function rulesFor(selector: string): string {
  return styleSheets
    .flatMap((path) => [...withoutComments(read(path)).matchAll(/([^{}]+){([^{}]*)}/g)])
    .filter((m) =>
      // Les virgules entre parenthèses (`:is(h1, h2)`) ne séparent pas des sélecteurs.
      m[1]!.split(/,(?![^()]*\))/).some((s) => s.trim() === selector),
    )
    .map((m) => m[2])
    .join(';');
}

describe('règles d’usage des couleurs', () => {
  it('les liens sont soulignés', () => {
    expect(rulesFor('a')).toMatch(/text-decoration: underline/);
    expect(rulesFor('a')).toContain('var(--brand)');
  });

  it('l’or n’est jamais une couleur de texte', () => {
    expect(coloured.filter((path) => usesAccentAsText(path, read(path)))).toEqual([]);
  });

  it('le bouton danger est en contour', () => {
    expect(rulesFor('button.danger')).toContain('background: var(--surface)');
    expect(rulesFor('button.danger')).toContain('color: var(--danger)');
    expect(rulesFor('button.danger')).toMatch(/border: 2px solid var\(--danger\)/);
  });

  it('le bouton principal écrit avec --on-primary', () => {
    expect(rulesFor('button')).toContain('background: var(--primary)');
    expect(rulesFor('button')).toContain('color: var(--on-primary)');
    expect(rulesFor('button')).toContain('min-height: 48px');
  });

  it('le focus clavier est visible', () => {
    expect(rulesFor(':focus-visible')).toMatch(/outline: 3px solid var\(--/);
  });
});

describe('polices hébergées', () => {
  const faces = () =>
    [...read('src/styles/fonts.css').matchAll(/@font-face\s*{([^}]*)}/g)].map((m) => m[1]!);
  const files = () => faces().map((face) => /url\('([^']+)'\)/.exec(face)![1]!);

  it('six fichiers WOFF2 : trois graisses, latin et latin-ext', () => {
    expect(files().map((f) => f.split('/').pop())).toEqual(
      [
        'bricolage-grotesque-latin-700-normal',
        'bricolage-grotesque-latin-ext-700-normal',
        'noto-sans-latin-400-normal',
        'noto-sans-latin-ext-400-normal',
        'noto-sans-latin-600-normal',
        'noto-sans-latin-ext-600-normal',
      ].map((name) => `${name}.woff2`),
    );
    for (const file of files()) {
      expect(file).not.toMatch(/^https?:/);
      expect(existsSync(join(ROOT, 'node_modules', file))).toBe(true);
    }
  });

  it('font-display: swap et unicode-range partout', () => {
    for (const face of faces()) {
      expect(face).toContain('font-display: swap');
      expect(face).toContain('unicode-range:');
    }
  });

  it('latin-ext ne se charge que pour les caractères étendus', () => {
    for (const face of faces().filter((f) => f.includes('latin-ext'))) {
      expect(face).toContain('U+0100-02BA'); // contient ɓ ɗ ŋ ɲ ƴ
      expect(face).not.toContain('U+0000-00FF');
    }
  });

  it('les titres en langues nationales passent en Noto Sans', () => {
    for (const lang of ['ff', 'fuf', 'sus', 'man', 'emk']) {
      expect(rulesFor(`:is(h1, h2, h3):lang(${lang})`)).toContain("'Noto Sans'");
    }
  });

  it('les licences sont livrées avec l’application', () => {
    for (const name of ['bricolage-grotesque', 'noto-sans']) {
      expect(read(`public/licences/${name}-OFL.txt`)).toContain('SIL OPEN FONT LICENSE');
    }
  });
});

describe('messages d’erreur de champ', () => {
  it('ont la couleur d’erreur et un pictogramme, pas la seule couleur du texte', () => {
    expect(rulesFor('.field-error')).toContain('color: var(--danger)');
    expect(rulesFor('.field-error::before')).toContain("content: '!'");
  });
});
