/** Photos de présentation (BE-077) : la réponse du serveur fait foi, et remplace l'affichage. */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import type { TFunction } from 'i18next';
import { ApiError, isNotFound, mayHaveSucceeded, messageFor } from '../../api/errors';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import { raiseDoubt } from '../../lib/useDoubt';
import { fetchMyShop, MY_SHOP_KEY, reloadProfile, type Shop } from '../shop/shopApi';

export type ShopPhoto = components['schemas']['Photo'];

/** Borne du contrat. */
export const MAX_PHOTOS = 10;

const MESSAGES: Record<string, string | undefined> = {
  shop_incomplete: 'photos.errors.lastPhoto',
  photo_limit: 'photos.errors.limit',
  invalid_order: 'photos.errors.order',
  invalid_transition: 'photos.errors.closed',
  not_professional: 'photos.errors.notProfessional',
  not_owner: 'photos.errors.notOwner',
  not_found: 'photos.errors.shopGone',
  media_failed: 'photos.errors.media',
  media_not_found: 'photos.errors.media',
  media_not_ready: 'photos.errors.notReady',
};
/** Refus qui disent que l'écran est périmé : la vitrine est relue. */
const OUTDATED = [
  'shop_incomplete',
  'photo_limit',
  'invalid_order',
  'invalid_transition',
  'not_found',
];

const codeOf = (error: unknown) => (error instanceof ApiError ? error.code : '');

export function photoMessage(error: unknown, t: TFunction): string {
  const key = MESSAGES[codeOf(error)];
  return key ? t(key) : messageFor(error);
}

/** Cette photo ne pourra jamais être ajoutée : inutile de la garder. */
export const isPhotoSpent = (error: unknown) =>
  ['media_failed', 'media_not_found'].includes(codeOf(error));

/** Le formulaire d'ajout disparaît avec le refus : le message est donné par la page. */
export const isAddClosed = (error: unknown) =>
  ['invalid_transition', 'not_professional'].includes(codeOf(error));

export function usePhotos(shopId: number) {
  const { api } = useServices();
  const queryClient = useQueryClient();

  const update = async (change: (photos: ShopPhoto[]) => ShopPhoto[]) => {
    // Une lecture partie avant l'écriture ramènerait l'ancienne liste.
    await queryClient.cancelQueries({ queryKey: MY_SHOP_KEY });
    queryClient.setQueryData<Shop | null>(
      MY_SHOP_KEY,
      (shop) => shop && { ...shop, photos: change(shop.photos) },
    );
  };
  const onError = (error: Error) => {
    if (codeOf(error) === 'not_professional') void reloadProfile(queryClient);
    if (OUTDATED.includes(codeOf(error))) {
      void queryClient.invalidateQueries({ queryKey: MY_SHOP_KEY });
    }
  };
  // Hors ligne, échouer tout de suite : un envoi en attente partirait plus tard, sans qu'on le voie.
  const common = { networkMode: 'always', onError } as const;
  const path = { shop_id: shopId };

  /** Réponse perdue : la vitrine relue, ou le doute quand elle ne se relit pas non plus. */
  const reread = async (error: unknown, about: string) => {
    const mine = await fetchMyShop(api).catch(() => undefined);
    if (mine === undefined) {
      await raiseDoubt(queryClient, MY_SHOP_KEY, about);
      throw error;
    }
    return mine;
  };

  const attach = useMutation({
    ...common,
    mutationFn: async (mediaId: string): Promise<ShopPhoto> => {
      try {
        const { data } = await api.POST('/api/v1/shops/{shop_id}/photos/', {
          params: { path },
          body: { media_id: mediaId },
        });
        if (!data) throw new Error('Réponse vide.');
        return data;
      } catch (error) {
        if (!mayHaveSucceeded(error)) throw error;
        // Réponse perdue : la photo est-elle déjà là ? Sa clé est l'identifiant du média.
        const mine = await reread(error, 'photoAdd');
        const found = mine?.photos.find((photo) => photo.key === mediaId);
        if (!found) throw error;
        return found;
      }
    },
    onSuccess: (added) =>
      update((photos) => (photos.some(({ id }) => id === added.id) ? photos : [...photos, added])),
  });

  const reorder = useMutation({
    ...common,
    mutationFn: async (ids: number[]) => {
      try {
        const { data } = await api.PUT('/api/v1/shops/{shop_id}/photos/order/', {
          params: { path },
          body: { ids },
        });
        if (!data) throw new Error('Réponse vide.');
        return data.results;
      } catch (error) {
        if (!mayHaveSucceeded(error)) throw error;
        const mine = await reread(error, 'photoOrder');
        if (mine?.photos.map(({ id }) => id).join() !== ids.join()) throw error;
        return mine.photos;
      }
    },
    onSuccess: (photos) => update(() => photos),
  });

  const remove = useMutation({
    ...common,
    mutationFn: async (id: number) => {
      try {
        await api.DELETE('/api/v1/shops/{shop_id}/photos/{photo_id}/', {
          params: { path: { ...path, photo_id: id } },
        });
      } catch (error) {
        // Déjà retirée ailleurs : c'est le résultat voulu.
        if (isNotFound(error)) return;
        if (!mayHaveSucceeded(error)) throw error;
        const mine = await reread(error, 'photoRemove');
        if (mine?.photos.some((photo) => photo.id === id)) throw error;
      }
    },
    onSuccess: (_data, id) => update((photos) => photos.filter((photo) => photo.id !== id)),
  });

  return { attach, reorder, remove };
}
