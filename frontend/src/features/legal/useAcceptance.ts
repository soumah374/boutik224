/**
 * Envoi de l'accord. Rien n'est affirmé sans réponse du serveur : réponse perdue, le profil est
 * relu ; relecture impossible, on dit qu'on ne sait pas. Aucun renvoi automatique.
 *
 * `lib/useDoubt` (FE-049) tient le même doute d'une page à l'autre : à raccorder après sa fusion.
 */
import { onlineManager, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { ApiError } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { PROFILE_KEY, type Profile } from '../profile/profileApi';
import type { PendingDocument } from './legalApi';

export type Problem =
  | { kind: 'required' | 'offline' | 'changed' | 'notPublished' | 'notRecorded' }
  | { kind: 'unknown' | 'refused'; error: unknown };

const OUTDATED = ['legal_version_outdated', 'legal_document_missing'];

/** La demande a pu être enregistrée : réponse perdue, illisible, ou erreur du serveur. */
const mayHaveSucceeded = (error: unknown) =>
  !(error instanceof ApiError) ||
  (!error.reconnect && !error.resumable && (error.status === 0 || error.status >= 500));

export function useAcceptance(onOutdated: () => void) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  const [problem, setProblem] = useState<Problem>();
  const [sending, setSending] = useState(false);
  const busy = useRef(false);

  /** Le profil à jour, ou `undefined` sans réponse. */
  const reread = async () => {
    // Hors ligne, la lecture attendrait sans rien dire.
    if (!onlineManager.isOnline() || !navigator.onLine) return undefined;
    // Une lecture partie avant l'envoi dirait l'ancien état.
    await queryClient.cancelQueries({ queryKey: PROFILE_KEY });
    try {
      await queryClient.refetchQueries({ queryKey: PROFILE_KEY }, { throwOnError: true });
    } catch {
      return undefined;
    }
    return queryClient.getQueryData<Profile>(PROFILE_KEY);
  };

  /** Après un doute : ce que le serveur dit tranche. Rien en attente : l'écran s'en va. */
  const settle = async (error: unknown) => {
    const profile = await reread();
    setProblem(profile ? { kind: 'notRecorded' } : { kind: 'unknown', error });
  };

  const failed = async (error: unknown) => {
    const code = error instanceof ApiError ? error.code : undefined;
    if (code && OUTDATED.includes(code)) {
      onOutdated();
      setProblem({ kind: 'changed' });
      await reread();
    } else if (code === 'legal_not_published') {
      setProblem({ kind: 'notPublished' });
    } else if (mayHaveSucceeded(error)) {
      await settle(error);
    } else {
      setProblem({ kind: 'refused', error });
    }
  };

  /** Une demande à la fois. `task` rend vrai quand plus rien ne doit partir. */
  const exclusively = async (task: () => Promise<boolean | void>) => {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    if (await task()) return;
    busy.current = false;
    setSending(false);
  };

  /** `shown` : les textes réellement à l'écran, eux seuls. */
  const send = (shown: PendingDocument[]) =>
    exclusively(async () => {
      if (!navigator.onLine) return setProblem({ kind: 'offline' });
      setProblem(undefined);
      try {
        const body = Object.fromEntries(
          shown.map(({ document, version }) => [`${document}_version`, version]),
        );
        const { data } = await api.POST('/api/v1/me/legal-acceptances/', { body });
        if (!data) throw new Error('Réponse vide.');
        await queryClient.cancelQueries({ queryKey: PROFILE_KEY });
        queryClient.setQueryData<Profile>(
          PROFILE_KEY,
          (profile) => profile && { ...profile, legal: data },
        );
        // Accepté : l'écran s'en va, un second appui n'a plus rien à envoyer.
        return data.pending.length === 0;
      } catch (error) {
        await failed(error);
      }
    });

  return {
    problem,
    sending,
    send,
    require: () => setProblem({ kind: 'required' }),
    check: () => exclusively(() => settle(problem && 'error' in problem ? problem.error : null)),
    /** Plus rien n'est en ligne : plus rien n'est demandé. */
    forget: () =>
      queryClient.setQueryData<Profile>(
        PROFILE_KEY,
        (profile) => profile && { ...profile, legal: { published: false, pending: [] } },
      ),
  };
}
