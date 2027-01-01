import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import { LEGAL } from '../../config/legal';
import { canShow, isNewer } from './legalState';

export type PendingDocument = components['schemas']['PendingDocument'];

const LEGAL_KEY = ['legal'] as const;

/**
 * Pourquoi la preuve ne peut pas partir. `update` : l'application est à mettre à jour ;
 * `pending` : elle est en avance sur le serveur, il n'y a qu'à attendre.
 */
export type ProofFailure = 'unreadable' | 'offline' | 'update' | 'pending';

export class ProofError extends Error {
  constructor(readonly failure: ProofFailure) {
    super(failure);
  }
}

/** La version en ligne ne peut pas être montrée : de quel côté est le retard. */
const unshown = (version: string): ProofFailure =>
  isNewer(LEGAL.documents.publicProfile.version, version) ? 'pending' : 'update';

/**
 * L'accord sur les informations publiques d'une vitrine. La version en ligne est lue à l'envoi :
 * s'il y en a une, la vitrine ne se crée qu'avec la preuve.
 */
export function usePublicProfileConsent() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  const [checking, setChecking] = useState(false);
  const read = () =>
    queryClient.fetchQuery({
      queryKey: LEGAL_KEY,
      staleTime: 0,
      queryFn: async () => {
        const { data } = await api.GET('/api/v1/legal/');
        if (!data) throw new Error('Réponse vide.');
        return data;
      },
    });

  return {
    checking,
    /** La version à joindre à la demande ; `undefined` si rien n'est publié. */
    async proof(): Promise<string | undefined> {
      // Hors ligne, la lecture attendrait sans rien dire.
      if (!navigator.onLine) throw new ProofError('offline');
      setChecking(true);
      try {
        const version = (
          await read().catch(() => {
            throw new ProofError('unreadable');
          })
        ).public_profile_version;
        if (version === null) return undefined;
        if (!canShow('publicProfile', version)) throw new ProofError(unshown(version));
        return version;
      } finally {
        setChecking(false);
      }
    },
    /** Après un refus : relit et dit ce qui bloque désormais, sans réessayer l'envoi. */
    async reload(): Promise<ProofFailure | undefined> {
      const version = (await read().catch(() => undefined))?.public_profile_version;
      return version && !canShow('publicProfile', version) ? unshown(version) : undefined;
    },
  };
}
