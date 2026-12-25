import { useQueryClient, type QueryClient } from '@tanstack/react-query';

/**
 * Saisie en cours d'une vitrine, commune aux instances successives du formulaire : la personne peut
 * envoyer, partir, revenir et reprendre sa saisie avant la réponse du premier envoi.
 */
interface ShopDraft {
  /** Quelque chose a été saisi depuis le dernier envoi. */
  typed: boolean;
  /** Vitrine créée pendant que la saisie continuait : la suite la modifie. */
  createdId?: number;
}

// Attaché au cache, qui est recréé à chaque session : rien ne passe d'un compte à l'autre.
const drafts = new WeakMap<QueryClient, ShopDraft>();

export function useShopDraft(): ShopDraft {
  const queryClient = useQueryClient();
  let draft = drafts.get(queryClient);
  if (!draft) {
    draft = { typed: false };
    drafts.set(queryClient, draft);
  }
  return draft;
}
