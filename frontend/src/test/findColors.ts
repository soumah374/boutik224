/** Couleurs écrites en dur dans un fichier (le chemin sert à choisir la façon de le lire). */
import { withoutComments } from './sources';

const NAMED = 'white|black|red|green|blue|gray|grey|orange|yellow|gold|silver|purple|brown|pink';

export function findColors(path: string, content: string): string[] {
  const source = withoutComments(content);
  const found = source.match(/#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch)\(/g) ?? [];
  if (path.endsWith('.css')) {
    found.push(...(source.match(new RegExp(`:[^;{}]*\\b(?:${NAMED})\\b(?!-)`, 'gi')) ?? []));
  }
  return found;
}

/** Vrai si l'or sert de couleur de texte. */
export function usesAccentAsText(path: string, content: string): boolean {
  return path.endsWith('.css') && /(^|[\s;{])color:\s*var\(--accent\)/.test(content);
}
