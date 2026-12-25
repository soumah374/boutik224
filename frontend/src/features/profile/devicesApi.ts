import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';

export type Device = components['schemas']['Device'];

export const DEVICES_KEY = ['auth', 'devices'] as const;

/** Extrait le curseur de l'URL `next` renvoyée par l'API. */
function cursorOf(next: string | null | undefined): string | undefined {
  if (!next) return undefined;
  try {
    return new URL(next).searchParams.get('cursor') ?? undefined;
  } catch {
    return undefined;
  }
}

export function useDevices() {
  const { api } = useServices();
  return useInfiniteQuery({
    queryKey: DEVICES_KEY,
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET('/api/v1/auth/devices/', {
        params: { query: pageParam ? { cursor: pageParam } : {} },
      });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    getNextPageParam: (last) => cursorOf(last.next),
  });
}

export function useRevokeDevice() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id }: Device) => {
      await api.DELETE('/api/v1/auth/devices/{device_id}/', {
        params: { path: { device_id: id } },
      });
    },
    // Succès comme 404 (déjà disparu) : la liste du serveur fait foi.
    // Sauf cet appareil révoqué : la session est finie, relire la liste renverrait un jeton révoqué.
    onSettled: (_data, error, device) =>
      device.is_current && !error
        ? undefined
        : queryClient.invalidateQueries({ queryKey: DEVICES_KEY }),
  });
}
