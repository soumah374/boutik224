/**
 * Adaptateur isolé du rattachement des photos à la vitrine.
 *
 * Contrat actuel (openapi/schema.yml) : `POST /shops/{id}/photos/` attend `{ key }` au format
 * `shops/<id_vitrine>/<fichier>`, alors que les médias de BE-021 sont identifiés par `media_id`
 * et vivent sous `media/<uuid>/…`. Aucun champ ne relie les deux : on n'invente pas de clé.
 * Quand le backend acceptera `media_id` (voir docs/handoffs/FE-004-front.md, §7), seul
 * `attachMediaToShop` change ; la page et l'envoi d'image restent identiques.
 */
import type { ApiClient } from '../../api/client';
import type { components } from '../../api/generated/schema';
import type { Media } from '../media/mediaApi';

export type ShopPhoto = components['schemas']['Photo'];

export class AttachmentUnsupportedError extends Error {
  constructor() {
    super('media_attachment_unsupported');
    this.name = 'AttachmentUnsupportedError';
  }
}

export async function attachPhotoByKey(
  api: ApiClient,
  shopId: number,
  key: string,
): Promise<ShopPhoto> {
  const { data } = await api.POST('/api/v1/shops/{shop_id}/photos/', {
    params: { path: { shop_id: shopId } },
    body: { key },
  });
  if (!data) throw new Error('Réponse vide.');
  return data;
}

/** Rattache un média prêt à la vitrine. Impossible tant que le contrat n'accepte que `key`. */
export function attachMediaToShop(
  ...args: [api: ApiClient, shopId: number, media: Media]
): Promise<ShopPhoto> {
  void args;
  return Promise.reject(new AttachmentUnsupportedError());
}

export async function removeShopPhoto(
  api: ApiClient,
  shopId: number,
  photoId: number,
): Promise<void> {
  await api.DELETE('/api/v1/shops/{shop_id}/photos/{photo_id}/', {
    params: { path: { shop_id: shopId, photo_id: photoId } },
  });
}
