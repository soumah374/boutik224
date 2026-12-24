import { useQuery } from '@tanstack/react-query';
import { ApiError, isNotFound } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { parseShop, type PublicShop } from './publicShop';
import { readShop, removeShop, saveShop } from './shopCache';

const gone = () => new ApiError({ status: 404, code: 'not_found', message: 'Introuvable.' });

/** La vitrine publique, avec la copie du téléphone en attendant ou à défaut du réseau. */
export function usePublicShop(id: number) {
  const { api, storage } = useServices();
  return useQuery({
    queryKey: ['shop-public', id],
    staleTime: 0,
    initialData: (): PublicShop | undefined => readShop(storage, id)?.shop,
    initialDataUpdatedAt: () => readShop(storage, id)?.at,
    queryFn: async () => {
      try {
        const { data } = await api.GET('/api/v1/shops/{shop_id}/', {
          params: { path: { shop_id: id } },
        });
        // Seule une vitrine active est publique.
        if (data?.status && data.status !== 'active') throw gone();
        const shop = parseShop(data);
        if (!shop) throw new Error('Réponse inexploitable.');
        saveShop(storage, shop);
        return shop;
      } catch (error) {
        if (isNotFound(error)) removeShop(storage, id);
        throw error;
      }
    },
  });
}
