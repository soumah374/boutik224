/**
 * Écriture dont ni la réponse ni la relecture ne sont arrivées : ce que l'écran a lu n'est plus
 * sûr. Le doute est gardé dans le cache de la session, donc d'une page à l'autre, jusqu'à la
 * prochaine lecture réussie.
 */
import {
  onlineManager,
  useQuery,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, CLIENT_ERROR_CODES } from '../api/errors';

const doubtKey = (truth: QueryKey) => ['doubt', ...truth];

/** `about` : ce qui est incertain, pour le dire. `truth` : la lecture qui tranchera. */
export async function raiseDoubt(queryClient: QueryClient, truth: QueryKey, about: string) {
  // Une lecture partie avant l'écriture lèverait le doute avec l'ancien état.
  await queryClient.cancelQueries({ queryKey: truth, exact: true });
  // Sans cela, le doute s'effacerait tout seul une fois la page quittée.
  queryClient.setQueryDefaults(['doubt'], { gcTime: Infinity });
  queryClient.setQueryData(doubtKey(truth), about);
}

/** À appeler après chaque lecture réussie. */
export function clearDoubt(queryClient: QueryClient, truth: QueryKey) {
  if (queryClient.getQueryData(doubtKey(truth))) {
    queryClient.setQueryData(doubtKey(truth), null);
  }
}

export interface Doubt {
  about: string | null;
  /** Relit. Un échec laisse le doute, et se lit dans `error`. */
  check: () => void;
  error: unknown;
}

/** À appeler une fois par écran : il relit à l'arrivée, au retour du réseau et au retour sur l'écran. */
export function useDoubt(truth: QueryKey): Doubt {
  const queryClient = useQueryClient();
  const key = JSON.stringify(truth);
  const { data: about = null } = useQuery<string | null>({
    queryKey: doubtKey(truth),
    queryFn: () => null,
    enabled: false,
    gcTime: Infinity,
  });
  const [error, setError] = useState<unknown>(null);

  const check = useCallback(() => {
    // Hors ligne, la lecture attendrait sans rien dire.
    if (!onlineManager.isOnline() || navigator.onLine === false) {
      const code = CLIENT_ERROR_CODES.network;
      setError(new ApiError({ status: 0, code, message: 'Hors ligne.' }));
      return;
    }
    setError(null);
    void queryClient
      .refetchQueries(
        { queryKey: JSON.parse(key) as QueryKey, exact: true },
        // Deux signaux rapprochés ne font qu'une lecture.
        { cancelRefetch: false, throwOnError: true },
      )
      .catch(setError);
  }, [queryClient, key]);

  // De retour sur un écran resté en doute.
  useEffect(() => {
    if (!queryClient.getQueryData(doubtKey(JSON.parse(key) as QueryKey))) return;
    // Différé : à cet instant la lecture de la page n'est pas encore abonnée, et ne partirait pas.
    const timer = setTimeout(check);
    return () => clearTimeout(timer);
  }, [queryClient, key, check]);

  const unsure = about !== null;
  useEffect(() => {
    if (!unsure) return;
    const onVisible = () => {
      if (document.visibilityState !== 'hidden') check();
    };
    window.addEventListener('online', check);
    window.addEventListener('focus', onVisible);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener('online', check);
      window.removeEventListener('focus', onVisible);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [unsure, check]);

  return { about, check, error };
}

/** Appelé quand un doute vu par cet écran est levé, pour en dire le résultat. */
export function useDoubtLifted(about: string | null, onLifted: (was: string) => void) {
  const was = useRef(about);
  const latest = useRef(onLifted);
  latest.current = onLifted;
  useEffect(() => {
    const previous = was.current;
    was.current = about;
    if (previous && !about) latest.current(previous);
  }, [about]);
}
