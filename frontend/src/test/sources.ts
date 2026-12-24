/** Lecture des fichiers du projet pour les tests qui portent sur le style lui-même. */
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';

export const ROOT = resolve(process.cwd());

export const read = (path: string) => readFileSync(join(ROOT, path), 'utf8');

function walk(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    return entry.isDirectory() ? walk(path) : [relative(ROOT, path)];
  });
}

/** Fichiers livrés sous `src/` (hors tests, aides de test et code généré). */
export function sourceFiles(pattern: RegExp): string[] {
  return walk(join(ROOT, 'src')).filter(
    (path) =>
      pattern.test(path) &&
      !/\.test\.tsx?$|Mocks\.ts$|^src\/test\/|^src\/api\/generated\//.test(path),
  );
}

/** Fichiers copiés tels quels dans la version livrée. */
export function publicFiles(pattern: RegExp): string[] {
  return walk(join(ROOT, 'public')).filter((path) => pattern.test(path));
}

export const withoutComments = (source: string) => source.replace(/\/\*[\s\S]*?\*\//g, '');
