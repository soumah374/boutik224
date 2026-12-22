/** Données et handlers MSW des endpoints médias, tirés des exemples de openapi/schema.yml. */
import { http, HttpResponse } from 'msw';
import { API, apiError } from '../../test/server';

export const STORAGE_URL = 'http://storage.test/boutik224-media';
export const MEDIA_ID = '5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11';

export const uploadUrlResponse = {
  media_id: MEDIA_ID,
  upload: {
    url: STORAGE_URL,
    fields: { key: `uploads/7/${MEDIA_ID}`, 'Content-Type': 'image/jpeg' },
  },
  expires_in: 600,
  max_bytes: 5242880,
};

export const readyMedia = {
  id: MEDIA_ID,
  status: 'ready',
  width: 1600,
  height: 1200,
  variants: {
    '200': `https://media.example/media/${MEDIA_ID}/200.webp`,
    '600': `https://media.example/media/${MEDIA_ID}/600.webp`,
    '1200': `https://media.example/media/${MEDIA_ID}/1200.webp`,
  },
};
export const uploadedMedia = {
  id: MEDIA_ID,
  status: 'uploaded',
  width: null,
  height: null,
  variants: {},
};

export const mediaHandlers = {
  uploadUrl: () =>
    http.post(`${API}/api/v1/media/upload-url/`, () =>
      HttpResponse.json(uploadUrlResponse, { status: 201 }),
    ),
  storage: () => http.post(STORAGE_URL, () => new HttpResponse(null, { status: 204 })),
  complete: () =>
    http.post(`${API}/api/v1/media/${MEDIA_ID}/complete/`, () => HttpResponse.json(uploadedMedia)),
  detail: () => http.get(`${API}/api/v1/media/${MEDIA_ID}/`, () => HttpResponse.json(readyMedia)),
};

export const allMediaHandlers = () => [
  mediaHandlers.uploadUrl(),
  mediaHandlers.storage(),
  mediaHandlers.complete(),
  mediaHandlers.detail(),
];

export { apiError };
