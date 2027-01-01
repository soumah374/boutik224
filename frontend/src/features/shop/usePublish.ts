/** Mise en ligne : `phone_verified` -> `active`. La réponse perdue se tranche en relisant l'état. */
import { useIsMutating, useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiError, mayHaveSucceeded } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { raiseDoubt } from '../../lib/useDoubt';
import { fetchMyShop, MY_SHOP_KEY, reloadProfile, type Shop } from './shopApi';

const PUBLISH_KEY = ['shops', 'publish'];

export const REQUIREMENTS = ['name', 'trades', 'quartier', 'photo'] as const;
export type Requirement = (typeof REQUIREMENTS)[number];

/** Ce qui manque d'après la vitrine lue. Le serveur tranche à l'envoi. */
export function missingFrom(shop: Shop): Requirement[] {
  const absent: Record<Requirement, boolean> = {
    name: !shop.name?.trim(),
    trades: shop.trades.length === 0,
    quartier: !shop.quartier,
    photo: shop.photos.length === 0,
  };
  return REQUIREMENTS.filter((item) => absent[item]);
}

/** `details.missing` d'un 422 `shop_incomplete`. */
export function refusedFor(error: unknown): Requirement[] {
  if (!(error instanceof ApiError) || error.code !== 'shop_incomplete') return [];
  const missing: unknown = error.details.missing;
  return Array.isArray(missing) ? REQUIREMENTS.filter((item) => missing.includes(item)) : [];
}

export function usePublish() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  // Partie d'un écran quitté puis rouvert, la demande est encore en cours.
  const sending = useIsMutating({ mutationKey: PUBLISH_KEY }) > 0;
  const mutation = useMutation({
    mutationKey: PUBLISH_KEY,
    // Hors ligne, échouer tout de suite : un envoi en attente partirait plus tard.
    networkMode: 'always',
    mutationFn: async (shopId: number): Promise<Shop> => {
      try {
        const { data } = await api.POST('/api/v1/shops/{shop_id}/activate/', {
          params: { path: { shop_id: shopId } },
        });
        if (!data) throw new Error('Réponse vide.');
        return data;
      } catch (error) {
        const stale = error instanceof ApiError && error.code === 'invalid_transition';
        if (!stale && !mayHaveSucceeded(error)) throw error;
        // Déjà en ligne ? Réponse perdue, ou mise en ligne depuis un autre appareil.
        const mine = await fetchMyShop(api).catch(() => undefined);
        if (mine === undefined) await raiseDoubt(queryClient, MY_SHOP_KEY, 'publish');
        if (mine?.status === 'active') return mine;
        if (mine) queryClient.setQueryData(MY_SHOP_KEY, mine);
        throw error;
      }
    },
    onSuccess: async (shop) => {
      await queryClient.cancelQueries({ queryKey: MY_SHOP_KEY });
      queryClient.setQueryData(MY_SHOP_KEY, shop);
      // « Vitrine introuvable », gardé d'une visite d'avant la mise en ligne.
      queryClient.removeQueries({ queryKey: ['shop-public', shop.id] });
    },
    onError: (error) => {
      if (!(error instanceof ApiError)) return;
      if (error.code === 'shop_incomplete') {
        return queryClient.invalidateQueries({ queryKey: MY_SHOP_KEY });
      }
      if (error.code === 'not_professional') return reloadProfile(queryClient);
    },
  });

  const publish = (shopId: number) => {
    // Lu au moment même : deux appuis peuvent précéder le rendu qui grise le bouton.
    if (queryClient.isMutating({ mutationKey: PUBLISH_KEY }) > 0) return;
    mutation.mutate(shopId);
  };

  // En ligne après un échec : la réponse s'était perdue, la confirmation reste due.
  const published = mutation.isSuccess || mutation.isError;
  return { publish, sending, published, error: mutation.error };
}
