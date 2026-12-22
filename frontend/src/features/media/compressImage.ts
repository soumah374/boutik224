/**
 * Réduction côté client avant envoi : utile sur réseau lent (une photo de téléphone fait 3 à
 * 8 Mo) et garantit de rester sous les 5 Mo du serveur. Le serveur conserve une copie maîtresse
 * de 2048 px au plus : réduire à 2048 px ne perd donc rien de ce qui sera conservé.
 * Le travail est « au mieux » : en cas d'échec ou de gain nul, on envoie l'original.
 */
import { ACCEPTED_TYPES } from './validateImage';

export const MAX_SIDE_PX = 2048;
/** En dessous, la réduction n'apporte rien. */
export const SKIP_BELOW_BYTES = 300 * 1024;
const QUALITY = 0.85;

export interface CompressDeps {
  /** Retourne l'image réduite, ou null si le navigateur ne sait pas le faire. */
  resize(file: File, maxSide: number): Promise<Blob | null>;
}

const EXTENSION: Record<string, string> = {
  'image/jpeg': 'jpg',
  'image/png': 'png',
  'image/webp': 'webp',
};

export async function browserResize(file: File, maxSide: number): Promise<Blob | null> {
  if (typeof createImageBitmap !== 'function' || typeof document === 'undefined') return null;
  const bitmap = await createImageBitmap(file);
  try {
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext('2d');
    if (!context) return null;
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    // WebP si le navigateur sait l'encoder (sinon toBlob retombe sur PNG, refusé plus bas si plus gros).
    return await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, 'image/webp', QUALITY),
    );
  } finally {
    bitmap.close();
  }
}

export async function compressImage(
  file: File,
  deps: CompressDeps = { resize: browserResize },
): Promise<File> {
  if (file.size < SKIP_BELOW_BYTES) return file;
  let result: Blob | null;
  try {
    result = await deps.resize(file, MAX_SIDE_PX);
  } catch {
    return file;
  }
  if (!result || result.size >= file.size) return file;
  if (!(ACCEPTED_TYPES as readonly string[]).includes(result.type)) return file;
  const base = file.name.replace(/\.[^.]+$/, '') || 'photo';
  return new File([result], `${base}.${EXTENSION[result.type]}`, { type: result.type });
}
