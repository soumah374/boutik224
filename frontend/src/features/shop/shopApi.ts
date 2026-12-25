import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError } from '../../api/errors';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';

export type Shop = components['schemas']['Shop'];
export type ShopWrite = components['schemas']['ShopWriteRequest'];
export type ShopPatch = components['schemas']['PatchedShopWriteRequest'];

export const MY_SHOP_KEY = ['shops', 'mine'] as const;

/** Ma vitrine ; `null` quand je n'en ai pas encore (404). */
export function useMyShop() {
  const { api } = useServices();
  return useQuery({
    queryKey: MY_SHOP_KEY,
    queryFn: async (): Promise<Shop | null> => {
      try {
        const { data } = await api.GET('/api/v1/shops/mine/');
        if (!data) throw new Error('Réponse vide.');
        return data;
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
  });
}

export function useCreateShop() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ShopWrite) => {
      const { data } = await api.POST('/api/v1/shops/', { body });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onSuccess: (shop) => queryClient.setQueryData(MY_SHOP_KEY, shop),
    // Créée ailleurs entre-temps : la réponse « pas de vitrine » gardée en mémoire est périmée.
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'shop_exists') {
        return queryClient.invalidateQueries({ queryKey: MY_SHOP_KEY });
      }
    },
  });
}

export function useUpdateShop() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ shopId, body }: { shopId: number; body: ShopPatch }) => {
      const { data } = await api.PATCH('/api/v1/shops/{shop_id}/', {
        params: { path: { shop_id: shopId } },
        body,
      });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onSuccess: (shop) => queryClient.setQueryData(MY_SHOP_KEY, shop),
  });
}
