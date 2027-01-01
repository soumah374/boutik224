import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import { clearDoubt } from '../../lib/useDoubt';

export type Profile = components['schemas']['Profile'];
export type ProfileUpdate = components['schemas']['PatchedProfileUpdateRequest'];
export type Consents = components['schemas']['Consents'];

export const PROFILE_KEY = ['me'] as const;
export const CONSENTS_KEY = ['me', 'consents'] as const;

export function useProfile({ enabled = true }: { enabled?: boolean } = {}) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: PROFILE_KEY,
    enabled,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/me/');
      if (!data) throw new Error('Réponse vide.');
      // Lu de nouveau : plus de doute sur ce que le compte a accepté (FE-043).
      clearDoubt(queryClient, PROFILE_KEY);
      return data;
    },
  });
}

export function useUpdateProfile() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ProfileUpdate) => {
      const { data } = await api.PATCH('/api/v1/me/', { body });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onSuccess: (data) => queryClient.setQueryData(PROFILE_KEY, data),
  });
}

export function useConsents() {
  const { api } = useServices();
  return useQuery({
    queryKey: CONSENTS_KEY,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/me/consents/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}

/**
 * Pas de mise à jour optimiste : le consentement est une donnée à portée légale, l'écran ne doit
 * jamais afficher « accordé » tant que le serveur ne l'a pas confirmé (et il fournit la date).
 */
export function useUpdateConsents() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (marketing: boolean) => {
      const { data } = await api.PATCH('/api/v1/me/consents/', { body: { marketing } });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onSuccess: (data) => queryClient.setQueryData(CONSENTS_KEY, data),
  });
}

export function useDeleteAccount() {
  const { api } = useServices();
  return useMutation({
    mutationFn: async () => {
      await api.DELETE('/api/v1/me/');
    },
  });
}
