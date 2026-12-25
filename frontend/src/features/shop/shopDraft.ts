import { useQueryClient, type QueryClient } from '@tanstack/react-query';
import { useServices } from '../../app/ServicesContext';

/**
 * Saisie en cours d'une vitrine, commune aux instances successives du formulaire : la personne peut
 * envoyer, partir, revenir, reprendre sa saisie et même la renvoyer avant la première réponse.
 */
export interface ShopDraft {
  /** Quelque chose a été saisi depuis le dernier envoi. */
  typed: boolean;
  /** Vitrine créée par ce formulaire : la suite la modifie. */
  createdId?: number;
  /**
   * Envoie après la fin des envois précédents, réussis ou non. Rend vrai si une saisie ou un autre
   * envoi a suivi : cette réponse n'est plus la dernière et ne doit pas quitter le formulaire.
   * Session changée pendant l'attente : l'envoi est abandonné, il partirait sous un autre compte.
   */
  send(work: () => Promise<unknown>): Promise<boolean>;
}

/** La session d'un envoi en attente a pris fin : son formulaire n'est plus à l'écran. */
class SessionChanged extends Error {}

function createDraft(sessionId: () => number): ShopDraft {
  let last: Promise<unknown> = Promise.resolve();
  let sends = 0;
  const draft: ShopDraft = {
    typed: false,
    async send(work) {
      const mine = ++sends;
      draft.typed = false;
      const session = sessionId();
      const run = last.then(() => {
        if (sessionId() !== session) throw new SessionChanged();
        return work();
      });
      last = run.catch(() => undefined);
      await run;
      return draft.typed || mine !== sends;
    },
  };
  return draft;
}

// Attaché au cache, qui est recréé à chaque session : rien ne passe d'un compte à l'autre.
const drafts = new WeakMap<QueryClient, ShopDraft>();

export function useShopDraft(): ShopDraft {
  const queryClient = useQueryClient();
  const { tokens } = useServices();
  let draft = drafts.get(queryClient);
  if (!draft) {
    draft = createDraft(tokens.sessionId);
    drafts.set(queryClient, draft);
  }
  return draft;
}
