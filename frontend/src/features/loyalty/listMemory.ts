import { useQueryClient, type QueryClient } from '@tanstack/react-query';

/** Où en était la liste quand on l'a quittée. En mémoire seulement : rien sur le téléphone. */
export interface ListMemory {
  pages: number;
  /** Dernière carte ouverte. */
  cardId?: string;
  /** Hauteur de défilement au moment de l'ouvrir. */
  scroll?: number;
}

const memories = new WeakMap<QueryClient, ListMemory>();

export function useListMemory(): ListMemory {
  const client = useQueryClient();
  const memory = memories.get(client) ?? { pages: 1 };
  memories.set(client, memory);
  return memory;
}
