import { useMutation } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { getOrCreateDeviceId } from '../../api/tokens';

export function useRequestOtp(onSettled?: (error: unknown) => void) {
  const { api } = useServices();
  return useMutation({
    // Hors ligne, échouer tout de suite : une demande mise en attente partirait au retour du
    // réseau et annulerait le code que la personne a pu recevoir entre-temps.
    networkMode: 'always',
    mutationFn: async (phone: string) => {
      const { data } = await api.POST('/api/v1/auth/otp/', { body: { phone } });
      return data;
    },
    onSettled: (_data, error) => onSettled?.(error),
  });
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
  const { api, tokens, sessionExpired, storage, verifyBlocks } = useServices();
  return useMutation({
    networkMode: 'always',
    mutationFn: async (input: { phone: string; code: string }) => {
      const { data } = await api.POST('/api/v1/auth/verify/', {
        body: { ...input, device_id: getOrCreateDeviceId(storage) },
      });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onMutate: ({ phone }) => verifyBlocks.clearExpired(phone),
    onError: (error, { phone }) => {
      if (!(error instanceof ApiError)) return;
      if (error.status === 429) verifyBlocks.block(phone, error.retryAfter);
      // Code lu puis refusé (ou compte désactivé) : le blocage de ce numéro est levé.
      else if (error.status === 401 || error.status === 403) verifyBlocks.clear(phone);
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
