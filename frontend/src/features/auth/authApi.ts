import { useMutation } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router-dom';
import { ApiError, CLIENT_ERROR_CODES } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { getOrCreateDeviceId } from '../../api/tokens';
import type { SendOutcome, SmsTicket } from './smsGuard';
import type { CodePath } from './verifyBlocks';

/** Un refus du serveur, ou un envoi resté sur l'appareil : aucun SMS n'est parti. */
export function sendOutcome(error: unknown): SendOutcome {
  if (!(error instanceof ApiError)) return 'unknown';
  if (error.status === 400 || error.status === 429 || error.status === 503) return 'failed';
  const offline = error.code === CLIENT_ERROR_CODES.network && !navigator.onLine;
  return offline ? 'failed' : 'unknown';
}

/** 503 : rien n'est parti, mais un SMS d'une autre tentative peut encore arriver. */
export const isUnavailable = (error: unknown) => error instanceof ApiError && error.status === 503;

export function useRequestOtp(onSettled?: (error: unknown) => void) {
  const { api, smsChallenges, smsGuard } = useServices();
  const mutation = useMutation({
    // Hors ligne, échouer tout de suite : une demande mise en attente partirait au retour du
    // réseau, et la personne recevrait un SMS qu'elle n'attend plus.
    networkMode: 'always',
    mutationFn: async ({ phone, ticket }: { phone: string; ticket: SmsTicket }) => {
      const rank = smsChallenges.begin();
      try {
        const { data } = await api.POST('/api/v1/auth/otp/', { body: { phone } });
        // Ici plutôt que dans l'écran : la réponse compte même si la personne l'a quitté.
        if (data) smsChallenges.save(rank, phone, data.challenge_id, data.expires_in);
        ticket.settle('sent');
        return data;
      } catch (error) {
        ticket.settle(sendOutcome(error));
        throw error;
      }
    },
    onSettled: (_data, error) => onSettled?.(error),
  });
  /** Seule façon de demander un SMS : la garde commune peut refuser, et rien ne part alors. */
  const send = (phone: string, onSuccess?: () => void) => {
    const ticket = smsGuard.take(phone);
    if (!ticket) return;
    smsChallenges.keepOnly(phone);
    mutation.mutate({ phone, ticket }, { ...(onSuccess && { onSuccess }) });
  };
  return { ...mutation, send };
}

/**
 * Où aller une fois connecté : la page demandée avant la connexion, sinon le profil. Un chemin de
 * l'application seulement : ni adresse externe, ni antibarre, ni caractère de contrôle (que les
 * navigateurs ignorent ou lisent comme un « / »).
 */
export function useLoginDestination(): string {
  const from = (useLocation().state as { from?: unknown } | null)?.from;
  return typeof from === 'string' && /^\/(?![/\\])[^\\\p{Cc}]*$/u.test(from) ? from : '/profil';
}

/** La session ouverte, c'est `LoginPage` qui quitte le formulaire. */
export function useVerifyOtp() {
  const { api, tokens, sessionExpired, storage, verifyBlocks, smsChallenges } = useServices();
  return useMutation({
    networkMode: 'always',
    mutationFn: async ({ phone, code, path }: { phone: string; code: string; path: CodePath }) => {
      // Sans identifiant, le serveur essaie le code de l'équipe et lui seul.
      const challenge = path === 'sms' ? smsChallenges.latest() : undefined;
      const { data } = await api.POST('/api/v1/auth/verify/', {
        body: {
          phone,
          code,
          device_id: getOrCreateDeviceId(storage),
          ...(challenge && { challenge_id: challenge.id }),
        },
      });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onMutate: ({ phone, path }) => verifyBlocks.clearExpired(phone, path),
    onError: (error, { phone, path }) => {
      if (!(error instanceof ApiError)) return;
      if (error.status === 429) verifyBlocks.block(phone, path, error.retryAfter);
      // Code lu puis refusé (ou compte désactivé) : le blocage de ce numéro est levé.
      else if (error.status === 401 || error.status === 403) verifyBlocks.clear(phone, path);
    },
    onSuccess: (data, { phone }) => {
      verifyBlocks.clear(phone);
      tokens.set({ access: data.access, refresh: data.refresh });
      sessionExpired.set(false);
    },
  });
}

export function useLogout() {
  const { api, tokens, sessionExpired, leaving } = useServices();
  const navigate = useNavigate();
  return useMutation({
    // Hors ligne, ne pas attendre le réseau pour fermer la session de cet appareil.
    networkMode: 'always',
    // Quelle que soit la réponse (204, 401 « déjà déconnecté », réseau absent), on quitte la session.
    onMutate: () => ({ session: tokens.sessionId() }),
    mutationFn: async () => {
      try {
        await api.POST('/api/v1/auth/logout/');
      } catch {
        // ignoré volontairement : la déconnexion locale prime
      }
    },
    onSettled: (_data, _error, _input, started) => {
      // Un autre compte s'est connecté entre-temps : cette déconnexion ne le concerne pas.
      if (tokens.hasSession() && tokens.sessionId() !== started?.session) return;
      leaving.set(true);
      tokens.clear();
      sessionExpired.set(false);
      navigate('/', { replace: true });
    },
  });
}
