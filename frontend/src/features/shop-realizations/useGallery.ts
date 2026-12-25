/** Écritures de la galerie : la réponse du serveur fait foi, et remplace ce qui est affiché. */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import type { TFunction } from 'i18next';
import { ApiError, isNotFound, messageFor } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import {
  parseRealizations,
  realizationsKey,
  type Realization,
} from '../shop-public/useRealizations';
import { MY_SHOP_KEY } from '../shop/shopApi';

/** Refus qui disent que l'écran est périmé : la galerie est relue. */
const OUTDATED: Record<string, string | undefined> = {
  media_already_used: 'realizations.errors.alreadyUsed',
  realization_limit: 'realizations.errors.limit',
  invalid_order: 'realizations.errors.order',
  invalid_transition: 'realizations.errors.closed',
  not_found: 'realizations.errors.shopGone',
};
const REFUSED: Record<string, string | undefined> = {
  media_failed: 'realizations.errors.media',
  media_not_found: 'realizations.errors.media',
  media_not_ready: 'realizations.errors.notReady',
  not_owner: 'photos.errors.notOwner',
};

export function galleryMessage(error: unknown, t: TFunction): string {
  const key = error instanceof ApiError && (OUTDATED[error.code] ?? REFUSED[error.code]);
  return key ? t(key) : messageFor(error);
}

const codeOf = (error: unknown) => (error instanceof ApiError ? error.code : undefined);

/** La vitrine est fermée : le formulaire qui a fait l'envoi disparaît avec son message. */
export const isShopClosed = (error: unknown): boolean => codeOf(error) === 'invalid_transition';

/** La réalisation dont on corrige la légende n'est plus dans la galerie. */
export const isItemGone = (error: unknown): boolean => codeOf(error) === 'not_found';

/** La photo de cet envoi ne pourra jamais être ajoutée : inutile de la garder. */
export const isPhotoSpent = (error: unknown): boolean =>
  ['media_already_used', 'media_failed', 'media_not_found'].includes(codeOf(error) ?? '');

export function useGallery(shopId: number) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  const key = realizationsKey(shopId, true);

  const update = async (change: (items: Realization[]) => Realization[]) => {
    // Une lecture partie avant l'écriture ramènerait l'ancienne liste.
    await queryClient.cancelQueries({ queryKey: key });
    queryClient.setQueryData<Realization[]>(key, (items) => items && change(items));
    queryClient.removeQueries({ queryKey: realizationsKey(shopId, false) });
  };
  const onError = (error: Error) => {
    if (!(error instanceof ApiError) || !OUTDATED[error.code]) return;
    void queryClient.invalidateQueries({ queryKey: key });
    if (error.code === 'invalid_transition') {
      void queryClient.invalidateQueries({ queryKey: MY_SHOP_KEY });
    }
  };
  /** Une seule réalisation : ajoutée, ou remplacée si l'écran l'a déjà (envoi rejoué). */
  const put = (raw: unknown) => {
    const [item] = parseRealizations([raw]);
    if (!item) return queryClient.invalidateQueries({ queryKey: key });
    return update((items) =>
      items.some(({ id }) => id === item.id)
        ? items.map((old) => (old.id === item.id ? item : old))
        : [...items, item],
    );
  };
  // Hors ligne, échouer tout de suite : un envoi en attente partirait plus tard, sans qu'on le voie.
  const common = { networkMode: 'always', onError } as const;

  const add = useMutation({
    ...common,
    mutationFn: async (body: { media_id: string; caption: string }) =>
      (
        await api.POST('/api/v1/shops/{shop_id}/realizations/', {
          params: { path: { shop_id: shopId } },
          body,
        })
      ).data,
    onSuccess: put,
  });

  const rename = useMutation({
    ...common,
    mutationFn: async ({ id, caption }: { id: number; caption: string }) =>
      (
        await api.PATCH('/api/v1/shops/{shop_id}/realizations/{realization_id}/', {
          params: { path: { shop_id: shopId, realization_id: id } },
          body: { caption },
        })
      ).data,
    onSuccess: put,
  });

  const reorder = useMutation({
    ...common,
    mutationFn: async (ids: number[]) =>
      (
        await api.PUT('/api/v1/shops/{shop_id}/realizations/order/', {
          params: { path: { shop_id: shopId } },
          body: { ids },
        })
      ).data,
    onSuccess: (_data, ids) => {
      // Une réalisation ajoutée pendant l'envoi n'est pas dans `ids` : elle reste à la fin.
      const rank = (id: number) => (ids.includes(id) ? ids.indexOf(id) : ids.length);
      return update((items) => [...items].sort((a, b) => rank(a.id) - rank(b.id)));
    },
  });

  const remove = useMutation({
    ...common,
    mutationFn: async (id: number) => {
      try {
        await api.DELETE('/api/v1/shops/{shop_id}/realizations/{realization_id}/', {
          params: { path: { shop_id: shopId, realization_id: id } },
        });
      } catch (error) {
        // Déjà retirée, ici (réponse perdue) ou ailleurs : c'est le résultat voulu.
        if (!isNotFound(error)) throw error;
      }
    },
    onSuccess: (_data, id) => update((items) => items.filter((item) => item.id !== id)),
  });

  return { add, rename, reorder, remove };
}

export type Gallery = ReturnType<typeof useGallery>;
