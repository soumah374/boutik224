/** Ce que l'application sait de ses propres textes. */
import { LEGAL, type LegalDocumentKey } from '../../config/legal';

const complete = () => Object.values(LEGAL.info).every((value) => value.trim() !== '');

// Aperçu des textes « validés » pour les parcours de bout en bout : développement et version de
// démonstration seulement. La condition est écrite ici pour que la production ne l'embarque pas.
const preview = () =>
  (import.meta.env.DEV || import.meta.env.MODE === 'demo') &&
  (window as { __LEGAL_PREVIEW__?: boolean }).__LEGAL_PREVIEW__ === true;

/** Faux : projet. Marqué validé mais incomplet, il le reste. */
export const isValidated = (document: LegalDocumentKey) =>
  (LEGAL.documents[document].validated && complete()) || preview();

/** L'application peut-elle montrer exactement cette version publiée ? Jamais un projet. */
export const canShow = (document: LegalDocumentKey, version: string) =>
  LEGAL.documents[document].version === version && isValidated(document);

/** `a` est une version plus récente que `b` : « AAAA-MM-JJ », au besoin « .n ». */
export function isNewer(a: string, b: string) {
  const [dayA = '', fixA = '0'] = a.split('.');
  const [dayB = '', fixB = '0'] = b.split('.');
  return dayA === dayB ? Number(fixA) > Number(fixB) : dayA > dayB;
}
