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
};

export const exampleTokens = {
  access: 'access-1',
  refresh: 'refresh-1',
  access_expires_in: 900,
  refresh_expires_in: 2592000,
  is_new_user: true,
};

export const defaultHandlers = [
  http.post(`${API}/api/v1/auth/otp/`, () =>
    HttpResponse.json({ expires_in: 300 }, { status: 202 }),
  ),
  http.post(`${API}/api/v1/auth/verify/`, () => HttpResponse.json(exampleTokens)),
  http.get(`${API}/api/v1/me/`, () => HttpResponse.json(exampleProfile)),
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
