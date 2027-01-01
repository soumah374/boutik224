// @vitest-environment node
/**
 * Archive des textes publiés. À la publication, créer l'instantané manquant avec
 * `LEGAL_ARCHIVE=1 npx vitest run src/features/legal/archive.test.ts` : un instantané existant
 * n'est jamais réécrit.
 */
import { existsSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { LEGAL } from '../../config/legal';
import { read, ROOT } from '../../test/sources';
import {
  archiveName,
  archiveProblems,
  digest,
  publishedProblems,
  serialize,
  snapshot,
} from './snapshot';

const DIR = 'src/features/legal/archive';
const DOCUMENTS = ['terms', 'privacy', 'publicProfile'] as const;

const files = () =>
  Object.fromEntries(
    readdirSync(join(ROOT, DIR))
      .filter((file) => file.endsWith('.json') && file !== 'index.json')
      .map((file) => [file.replace(/\.json$/, ''), read(`${DIR}/${file}`)]),
  );
const index = () => JSON.parse(read(`${DIR}/index.json`)) as Record<string, string>;

it('chaque version publiée est archivée, et le texte en service est celui de l’archive', () => {
  if (process.env.LEGAL_ARCHIVE) {
    const entries = index();
    for (const document of DOCUMENTS.filter((d) => LEGAL.documents[d].validated)) {
      const text = serialize(snapshot(document, LEGAL));
      const name = archiveName(document, LEGAL.documents[document].version);
      const path = join(ROOT, DIR, `${name}.json`);
      if (existsSync(path)) continue;
      writeFileSync(path, text);
      entries[name] = digest(text);
    }
    writeFileSync(join(ROOT, DIR, 'index.json'), `${JSON.stringify(entries, null, 2)}\n`);
  }
  const current = DOCUMENTS.filter((d) => LEGAL.documents[d].validated).map((document) => ({
    name: archiveName(document, LEGAL.documents[document].version),
    text: serialize(snapshot(document, LEGAL)),
  }));
  expect(archiveProblems(current, files(), index())).toEqual([]);
  expect(publishedProblems(LEGAL, Object.keys(files()))).toEqual([]);
});

describe('contrôle de l’archive', () => {
  const name = 'terms-2027-01-01';
  const text = '{"title":"a"}\n';
  const archive = { [name]: text };
  const ledger = { [name]: digest(text) };

  it('accepte un texte publié inchangé, et les versions précédentes', () => {
    expect(archiveProblems([{ name, text }], archive, ledger)).toEqual([]);
    expect(archiveProblems([], archive, ledger)).toEqual([]);
  });

  it('refuse un texte publié modifié sans changer de version', () => {
    expect(archiveProblems([{ name, text: '{"title":"b"}\n' }], archive, ledger)).toEqual([
      expect.stringContaining('changez la version'),
    ]);
  });

  it('refuse une version publiée sans instantané', () => {
    expect(archiveProblems([{ name: 'terms-2027-02-01', text }], archive, ledger)).toEqual([
      expect.stringContaining('archive manquante'),
    ]);
  });

  it('refuse une archive retouchée, retirée ou hors registre', () => {
    expect(archiveProblems([], { [name]: 'autre' }, ledger)).toHaveLength(1);
    expect(archiveProblems([], {}, ledger)).toHaveLength(1);
    expect(archiveProblems([], archive, {})).toHaveLength(1);
  });

  it('une version publiée reste listée : retirer archive et registre ne passe pas', () => {
    const config = structuredClone(LEGAL);
    config.documents.terms.published = ['2027-01-01'];
    expect(publishedProblems(config, [name])).toEqual([]);
    expect(publishedProblems(config, [])).toEqual([expect.stringContaining(name)]);
  });

  it('un texte validé est listé parmi les publiés, et toute archive aussi', () => {
    const config = structuredClone(LEGAL);
    config.documents.terms.validated = true;
    expect(publishedProblems(config, [])).toEqual([expect.stringContaining('published')]);
    expect(publishedProblems(LEGAL, [name])).toEqual([expect.stringContaining('published')]);
  });

  it('l’instantané porte le texte tel qu’il est lu, informations comprises', () => {
    const info = Object.fromEntries(Object.keys(LEGAL.info).map((k) => [k, `valeur-${k}`]));
    const config = { ...LEGAL, info: info as unknown as typeof LEGAL.info };
    const terms = serialize(snapshot('terms', config));
    expect(terms).toContain('valeur-editor');
    expect(terms).not.toMatch(/\{[a-zA-Z]+\}/);
    expect(serialize(snapshot('privacy', config))).toContain('valeur-privacyContact');
    // Le texte de la case d'accord de la vitrine, tel qu'affiché par FE-030.
    expect(serialize(snapshot('publicProfile', config))).toContain('deviens professionnel');
    // Et celui que lit un compte déjà professionnel.
    expect(serialize(snapshot('publicProfile', config))).toContain(
      'J’ai compris : ces informations seront publiques.',
    );
  });
});
