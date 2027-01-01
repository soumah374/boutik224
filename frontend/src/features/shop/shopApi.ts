import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { ApiError } from '../../api/errors';
import type { ApiClient } from '../../api/client';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import { clearDoubt } from '../../lib/useDoubt';
import { PROFILE_KEY, type Profile } from '../profile/profileApi';

export type Shop = components['schemas']['Shop'];
export type ShopWrite = components['schemas']['ShopWriteRequest'];
export type ShopPatch = components['schemas']['PatchedShopWriteRequest'];

export const MY_SHOP_KEY = ['shops', 'mine'] as const;

/** Ma vitrine ; `null` quand je n'en ai pas encore (404). */
export async function fetchMyShop(api: ApiClient): Promise<Shop | null> {
  try {
    const { data } = await api.GET('/api/v1/shops/mine/');
    if (!data) throw new Error('Réponse vide.');
    return data;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/** `enabled: false` : lit seulement ce que d'autres écrans ont déjà demandé. */
export function useMyShop({ enabled = true }: { enabled?: boolean } = {}) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: MY_SHOP_KEY,
    enabled,
    queryFn: async () => {
      const shop = await fetchMyShop(api);
      clearDoubt(queryClient, MY_SHOP_KEY);
      return shop;
    },
  });
}

/**
 * Un client dont la vitrine vient d'être créée est professionnel (BE-068) : ses menus n'attendent
 * pas la relecture du profil, qui peut échouer. Aucun jeton à renouveler.
 */
export async function becomePro(queryClient: QueryClient) {
  // Une lecture partie avant la création rendrait l'ancien rôle.
  await queryClient.cancelQueries({ queryKey: PROFILE_KEY });
  queryClient.setQueryData<Profile>(PROFILE_KEY, (profile) =>
    profile?.role === 'client' ? { ...profile, role: 'pro' } : profile,
  );
  void queryClient.invalidateQueries({ queryKey: PROFILE_KEY });
}

/**
 * Après une réponse perdue ou un 409, rien n'est supposé du rôle : l'ancien profil est jeté, puis
 * relu. Si la relecture échoue, aucun écran n'affirme quoi que ce soit du compte.
 */
export const reloadProfile = (queryClient: QueryClient) =>
  queryClient.resetQueries({ queryKey: PROFILE_KEY });

export function useCreateShop() {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: ShopWrite) => {
      const { data } = await api.POST('/api/v1/shops/', { body });
      if (!data) throw new Error('Réponse vide.');
      return data;
    },
    onSuccess: (shop) => {
      queryClient.setQueryData(MY_SHOP_KEY, shop);
      return becomePro(queryClient);
    },
    // Créée ailleurs entre-temps : la réponse « pas de vitrine » gardée en mémoire est périmée.
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'shop_exists') {
        // Le rôle a pu changer avec elle.
        void reloadProfile(queryClient);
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
