import { useQuery } from '@tanstack/react-query';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import { isCommune, isTrade, readRefs, writeRefs } from './refCache';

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

/** Communes et métiers : la dernière réponse est gardée pour la consultation hors ligne. */
function useStoredRef<T>(
  name: 'communes' | 'trades',
  isItem: (value: unknown) => value is T,
  load: () => Promise<T[] | undefined>,
) {
  const { storage } = useServices();
  return useQuery({
    queryKey: ['ref', name],
    ...options,
    initialData: () => readRefs(storage, name, isItem)?.data,
    initialDataUpdatedAt: () => readRefs(storage, name, isItem)?.at,
    queryFn: async () => {
      const data = await load();
      if (!data) throw new Error('Réponse vide.');
      writeRefs(storage, name, data);
      return data;
    },
  });
}

export function useCommunes() {
  const { api } = useServices();
  return useStoredRef<Commune>(
    'communes',
    isCommune,
    async () => (await api.GET('/api/v1/ref/communes/')).data,
  );
}

export function useTrades() {
  const { api } = useServices();
  return useStoredRef<Trade>(
    'trades',
    isTrade,
    async () => (await api.GET('/api/v1/ref/trades/')).data,
  );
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
