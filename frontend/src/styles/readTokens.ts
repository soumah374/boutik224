/** Lit tokens.css (au build et dans les tests) pour ne pas recopier les couleurs ailleurs. */
export type ThemeName = 'light' | 'dark';
type Palette = Record<string, string>;

function block(css: string, selector: string): Palette {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`Bloc introuvable dans tokens.css : ${selector}`);
  const body = css.slice(start, css.indexOf('}', start));
  return Object.fromEntries(
    [...body.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => {
      const value = m[2]!.trim();
      return [m[1]!, value.startsWith('#') ? value.toUpperCase() : value];
    }),
  );
}

export function readTokens(css: string): Record<ThemeName | 'systemDark', Palette> {
  const light = block(css, "\n[data-theme='light']");
  // Formes (rayons, tailles) communes aux deux thèmes : héritées du bloc clair.
  const shapes = Object.fromEntries(
    Object.entries(light).filter(([name]) => /^(radius|touch)/.test(name)),
  );
  return {
    light,
    dark: { ...shapes, ...block(css, "\n[data-theme='dark']") },
    systemDark: { ...shapes, ...block(css, ":root:not([data-theme='light'])") },
  };
}
