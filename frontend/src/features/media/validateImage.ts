/** Contrôles côté client, avant tout envoi (le serveur refait les siens : taille, type réel). */
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
/** Types acceptés par le serveur (BE-021) ; HEIC/HEIF est refusé. */
export const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const;
export const ACCEPT_ATTRIBUTE = ACCEPTED_TYPES.join(',');

export type ImageRejection = 'empty' | 'size' | 'heic' | 'type';
export type ImageValidation = { ok: true } | { ok: false; reason: ImageRejection };

export function validateImage(file: File): ImageValidation {
  if (/^image\/hei[cf]$/.test(file.type) || /\.hei[cf]$/i.test(file.name)) {
    return { ok: false, reason: 'heic' };
  }
  if (!(ACCEPTED_TYPES as readonly string[]).includes(file.type)) {
    return { ok: false, reason: 'type' };
  }
  if (file.size === 0) return { ok: false, reason: 'empty' };
  if (file.size > MAX_IMAGE_BYTES) return { ok: false, reason: 'size' };
  return { ok: true };
}
