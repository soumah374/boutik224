// @vitest-environment node
import { http, HttpResponse, delay } from 'msw';
import { setupServer } from 'msw/node';
import { ApiError } from './errors';
import { createApiClient } from './client';
import { createTokenStore } from './tokens';

const BASE = 'http://api.test';
const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

const memoryStorage = (): Storage => {
  const m = new Map<string, string>();
  return {
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => void m.set(k, v),
    removeItem: (k) => void m.delete(k),
  } as Storage;
};

const profile = {
  id: 42,
  full_name: 'Mariama Diallo',
  language: 'fr',
  role: 'client',
  phone_masked: '+224 ******56',
  marketing_consent: false,
  marketing_consent_at: null,
};
const tokensBody = (n: number) => ({
  access: `A${n}`,
  refresh: `R${n}`,
  access_expires_in: 900,
  refresh_expires_in: 2592000,
});
const err = (code: string, message = 'm', details = {}) => ({ code, message, details });

function setup(options: Partial<Parameters<typeof createApiClient>[0]> = {}) {
  const tokens = createTokenStore(memoryStorage());
  const onSessionExpired = vi.fn();
  const sleeps: number[] = [];
  const api = createApiClient({
    baseUrl: BASE,
    tokens,
    onSessionExpired,
    sleep: async (ms) => void sleeps.push(ms),
    ...options,
  });
  return { api, tokens, onSessionExpired, sleeps };
}

describe('requêtes de base', () => {
  it("utilise la base URL et envoie le jeton d'accès en Bearer", async () => {
    let auth: string | null = null;
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) => {
        auth = request.headers.get('Authorization');
        return HttpResponse.json(profile);
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const { data } = await api.GET('/api/v1/me/');
    expect(data?.full_name).toBe('Mariama Diallo');
    expect(auth).toBe('Bearer A0');
  });

  it("n'envoie pas d'Authorization sans jeton", async () => {
    let auth: string | null = 'x';
    server.use(
      http.post(`${BASE}/api/v1/auth/otp/`, ({ request }) => {
        auth = request.headers.get('Authorization');
        return HttpResponse.json({ expires_in: 300 }, { status: 202 });
      }),
    );
    const { api } = setup();
    const { data } = await api.POST('/api/v1/auth/otp/', { body: { phone: '622123456' } });
    expect(data?.expires_in).toBe(300);
    expect(auth).toBeNull();
  });
});

describe('erreurs', () => {
  it('lève une ApiError avec code, message et details (400)', async () => {
    server.use(
      http.post(`${BASE}/api/v1/auth/otp/`, () =>
        HttpResponse.json(err('validation_error', 'Données invalides.', { phone: ['Invalide'] }), {
          status: 400,
        }),
      ),
    );
    const { api } = setup();
    const p = api.POST('/api/v1/auth/otp/', { body: { phone: 'x' } });
    await expect(p).rejects.toMatchObject({
      status: 400,
      code: 'validation_error',
      details: { phone: ['Invalide'] },
    });
  });

  it('expose Retry-After sur 429 et ne retente pas', async () => {
    let calls = 0;
    server.use(
      http.get(`${BASE}/api/v1/ref/communes/`, () => {
        calls++;
        return HttpResponse.json(err('rate_limited'), {
          status: 429,
          headers: { 'Retry-After': '30' },
        });
      }),
    );
    const { api } = setup();
    await expect(api.GET('/api/v1/ref/communes/')).rejects.toMatchObject({
      code: 'rate_limited',
      retryAfter: 30,
    });
    expect(calls).toBe(1);
  });

  it('un 401 invalid_otp ne déclenche aucun rafraîchissement', async () => {
    let refreshCalls = 0;
    server.use(
      http.post(`${BASE}/api/v1/auth/verify/`, () =>
        HttpResponse.json(err('invalid_otp'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        refreshCalls++;
        return HttpResponse.json(tokensBody(1));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(
      api.POST('/api/v1/auth/verify/', {
        body: { phone: '1', code: '123456', device_id: '0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11' },
      }),
    ).rejects.toMatchObject({ code: 'invalid_otp' });
    expect(refreshCalls).toBe(0);
    expect(tokens.hasSession()).toBe(true);
  });

  it('transforme une coupure réseau en ApiError network_error', async () => {
    server.use(http.post(`${BASE}/api/v1/auth/otp/`, () => HttpResponse.error()));
    const { api } = setup();
    await expect(
      api.POST('/api/v1/auth/otp/', { body: { phone: '622123456' } }),
    ).rejects.toMatchObject({ code: 'network_error', status: 0 });
  });

  it('transforme un dépassement de délai en ApiError timeout', async () => {
    server.use(
      http.post(`${BASE}/api/v1/auth/otp/`, async () => {
        await delay(300);
        return HttpResponse.json({ expires_in: 300 }, { status: 202 });
      }),
    );
    const { api } = setup({ timeoutMs: 50 });
    const p = api.POST('/api/v1/auth/otp/', { body: { phone: '622123456' } });
    await expect(p).rejects.toMatchObject({ code: 'timeout' });
    await expect(p).rejects.toBeInstanceOf(ApiError);
  });
});

describe('nouvelles tentatives (réseau lent)', () => {
  it('retente un GET sur 503 avec attente croissante puis réussit', async () => {
    let calls = 0;
    server.use(
      http.get(`${BASE}/api/v1/ref/communes/`, () => {
        calls++;
        return calls < 3
          ? HttpResponse.json(err('service_unavailable'), { status: 503 })
          : HttpResponse.json({ results: [], next: null });
      }),
    );
    const { api, sleeps } = setup();
    const { response } = await api.GET('/api/v1/ref/communes/');
    expect(response.status).toBe(200);
    expect(calls).toBe(3);
    expect(sleeps).toHaveLength(2);
    expect(sleeps[1]!).toBeGreaterThan(sleeps[0]!);
  });

  it('abandonne un GET après le maximum de tentatives', async () => {
    let calls = 0;
    server.use(
      http.get(`${BASE}/api/v1/ref/communes/`, () => {
        calls++;
        return HttpResponse.json(err('service_unavailable'), { status: 503 });
      }),
    );
    const { api } = setup({ maxRetries: 2 });
    await expect(api.GET('/api/v1/ref/communes/')).rejects.toMatchObject({ status: 503 });
    expect(calls).toBe(3);
  });

  it('retente un GET après une coupure réseau', async () => {
    let calls = 0;
    server.use(
      http.get(`${BASE}/api/v1/ref/communes/`, () => {
        calls++;
        return calls === 1 ? HttpResponse.error() : HttpResponse.json({ results: [], next: null });
      }),
    );
    const { api } = setup();
    await api.GET('/api/v1/ref/communes/');
    expect(calls).toBe(2);
  });

  it('ne retente jamais un POST (OTP, paiement…) même sur 503', async () => {
    let calls = 0;
    server.use(
      http.post(`${BASE}/api/v1/auth/otp/`, () => {
        calls++;
        return HttpResponse.json(err('otp_unavailable'), { status: 503 });
      }),
    );
    const { api } = setup();
    await expect(
      api.POST('/api/v1/auth/otp/', { body: { phone: '622123456' } }),
    ).rejects.toMatchObject({ code: 'otp_unavailable' });
    expect(calls).toBe(1);
  });

  it('ne retente pas un GET sur 4xx', async () => {
    let calls = 0;
    server.use(
      http.get(`${BASE}/api/v1/ref/communes/`, () => {
        calls++;
        return HttpResponse.json(err('not_found'), { status: 404 });
      }),
    );
    const { api } = setup();
    await expect(api.GET('/api/v1/ref/communes/')).rejects.toMatchObject({ status: 404 });
    expect(calls).toBe(1);
  });
});

describe('rafraîchissement de session', () => {
  it('sur 401 token_not_valid : rafraîchit, enregistre la rotation, rejoue la requête', async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) => {
        const a = request.headers.get('Authorization');
        seen.push(a);
        return a === 'Bearer A1'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('token_not_valid'), { status: 401 });
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
        expect(await request.json()).toEqual({ refresh: 'R0' });
        return HttpResponse.json(tokensBody(1));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const { data } = await api.GET('/api/v1/me/');
    expect(data?.id).toBe(42);
    expect(seen).toEqual(['Bearer A0', 'Bearer A1']);
    expect(tokens.getRefresh()).toBe('R1');
    expect(tokens.getAccess()).toBe('A1');
  });

  it('partage un seul rafraîchissement entre requêtes concurrentes', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer A1'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('token_not_valid'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, async () => {
        refreshCalls++;
        await delay(30);
        return HttpResponse.json(tokensBody(1));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const results = await Promise.all([
      api.GET('/api/v1/me/'),
      api.GET('/api/v1/me/'),
      api.GET('/api/v1/me/'),
    ]);
    expect(results.every((r) => r.data?.id === 42)).toBe(true);
    expect(refreshCalls).toBe(1);
  });

  it('sans accès mais avec un refresh persisté : rafraîchit avant la requête', async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) => {
        seen.push(request.headers.get('Authorization'));
        return HttpResponse.json(profile);
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => HttpResponse.json(tokensBody(1))),
    );
    // Rechargement de page : seul le refresh a survécu (stockage), l'accès est perdu.
    const storage = memoryStorage();
    storage.setItem('boutik224.refresh', 'R0');
    const tokens = createTokenStore(storage);
    const { api } = setup({ tokens });
    expect(tokens.getAccess()).toBeNull();
    await api.GET('/api/v1/me/');
    expect(seen).toEqual(['Bearer A1']);
    expect(tokens.getRefresh()).toBe('R1');
  });

  it("si le rafraîchissement répond 401 invalid_token : efface la session, prévient l'app, lève l'erreur", async () => {
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('token_not_valid'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
    );
    const { api, tokens, onSessionExpired } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({
      status: 401,
      code: 'invalid_token',
    });
    expect(tokens.hasSession()).toBe(false);
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });

  it('ne retente jamais le rafraîchissement (503 : une seule requête, session conservée)', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('token_not_valid'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        refreshCalls++;
        return HttpResponse.json(err('service_unavailable'), { status: 503 });
      }),
    );
    const { api, tokens, onSessionExpired } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ status: 503 });
    expect(refreshCalls).toBe(1);
    expect(tokens.getRefresh()).toBe('R0');
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('ne retente pas le rafraîchissement après un délai dépassé ou une coupure', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('token_not_valid'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, async () => {
        refreshCalls++;
        await delay(300);
        return HttpResponse.json(tokensBody(1));
      }),
    );
    const { api, tokens, onSessionExpired } = setup({ timeoutMs: 50 });
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code: 'timeout' });
    expect(refreshCalls).toBe(1);
    expect(tokens.hasSession()).toBe(true);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('ne boucle pas : un second 401 après rafraîchissement est remonté tel quel', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('token_not_valid'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        refreshCalls++;
        return HttpResponse.json(tokensBody(refreshCalls));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code: 'token_not_valid' });
    expect(refreshCalls).toBe(1);
  });

  it('rejoue aussi une requête avec corps (PATCH) après rafraîchissement', async () => {
    const bodies: unknown[] = [];
    server.use(
      http.patch(`${BASE}/api/v1/me/`, async ({ request }) => {
        bodies.push(await request.json());
        return request.headers.get('Authorization') === 'Bearer A1'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('token_not_valid'), { status: 401 });
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => HttpResponse.json(tokensBody(1))),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await api.PATCH('/api/v1/me/', { body: { full_name: 'Mariama' } });
    expect(bodies).toEqual([{ full_name: 'Mariama' }, { full_name: 'Mariama' }]);
  });
});
