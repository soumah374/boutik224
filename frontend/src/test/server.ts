/**
 * Serveur MSW partagé par les tests de composants. Les réponses par défaut reprennent les
 * exemples de openapi/schema.yml ; chaque test les surcharge avec `server.use(...)`.
 */
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

export const API = 'http://api.test';

export const exampleProfile = {
  id: 42,
  full_name: 'Mariama Diallo',
  language: 'fr',
  role: 'client',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
  legal: { published: false, pending: [] },
};

export const exampleConsents = { marketing: false, marketing_updated_at: null };

export const currentDevice = {
  id: '0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11',
  name: 'Tecno Spark',
  created_at: '2026-12-01T09:00:00Z',
  last_login_at: '2026-12-20T18:30:00Z',
  last_seen_at: '2026-12-20T18:30:00Z',
  revoked: false,
  is_current: true,
};
export const revokedDevice = {
  id: '7d1c2a9e-3b4f-4e65-8a07-5c9d1e2f3a4b',
  name: '',
  created_at: '2026-11-02T09:00:00Z',
  last_login_at: '2026-11-20T08:00:00Z',
  last_seen_at: '2026-11-20T08:00:00Z',
  revoked: true,
  is_current: false,
};
/** Forme réelle de PaginatedDeviceList (l'exemple du schéma imbrique `results` à tort). */
export const exampleDevices = {
  next: null,
  previous: null,
  results: [currentDevice, revokedDevice],
};

export const exampleTokens = {
  access: 'access-1',
  refresh: 'refresh-1',
  access_expires_in: 900,
  refresh_expires_in: 2592000,
  is_new_user: true,
};

export const exampleOtp = {
  expires_in: 300,
  challenge_id: '3q2-7wEjRZ0bT6mJ4kQvXc8yLpA1sDfGhUiOeWnBtMrY',
};

export const defaultHandlers = [
  http.post(`${API}/api/v1/auth/otp/`, () => HttpResponse.json(exampleOtp, { status: 202 })),
  http.post(`${API}/api/v1/auth/verify/`, () => HttpResponse.json(exampleTokens)),
  http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)),
  http.get(`${API}/api/v1/me/consents/`, () => HttpResponse.json(exampleConsents)),
  // Aucun texte publié : la création de vitrine lit les versions en ligne (FE-043).
  http.get(`${API}/api/v1/legal/`, () =>
    HttpResponse.json({
      published: false,
      terms_version: null,
      privacy_version: null,
      public_profile_version: null,
    }),
  ),
  // Sans vitrine : le profil d'un client la demande (FE-030).
  http.get(`${API}/api/v1/shops/mine/`, () =>
    HttpResponse.json(
      { code: 'not_found', message: 'Aucune vitrine.', details: {} },
      { status: 404 },
    ),
  ),
  // Une vitrine sans réalisation : chaque écran de vitrine les demande.
  http.get(`${API}/api/v1/shops/:id/realizations/`, () =>
    HttpResponse.json({ next: null, previous: null, results: [] }),
  ),
  // Chaque vitrine publique affichée signale sa visite.
  http.post(`${API}/api/v1/shops/:id/interactions/`, () => new HttpResponse(null, { status: 202 })),
  http.get(`${API}/api/v1/auth/devices/`, () => HttpResponse.json(exampleDevices)),
  http.post(`${API}/api/v1/auth/logout/`, () => new HttpResponse(null, { status: 204 })),
];

export const server = setupServer(...defaultHandlers);

export const apiError = (code: string, message: string, details: object = {}) => ({
  code,
  message,
  details,
});

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
