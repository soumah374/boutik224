// @vitest-environment node
import { LEGAL, type LegalConfig } from './legal';
import type { ContactConfig } from './contact';
import { legalProblems } from './legalFormat';

const info = Object.fromEntries(
  Object.keys(LEGAL.info).map((key) => [key, 'exemple']),
) as unknown as LegalConfig['info'];

const draft = { version: '2027-01-01', validated: false, published: [] };
const done = { version: '2027-01-01', validated: true, published: [] };
const reachable: ContactConfig = {
  whatsapp: '',
  phone: '',
  email: 'aide@exemple.invalid',
  hours: [],
};
const valid: LegalConfig = { info, documents: { terms: done, privacy: done, publicProfile: done } };

describe('configuration des textes', () => {
  it('le fichier livré est cohérent', () => {
    expect(legalProblems(LEGAL)).toEqual([]);
  });

  it('demande les douze informations inconnues du code', () => {
    expect(Object.keys(LEGAL.info).sort()).toEqual(
      [
        'editor',
        'address',
        'registration',
        'privacyContact',
        'host',
        'hostCountry',
        'minimumAge',
        'applicableLaw',
        'consentRetention',
        'backupRetention',
        'serverLogRetention',
        'smsLogRetention',
      ].sort(),
    );
  });

  it('accepte un projet incomplet et un texte validé complet', () => {
    const empty = Object.fromEntries(
      Object.keys(info).map((k) => [k, '']),
    ) as unknown as typeof info;
    expect(
      legalProblems({
        info: empty,
        documents: { terms: draft, privacy: draft, publicProfile: draft },
      }),
    ).toEqual([]);
    expect(legalProblems(valid, reachable)).toEqual([]);
  });

  it.each(Object.keys(info))('interdit de valider un texte sans « %s »', (key) => {
    for (const blank of ['', '   ']) {
      const problems = legalProblems({ ...valid, info: { ...info, [key]: blank } }, reachable);
      expect(problems).toEqual([expect.stringContaining(key)]);
    }
  });

  it('interdit aussi de valider le seul texte de la vitrine', () => {
    const config = {
      info: { ...info, editor: '' },
      documents: { terms: draft, privacy: draft, publicProfile: done },
    };
    expect(legalProblems(config, reachable)).toHaveLength(1);
  });

  it.each(['', '1', '2027-1-1', '2027-01-01.0', '2027-01-01.100', '2027-13-01', 'v2027-01-01'])(
    'refuse la version « %s », que l’API refuserait',
    (version) => {
      const config = {
        ...valid,
        documents: { ...valid.documents, terms: { ...done, version } },
      };
      expect(legalProblems(config, reachable)).toEqual([expect.stringMatching(/^terms/)]);
    },
  );

  it('accepte une correction d’une même date', () => {
    const terms = { version: '2027-01-01.2', validated: true, published: [] };
    expect(
      legalProblems({ ...valid, documents: { ...valid.documents, terms } }, reachable),
    ).toEqual([]);
  });

  it('conditions et confidentialité se publient ensemble', () => {
    const config = { ...valid, documents: { ...valid.documents, privacy: draft } };
    expect(legalProblems(config, reachable)).toEqual([expect.stringContaining('ensemble')]);
  });

  it('interdit de valider sans aucun moyen de joindre l’équipe : les textes y renvoient', () => {
    const none: ContactConfig = { whatsapp: '', phone: '', email: '', hours: [] };
    expect(legalProblems(valid, none)).toEqual([expect.stringContaining('config/contact.ts')]);
  });
});
