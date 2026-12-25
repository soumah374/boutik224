// @vitest-environment node
import { read } from '../test/sources';
import { readTokens, type ThemeName } from './readTokens';

const css = read('src/styles/tokens.css');
const tokens = readTokens(css);

/** Table du §3 de la spécification de l'interface. */
const SPEC: Record<string, [light: string, dark: string]> = {
  bg: ['#FBF5EA', '#171110'],
  surface: ['#FFFFFF', '#251C18'],
  'surface-2': ['#EFE2CC', '#33271F'],
  text: ['#1C1512', '#F7EDE0'],
  'text-muted': ['#6A5A4F', '#C9B8A8'],
  'border-input': ['#8A7768', '#A08C7C'],
  primary: ['#A63D1E', '#F08A5D'],
  'on-primary': ['#FFFFFF', '#171110'],
  brand: ['#1F2A5C', '#A9B4F0'],
  accent: ['#F2A91C', '#F7BE4F'],
  'on-accent': ['#1C1512', '#171110'],
  success: ['#1E6B45', '#7CCBA0'],
  danger: ['#B3261E', '#FF9C92'],
};

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(theme: ThemeName, a: string, b: string): number {
  const [hi, lo] = [a, b].map((n) => luminance(tokens[theme][n]!)).sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

const SURFACES = ['bg', 'surface', 'surface-2'];
const TEXT_PAIRS: [string, string][] = [
  ...['text', 'text-muted', 'brand'].flatMap((fg) =>
    SURFACES.map((bg): [string, string] => [fg, bg]),
  ),
  ['on-primary', 'primary'],
  ['on-accent', 'accent'],
  ['success', 'bg'],
  ['success', 'surface'],
  ['danger', 'bg'],
  ['danger', 'surface'],
  // Étiquette pleine : texte couleur de fond sur indigo.
  ['bg', 'brand'],
];
/** Bordures de champ, contour de focus, fond de bouton : 3:1 (WCAG 1.4.11). */
const SHAPE_PAIRS: [string, string][] = [
  ...['border-input', 'brand'].flatMap((fg) => SURFACES.map((bg): [string, string] => [fg, bg])),
  ['primary', 'bg'],
  ['primary', 'surface'],
  ['danger', 'surface'],
];

describe('variables de couleur', () => {
  it.each(Object.entries(SPEC))('--%s reprend les valeurs du §3', (name, [light, dark]) => {
    expect(tokens.light[name]).toBe(light);
    expect(tokens.dark[name]).toBe(dark);
  });

  it('les deux thèmes définissent les mêmes variables, voile et bordure compris', () => {
    expect(Object.keys(tokens.dark).sort()).toEqual(Object.keys(tokens.light).sort());
    expect(tokens.light).toHaveProperty('scrim');
    expect(tokens.light).toHaveProperty('border');
  });

  it('suit le réglage du téléphone, avec un thème que l’on peut forcer', () => {
    expect(css).toMatch(
      /@media \(prefers-color-scheme: dark\)\s*{\s*:root:not\(\[data-theme='light'\]\)/,
    );
    expect(tokens.dark).toEqual(tokens.systemDark);
    expect(css).toContain('color-scheme: light');
    expect(css).toContain('color-scheme: dark');
  });

  describe.each(['light', 'dark'] as const)('contraste en thème %s', (theme) => {
    it.each(TEXT_PAIRS)('texte --%s sur --%s ≥ 4,5', (fg, bg) => {
      expect(contrast(theme, fg, bg)).toBeGreaterThanOrEqual(4.5);
    });
    it.each(SHAPE_PAIRS)('forme --%s sur --%s ≥ 3', (fg, bg) => {
      expect(contrast(theme, fg, bg)).toBeGreaterThanOrEqual(3);
    });
  });

  describe.each(['light', 'dark'] as const)('maquette en thème %s', (theme) => {
    it('motif : or et ligne claire sur indigo profond, dans les deux thèmes', () => {
      expect(tokens[theme]['motif-ground']).toBe({ light: '#1F2A5C', dark: '#2B3770' }[theme]);
      expect(tokens[theme]['motif-shape']).toBe(tokens[theme].accent);
      expect(contrast(theme, 'motif-shape', 'motif-ground')).toBeGreaterThanOrEqual(3);
      expect(contrast(theme, 'motif-line', 'motif-ground')).toBeGreaterThanOrEqual(3);
    });

    it('les contours de carte ont la teinte des champs', () => {
      expect(tokens[theme].border).toBe(tokens[theme]['border-input']);
    });

    it('texte sur un aplat de marque ≥ 4,5', () => {
      expect(contrast(theme, 'on-brand', 'brand')).toBeGreaterThanOrEqual(4.5);
    });
  });

  it('un thème peut se poser sur un bloc seul (page /style, côte à côte)', () => {
    expect(css).toMatch(/:root,\s*\[data-theme='light'\]\s*{/);
    expect(css).toMatch(/\n\[data-theme='dark'\]\s*{/);
  });

  it('le QR code reste sombre sur clair dans les deux thèmes (lecture par un appareil)', () => {
    for (const theme of ['light', 'dark'] as const) {
      expect(tokens[theme]['qr-bg']).toBe('#FFFFFF');
      expect(contrast(theme, 'qr-fg', 'qr-bg')).toBeGreaterThanOrEqual(7);
    }
  });

  it('limites connues en clair, qui imposent les règles d’usage', () => {
    // L'or ne se voit pas seul : contour foncé obligatoire, jamais en texte.
    expect(contrast('light', 'accent', 'surface')).toBeLessThan(3);
    // Terre rouge et rouge d'erreur se confondent : le danger est en contour.
    expect(contrast('light', 'primary', 'danger')).toBeLessThan(1.1);
    // Un lien indigo se distingue mal du texte : il est souligné.
    expect(contrast('light', 'brand', 'text')).toBeLessThan(3);
  });
});
