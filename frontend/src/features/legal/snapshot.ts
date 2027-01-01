/** Instantané d'un texte tel qu'il est lu, pour l'archive. Appelé par le test seulement. */
import { createHash } from 'node:crypto';
import type { LegalConfig, LegalDocumentKey } from '../../config/legal';
import fr from '../../i18n/fr.json';
import privacy from './texts/privacy.json';
import terms from './texts/terms.json';

const TEXTS = {
  terms,
  privacy,
  publicProfile: {
    title: 'Informations publiques d’une vitrine',
    // Les deux libellés de la case : compte client, compte déjà professionnel.
    sections: (['public', 'home', 'account', 'consent', 'consentPro'] as const).map(
      (key) => fr.shop.present[key],
    ),
  },
};

export function snapshot(document: LegalDocumentKey, { info, documents }: LegalConfig) {
  const filled = JSON.stringify(TEXTS[document]).replace(
    /\{([a-zA-Z]+)\}/g,
    (whole, key: string) => {
      const value = info[key as keyof typeof info];
      return value ? JSON.stringify(value).slice(1, -1) : whole;
    },
  );
  return {
    document,
    version: documents[document].version,
    text: JSON.parse(filled) as unknown,
  };
}

export const serialize = (value: unknown) => `${JSON.stringify(value, null, 2)}\n`;

export const digest = (text: string) => createHash('sha256').update(text).digest('hex');

export const archiveName = (document: LegalDocumentKey, version: string) =>
  `${document}-${version}`;

/**
 * `current` : les textes validés aujourd'hui ; `archive` : nom -> contenu des instantanés ;
 * `index` : nom -> empreinte.
 */
export function archiveProblems(
  current: { name: string; text: string }[],
  archive: Record<string, string>,
  index: Record<string, string>,
): string[] {
  const problems = current.flatMap(({ name, text }) => {
    if (!(name in archive)) return [`${name} : archive manquante (voir archive.test.ts)`];
    return archive[name] === text
      ? []
      : [`${name} : texte publié modifié, changez la version dans config/legal.ts`];
  });
  for (const name of new Set([...Object.keys(archive), ...Object.keys(index)])) {
    const text = archive[name];
    if (text === undefined || digest(text) !== index[name]) {
      problems.push(`${name} : une archive ne se retouche ni ne se retire`);
    }
  }
  return problems;
}

/** Une version publiée reste listée dans la configuration, et archivée. */
export function publishedProblems({ documents }: LegalConfig, archived: string[]): string[] {
  const listed = Object.entries(documents).flatMap(([key, { published }]) =>
    published.map((version) => archiveName(key as LegalDocumentKey, version)),
  );
  const current = Object.entries(documents)
    .filter(([, { validated }]) => validated)
    .map(([key, { version }]) => archiveName(key as LegalDocumentKey, version));
  return [
    ...listed
      .filter((name) => !archived.includes(name))
      .map((name) => `${name} : version publiée sans archive`),
    ...[...new Set([...archived, ...current])]
      .filter((name) => !listed.includes(name))
      .map((name) => `${name} : à ajouter à « published » dans config/legal.ts`),
  ];
}
