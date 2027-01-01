/** Sujets de l'aide et ancres de leurs questions. Les textes sont dans `help.*` de `fr.json`. */
export interface Topic {
  /** Ancre du sujet. */
  id: string;
  /** Clé de `help.topics`. */
  key: string;
  questions: Question[];
}

export type Action = 'profile' | 'shop' | 'present' | 'contact';

export interface Question {
  /** Ancre de la question, et clé de `help.questions`. À ne pas renommer : des liens la portent. */
  id: string;
  /** Liens d'action sous la réponse. */
  actions?: Action[];
}

export const CONTACT_ID = 'contact';

export const TOPICS: Topic[] = [
  {
    id: 'se-connecter',
    key: 'login',
    questions: [
      { id: 'comment-me-connecter' },
      { id: 'code-non-recu', actions: ['contact'] },
      { id: 'trop-d-essais', actions: ['contact'] },
      { id: 'compte-desactive', actions: ['contact'] },
      { id: 'code-secret' },
    ],
  },
  {
    id: 'ma-vitrine',
    key: 'shop',
    questions: [
      { id: 'creer-ma-vitrine', actions: ['present'] },
      { id: 'vitrine-visible', actions: ['shop', 'contact'] },
      { id: 'qr-code', actions: ['shop'] },
      { id: 'partager-ma-vitrine', actions: ['shop'] },
      { id: 'modifier-ma-vitrine', actions: ['shop'] },
      { id: 'numero-affiche' },
      { id: 'signaler-une-vitrine', actions: ['contact'] },
    ],
  },
  {
    id: 'mes-photos',
    key: 'photos',
    questions: [
      { id: 'ajouter-des-photos', actions: ['shop'] },
      { id: 'photo-refusee' },
      { id: 'ranger-mes-photos', actions: ['shop'] },
    ],
  },
  {
    id: 'mes-cartes',
    key: 'cards',
    questions: [{ id: 'cartes-de-fidelite' }, { id: 'a-quoi-sert-une-carte' }],
  },
  {
    id: 'mon-compte',
    key: 'account',
    questions: [
      { id: 'modifier-mon-nom', actions: ['profile'] },
      { id: 'mes-appareils', actions: ['profile', 'contact'] },
      { id: 'messages-de-publicite', actions: ['profile'] },
      { id: 'supprimer-mon-compte', actions: ['profile', 'contact'] },
      { id: 'sans-reseau' },
    ],
  },
];

/** Le sujet d'une ancre, celle du sujet ou d'une de ses questions. */
export const topicOf = (anchor: string) =>
  TOPICS.find((topic) => topic.id === anchor || topic.questions.some(({ id }) => id === anchor));
