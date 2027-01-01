import { useQuery, useQueryClient } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import { canShow } from './legalState';

export type PendingDocument = components['schemas']['PendingDocument'];
export type LegalVersions = components['schemas']['LegalVersions'];

const LEGAL_KEY = ['legal'] as const;

/**
 * L'accord sur les informations publiques d'une vitrine : la version en ligne n'est lue que si la
 * case est montrée. Sans réponse, la vitrine se crée sans ce champ, facultatif côté serveur.
 */
export function usePublicProfileConsent(shown: boolean) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  const query = {
    queryKey: LEGAL_KEY,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/legal/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  };
  useQuery({ ...query, enabled: shown });
  /** La version en ligne, telle que lue en dernier. */
  const online = () =>
    queryClient.getQueryData<LegalVersions>(LEGAL_KEY)?.public_profile_version ?? null;

  return {
    online,
    /** À envoyer : seulement si le texte montré est exactement celui en ligne. */
    version: () => {
      const version = online();
      return shown && version && canShow('publicProfile', version) ? version : undefined;
    },
    /** Après un refus : relit, sans réessayer l'envoi. */
    reload: () => queryClient.fetchQuery({ ...query, staleTime: 0 }).catch(() => undefined),
  };
}
