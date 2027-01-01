/** Sujets de l'aide et ancres de leurs questions. Les textes sont dans `help.*` de `fr.json`. */
export interface Topic {
  /** Ancre du sujet. */
  id: string;
  /** Clé de `help.topics`. */
  key: string;
  questions: Question[];
}

export interface Question {
  /** Ancre de la question, et clé de `help.questions`. À ne pas renommer : des liens la portent. */
  id: string;
  /** Lien d'action sous la réponse. */
  action?: 'profile' | 'shop' | 'contact';
}

export const CONTACT_ID = 'contact';

export const TOPICS: Topic[] = [
  {
    id: 'se-connecter',
    key: 'login',
    questions: [
      { id: 'comment-me-connecter' },
      { id: 'code-non-recu', action: 'contact' },
      { id: 'trop-d-essais', action: 'contact' },
      { id: 'compte-desactive', action: 'contact' },
      { id: 'code-secret' },
    ],
  },
  {
    id: 'ma-vitrine',
    key: 'shop',
    questions: [
      { id: 'creer-ma-vitrine', action: 'shop' },
      { id: 'vitrine-visible', action: 'shop' },
      { id: 'modifier-ma-vitrine', action: 'shop' },
      { id: 'numero-affiche' },
      { id: 'signaler-une-vitrine', action: 'contact' },
    ],
  },
  {
    id: 'mes-photos',
    key: 'photos',
    questions: [
      { id: 'ajouter-des-photos', action: 'shop' },
      { id: 'photo-refusee' },
      { id: 'ranger-mes-photos', action: 'shop' },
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
      { id: 'modifier-mon-nom', action: 'profile' },
      { id: 'mes-appareils', action: 'profile' },
      { id: 'messages-de-publicite', action: 'profile' },
      { id: 'supprimer-mon-compte', action: 'profile' },
      { id: 'sans-reseau' },
    ],
  },
];

/** Le sujet d'une ancre, celle du sujet ou d'une de ses questions. */
export const topicOf = (anchor: string) =>
  TOPICS.find((topic) => topic.id === anchor || topic.questions.some(({ id }) => id === anchor));
