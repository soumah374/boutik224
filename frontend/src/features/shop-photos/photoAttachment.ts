/**
 * Adaptateur isolé du rattachement des photos à la vitrine.
 *
 * Le contrat attend `{ media_id }` (`POST /shops/{id}/photos/`, BE-077) ; l'écran qui s'en sert
 * reste à faire (FE-049) : seul `attachMediaToShop` et la page changeront.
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

/** Rattache un média prêt à la vitrine : pas encore branché (FE-049). */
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
