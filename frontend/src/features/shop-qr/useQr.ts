/**
 * Lien et image du QR code (propriétaire seul). L'adresse encodée porte un jeton signé : elle reste
 * en mémoire le temps que la page est affichée, jamais en cache ni dans le stockage.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, mayHaveSucceeded } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { clearDoubt, raiseDoubt } from '../../lib/useDoubt';
import { MY_SHOP_KEY } from '../shop/shopApi';

export const qrKey = (shopId: number) => ['shop-qr', shopId] as const;

export function useQr(shopId: number) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  const key = qrKey(shopId);
  const params = { path: { shop_id: shopId } };

  const read = async () => {
    const { data } = await api.GET('/api/v1/shops/{shop_id}/qr/', { params });
    if (!data) throw new Error('Réponse vide.');
    clearDoubt(queryClient, key);
    return data;
  };
  const onError = (error: Error) => {
    // Fermée depuis un autre appareil : la vitrine est relue.
    if (error instanceof ApiError && error.code === 'invalid_transition') {
      void queryClient.invalidateQueries({ queryKey: MY_SHOP_KEY });
    }
  };

  // Renouvelé depuis un autre appareil : relu au retour sur la page, avant d'imprimer.
  const links = useQuery({
    queryKey: key,
    queryFn: read,
    gcTime: 0,
    staleTime: 0,
    refetchOnWindowFocus: 'always',
    refetchOnReconnect: 'always',
  });

  const rotate = useMutation({
    networkMode: 'always',
    gcTime: 0,
    onError,
    mutationFn: async (version: number) => {
      try {
        const { data } = await api.POST('/api/v1/shops/{shop_id}/qr/rotate/', { params });
        if (!data) throw new Error('Réponse vide.');
        return data;
      } catch (error) {
        if (!mayHaveSucceeded(error)) throw error;
        // Réponse perdue : un nouveau renouvellement périmerait un code peut-être déjà imprimé.
        const now = await read().catch(() => undefined);
        if (!now) await raiseDoubt(queryClient, key, 'qr');
        if (!now || now.version <= version) throw error;
        return now;
      }
    },
    onSuccess: async (data) => {
      await queryClient.cancelQueries({ queryKey: key });
      // Page quittée : écrire recréerait l'entrée, et garderait le jeton en mémoire.
      if (!queryClient.getQueryCache().find({ queryKey: key, exact: true })) return;
      queryClient.setQueryData(key, data);
    },
  });

  const download = useMutation({
    networkMode: 'always',
    gcTime: 0,
    onError,
    mutationFn: async (filename: string) => {
      const { data } = await api.GET('/api/v1/shops/{shop_id}/qr/image.png', {
        params,
        parseAs: 'blob',
      });
      if (!data) throw new Error('Réponse vide.');
      const url = URL.createObjectURL(data as unknown as Blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      link.click();
      // Certains téléphones lisent l'adresse après le clic.
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    },
  });

  return { links, rotate, download };
}

/** « qr-atelier-mariama.png » : sans accents ni signes, pour tous les téléphones. */
export function fileName(shopName: string): string {
  const slug = shopName
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 60);
  return `qr-${slug || 'vitrine'}.png`;
}
