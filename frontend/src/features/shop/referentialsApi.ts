import { useQuery } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';

export type Commune = components['schemas']['Commune'];
export type Trade = components['schemas']['Trade'];

/**
 * Les référentiels changent rarement : cache mémoire d'une heure partagé par tout
 * l'application. La revalidation ETag / 304 est assurée par le cache HTTP du navigateur
 * (le serveur envoie ETag et Cache-Control) ; le client ne voit jamais le 304 lui-même.
 */
const REF_STALE_MS = 60 * 60 * 1000;
const REF_GC_MS = 24 * 60 * 60 * 1000;
const options = { staleTime: REF_STALE_MS, gcTime: REF_GC_MS } as const;

export function useCommunes() {
  const { api } = useServices();
  return useQuery({
    queryKey: ['ref', 'communes'],
    ...options,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/ref/communes/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}

export function useTrades() {
  const { api } = useServices();
  return useQuery({
    queryKey: ['ref', 'trades'],
    ...options,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/ref/trades/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}

export function useCategories() {
  const { api } = useServices();
  return useQuery({
    queryKey: ['ref', 'categories'],
    ...options,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/ref/categories/');
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
  });
}
