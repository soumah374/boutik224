/** Appels à l'API des médias (client généré uniquement). L'envoi au stockage est ailleurs. */
import type { ApiClient } from '../../api/client';
import type { components } from '../../api/generated/schema';

export type Media = components['schemas']['Media'];
export type UploadGrant = components['schemas']['UploadUrlResponse'];
export type ImageContentType = components['schemas']['UploadUrlRequestRequest']['content_type'];

export async function requestUploadUrl(
  api: ApiClient,
  input: { contentType: string; size: number },
): Promise<UploadGrant> {
  const { data } = await api.POST('/api/v1/media/upload-url/', {
    body: { content_type: input.contentType as ImageContentType, size: input.size },
  });
  if (!data) throw new Error('Réponse vide.');
  return data;
}

export async function completeMedia(api: ApiClient, mediaId: string): Promise<Media> {
  const { data } = await api.POST('/api/v1/media/{media_id}/complete/', {
    params: { path: { media_id: mediaId } },
  });
  if (!data) throw new Error('Réponse vide.');
  return data;
}

export async function fetchMedia(api: ApiClient, mediaId: string): Promise<Media> {
  const { data } = await api.GET('/api/v1/media/{media_id}/', {
    params: { path: { media_id: mediaId } },
  });
  if (!data) throw new Error('Réponse vide.');
  return data;
}
