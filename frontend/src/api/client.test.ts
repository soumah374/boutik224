// @vitest-environment node
import { readFileSync } from 'node:fs';
import { http, HttpResponse, delay } from 'msw';
import { setupServer } from 'msw/node';
import { ApiError, messageFor } from './errors';
import { createApiClient } from './client';
import { createTokenStore } from './tokens';
import { fakeClocks } from '../test/clocks';

const BASE = 'http://api.test';
const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
});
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
        return HttpResponse.json({ expires_in: 300, challenge_id: 'demande' }, { status: 202 });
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
        return HttpResponse.json({ expires_in: 300, challenge_id: 'demande' }, { status: 202 });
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
  it('sur 401 invalid_token : rafraîchit, enregistre la rotation, rejoue la requête', async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) => {
        const a = request.headers.get('Authorization');
        seen.push(a);
        return a === 'Bearer A1'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('invalid_token'), { status: 401 });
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
          : HttpResponse.json(err('invalid_token'), { status: 401 }),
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

  it('401 arrivé après un renouvellement réussi : rejoue avec le nouvel accès, sans renouveler encore', async () => {
    let release!: () => void;
    const released = new Promise<void>((r) => (release = r));
    let refreshCalls = 0;
    const answer = (request: Request) =>
      request.headers.get('Authorization') === 'Bearer A1'
        ? HttpResponse.json(profile)
        : HttpResponse.json(err('invalid_token'), { status: 401 });
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) => answer(request)),
      http.get(`${BASE}/api/v1/shops/mine/`, async ({ request }) => {
        if (request.headers.get('Authorization') === 'Bearer A0') await released;
        return answer(request);
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, () =>
        HttpResponse.json(tokensBody(++refreshCalls)),
      ),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const late = api.GET('/api/v1/shops/mine/');
    await api.GET('/api/v1/me/');
    release();
    await expect(late).resolves.toMatchObject({ response: { status: 200 } });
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
        HttpResponse.json(err('invalid_token'), { status: 401 }),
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

  // FE-014 : le serveur accepte le renvoi pendant son délai de grâce ; « une seule requête » devient
  // « trois au plus par demande, le même jeton ».
  it('503 sur le rafraîchissement : trois envois au plus, session conservée', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        refreshCalls++;
        return HttpResponse.json(err('service_unavailable'), { status: 503 });
      }),
    );
    const { api, tokens, onSessionExpired } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ status: 503 });
    expect(refreshCalls).toBe(3);
    expect(tokens.getRefresh()).toBe('R0');
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('après un délai dépassé : renvois bornés, session conservée', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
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
    expect(refreshCalls).toBe(3);
    expect(tokens.hasSession()).toBe(true);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('ne boucle pas : un second 401 après rafraîchissement est remonté tel quel', async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        refreshCalls++;
        return HttpResponse.json(tokensBody(refreshCalls));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code: 'invalid_token' });
    expect(refreshCalls).toBe(1);
  });

  it('rejoue aussi une requête avec corps (PATCH) après rafraîchissement', async () => {
    const bodies: unknown[] = [];
    server.use(
      http.patch(`${BASE}/api/v1/me/`, async ({ request }) => {
        bodies.push(await request.json());
        return request.headers.get('Authorization') === 'Bearer A1'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('invalid_token'), { status: 401 });
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => HttpResponse.json(tokensBody(1))),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await api.PATCH('/api/v1/me/', { body: { full_name: 'Mariama' } });
    expect(bodies).toEqual([{ full_name: 'Mariama' }, { full_name: 'Mariama' }]);
  });
});

describe('déconnexion pendant un rafraîchissement en vol (réserve QA M1)', () => {
  const expired = () =>
    http.get(`${BASE}/api/v1/me/`, () => HttpResponse.json(err('invalid_token'), { status: 401 }));
  /** Rafraîchissement retenu jusqu'à `release()`. */
  function heldRefresh(respond: () => Response) {
    let release!: () => void;
    let markStarted!: () => void;
    const released = new Promise<void>((r) => (release = r));
    const started = new Promise<void>((r) => (markStarted = r));
    server.use(
      http.post(`${BASE}/api/v1/auth/refresh/`, async () => {
        markStarted();
        await released;
        return respond();
      }),
    );
    return { started, release: () => release() };
  }

  it('la réponse tardive ne ressuscite pas la session', async () => {
    server.use(expired());
    const refresh = heldRefresh(() => HttpResponse.json(tokensBody(1)));
    const storage = memoryStorage();
    const tokens = createTokenStore(storage);
    tokens.set({ access: 'A0', refresh: 'R0' });
    const { api, onSessionExpired } = setup({ tokens });
    const pending = api.GET('/api/v1/me/').catch((e: unknown) => e);
    await refresh.started;
    tokens.clear();
    refresh.release();
    await expect(pending).resolves.toBeInstanceOf(ApiError);
    expect(tokens.hasSession()).toBe(false);
    expect(tokens.getAccess()).toBeNull();
    expect(storage.getItem('boutik224.refresh')).toBeNull();
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('une réponse tardive n’écrase pas une nouvelle connexion', async () => {
    server.use(expired());
    const refresh = heldRefresh(() => HttpResponse.json(tokensBody(1)));
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const pending = api.GET('/api/v1/me/').catch((e: unknown) => e);
    await refresh.started;
    tokens.clear();
    tokens.set({ access: 'B0', refresh: 'S0' });
    refresh.release();
    await pending;
    expect(tokens.getAccess()).toBe('B0');
    expect(tokens.getRefresh()).toBe('S0');
  });

  it('un refus tardif ne déconnecte pas la nouvelle session', async () => {
    server.use(expired());
    const refresh = heldRefresh(() => HttpResponse.json(err('invalid_token'), { status: 401 }));
    const { api, tokens, onSessionExpired } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const pending = api.GET('/api/v1/me/').catch((e: unknown) => e);
    await refresh.started;
    tokens.clear();
    tokens.set({ access: 'B0', refresh: 'S0' });
    refresh.release();
    await pending;
    expect(tokens.getRefresh()).toBe('S0');
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('la nouvelle session ne réutilise pas le rafraîchissement de l’ancienne', async () => {
    const sent: unknown[] = [];
    let release!: () => void;
    const released = new Promise<void>((r) => (release = r));
    let markStarted!: () => void;
    const started = new Promise<void>((r) => (markStarted = r));
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer A2'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
        const body = (await request.json()) as { refresh: string };
        sent.push(body.refresh);
        if (body.refresh === 'R0') {
          markStarted();
          await released;
          return HttpResponse.json(tokensBody(1));
        }
        return HttpResponse.json(tokensBody(2));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const old = api.GET('/api/v1/me/').catch((e: unknown) => e);
    await started;
    tokens.clear();
    tokens.set({ access: 'B0', refresh: 'S0' });
    const { data } = await api.GET('/api/v1/me/');
    expect(data?.id).toBe(42);
    release();
    await old;
    expect(sent).toEqual(['R0', 'S0']);
    expect(tokens.getRefresh()).toBe('R2');
  });
});

describe('délai pendant la lecture du corps (réserve QA M2)', () => {
  /** En-têtes reçus, corps JSON commencé mais jamais terminé. */
  const stalledBody = (status: number) =>
    new HttpResponse(
      new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode('{"'));
        },
      }),
      { status, headers: { 'Content-Type': 'application/json' } },
    );

  it.each([200, 400])('corps bloqué (%i) : lève une ApiError timeout', async (status) => {
    server.use(http.post(`${BASE}/api/v1/auth/otp/`, () => stalledBody(status)));
    const { api } = setup({ timeoutMs: 100 });
    await expect(
      api.POST('/api/v1/auth/otp/', { body: { phone: '622123456' } }),
    ).rejects.toMatchObject({ code: 'timeout', status: 0 });
  });

  it('corps du rafraîchissement bloqué : délai dépassé, session conservée', async () => {
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => stalledBody(200)),
    );
    const { api, tokens } = setup({ timeoutMs: 100 });
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code: 'timeout' });
    expect(tokens.getRefresh()).toBe('R0');
  });

  it('accepte toujours une réponse sans corps (204)', async () => {
    server.use(
      http.post(`${BASE}/api/v1/auth/logout/`, () => new HttpResponse(null, { status: 204 })),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const { response } = await api.POST('/api/v1/auth/logout/');
    expect(response.status).toBe(204);
  });
});

// FE-014 : la règle « jamais deux envois » (réserve QA FE-005) devient « jamais au-delà du délai, et
// un nombre borné de fois ». La protection après le délai est conservée telle quelle.
describe('un refresh token parti ne repart que dans le délai (réserve QA FE-005, FE-014)', () => {
  const RELOAD_KEY = 'boutik224.refresh';

  /** Page rechargée : seul le refresh a survécu, dans le stockage. */
  function reloaded(storage = memoryStorage(), options: Parameters<typeof setup>[0] = {}) {
    if (!storage.getItem(RELOAD_KEY)) storage.setItem(RELOAD_KEY, 'R0');
    const tokens = createTokenStore(storage);
    return { ...setup({ tokens, timeoutMs: 100, ...options }), tokens, storage };
  }

  /** Compte les envois du refresh et les appels à la ressource protégée. */
  function spy(respond: (n: number) => Response | Promise<Response>) {
    const sent: string[] = [];
    const protectedCalls: (string | null)[] = [];
    server.use(
      http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
        sent.push(((await request.json()) as { refresh: string }).refresh);
        return respond(sent.length);
      }),
      http.get(`${BASE}/api/v1/me/`, ({ request }) => {
        protectedCalls.push(request.headers.get('Authorization'));
        return HttpResponse.json(profile);
      }),
    );
    return { sent, protectedCalls };
  }

  const unfinished = () =>
    new HttpResponse(
      new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode('{"'));
        },
      }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );

  const failures: [string, () => Response | Promise<Response>, object][] = [
    ['200 au corps jamais terminé', unfinished, { code: 'timeout' }],
    ['coupure réseau', () => HttpResponse.error(), { code: 'network_error' }],
    [
      'délai dépassé avant la réponse',
      async () => {
        await delay(300);
        return HttpResponse.json(tokensBody(1));
      },
      { code: 'timeout' },
    ],
    ['504', () => HttpResponse.json(err('gateway_timeout'), { status: 504 }), { status: 504 }],
  ];

  it.each(failures)(
    'au rechargement, %s : envois bornés du même jeton, sans requête anonyme',
    async (_name, respond, expected) => {
      const { sent, protectedCalls } = spy(respond);
      const { api, onSessionExpired } = reloaded();
      await expect(api.GET('/api/v1/me/')).rejects.toMatchObject(expected);
      expect(sent).toEqual(['R0', 'R0', 'R0']);
      expect(protectedCalls).toEqual([]);
      expect(onSessionExpired).not.toHaveBeenCalled();
    },
  );

  it.each(failures)(
    'après %s et le délai passé, la demande suivante ferme la session sans renvoyer le jeton',
    async (_name, respond) => {
      const clocks = fakeClocks();
      const { sent } = spy(respond);
      const { api, tokens, storage, onSessionExpired } = reloaded();
      await api.GET('/api/v1/me/').catch(() => undefined);
      clocks.advance(60_000);
      sent.length = 0;
      await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({
        status: 401,
        code: 'invalid_token',
      });
      expect(sent).toEqual([]);
      expect(tokens.hasSession()).toBe(false);
      expect(storage.getItem(RELOAD_KEY)).toBeNull();
      expect(onSessionExpired).toHaveBeenCalledTimes(1);
    },
  );

  it('un 200 illisible consomme aussi le jeton : rien ne repart après le délai', async () => {
    const clocks = fakeClocks();
    const { sent } = spy(() => new HttpResponse('<html>', { status: 200 }));
    const { api } = reloaded();
    await api.GET('/api/v1/me/').catch(() => undefined);
    clocks.advance(60_000);
    sent.length = 0;
    await api.GET('/api/v1/me/').catch(() => undefined);
    expect(sent).toEqual([]);
  });

  // Deux pages vivantes sur le même stockage : la seconde attend la première, puis se sert du jeton
  // reçu. Le rechargement qui interrompt l'envoi est couvert par resume.test.ts et l'e2e.
  it('seconde page pendant un refresh : le jeton en vol n’est pas envoyé une seconde fois', async () => {
    let markStarted!: () => void;
    const started = new Promise<void>((r) => (markStarted = r));
    const { sent } = spy(async () => {
      markStarted();
      await delay(60);
      return HttpResponse.json(tokensBody(sent.length));
    });
    const first = reloaded(undefined, { timeoutMs: 1000 });
    const pending = first.api.GET('/api/v1/me/').catch(() => undefined);
    await started;
    const second = reloaded(first.storage, { timeoutMs: 1000 });
    await second.api.GET('/api/v1/me/');
    expect(sent).toEqual(['R0', 'R1']);
    await pending;
  });

  it('après une rotation réussie, le nouveau jeton sert au rechargement suivant', async () => {
    const { sent } = spy((n) => HttpResponse.json(tokensBody(n)));
    const first = reloaded();
    await first.api.GET('/api/v1/me/');
    await reloaded(first.storage).api.GET('/api/v1/me/');
    expect(sent).toEqual(['R0', 'R1']);
  });

  it.each([
    [429, 'rate_limited'],
    [400, 'validation_error'],
  ])('un %i est refusé avant toute rotation : le jeton reste utilisable', async (status, code) => {
    const { sent } = spy((n) =>
      n === 1 ? HttpResponse.json(err(code), { status }) : HttpResponse.json(tokensBody(1)),
    );
    const { api } = reloaded();
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code });
    await api.GET('/api/v1/me/');
    expect(sent).toEqual(['R0', 'R0']);
  });

  it('hors ligne : rien n’est envoyé, la session est conservée pour le retour du réseau', async () => {
    const { sent } = spy(() => HttpResponse.json(tokensBody(1)));
    const { api, tokens } = reloaded();
    const onLine = vi.fn(() => false);
    vi.stubGlobal('navigator', {
      get onLine() {
        return onLine();
      },
    });
    await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code: 'network_error' });
    expect(sent).toEqual([]);
    expect(tokens.hasSession()).toBe(true);
    onLine.mockReturnValue(true);
    await api.GET('/api/v1/me/');
    expect(sent).toEqual(['R0']);
    vi.unstubAllGlobals();
  });
});

describe('session remplacée pendant une requête (réserve QA)', () => {
  it('une écriture partie avec l’ancienne session n’est pas rejouée avec la nouvelle', async () => {
    const seen: (string | null)[] = [];
    let release!: () => void;
    const released = new Promise<void>((r) => (release = r));
    let markStarted!: () => void;
    const started = new Promise<void>((r) => (markStarted = r));
    let refreshCalls = 0;
    server.use(
      http.patch(`${BASE}/api/v1/me/`, async ({ request }) => {
        seen.push(request.headers.get('Authorization'));
        markStarted();
        await released;
        return HttpResponse.json(err('invalid_token'), { status: 401 });
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        refreshCalls++;
        return HttpResponse.json(tokensBody(1));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const pending = api.PATCH('/api/v1/me/', { body: { full_name: 'Ancienne' } });
    await started;
    tokens.clear();
    tokens.set({ access: 'B0', refresh: 'S0' });
    release();
    await expect(pending).rejects.toMatchObject({ status: 401, code: 'invalid_token' });
    expect(seen).toEqual(['Bearer A0']);
    expect(refreshCalls).toBe(0);
    expect(tokens.getRefresh()).toBe('S0');
  });

  it('la fin de l’ancien refresh n’efface pas celui de la nouvelle session', async () => {
    const sent: string[] = [];
    const gates: Record<string, { release: () => void; started: Promise<void> }> = {};
    const waiters: Record<string, { released: Promise<void>; markStarted: () => void }> = {};
    for (const key of ['R0', 'S0']) {
      let release!: () => void;
      let markStarted!: () => void;
      const released = new Promise<void>((r) => (release = r));
      const started = new Promise<void>((r) => (markStarted = r));
      gates[key] = { release, started };
      waiters[key] = { released, markStarted };
    }
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer A2'
          ? HttpResponse.json(profile)
          : HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
      http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
        const { refresh } = (await request.json()) as { refresh: string };
        sent.push(refresh);
        waiters[refresh]!.markStarted();
        await waiters[refresh]!.released;
        return HttpResponse.json(tokensBody(refresh === 'R0' ? 1 : 2));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const old = api.GET('/api/v1/me/').catch((e: unknown) => e);
    await gates.R0!.started;
    tokens.clear();
    tokens.set({ access: 'B0', refresh: 'S0' });
    const second = api.GET('/api/v1/me/');
    await gates.S0!.started;
    gates.R0!.release();
    await old;
    const third = api.GET('/api/v1/me/');
    await delay(20);
    gates.S0!.release();
    const results = await Promise.all([second, third]);
    expect(results.map((r) => r.data?.id)).toEqual([42, 42]);
    expect(sent).toEqual(['R0', 'S0']);
  });
});

describe('refresh au sort inconnu : message honnête (réserve QA FE-001-b)', () => {
  const KEY = 'boutik224.refresh';
  const reload = (storage = seeded()) => {
    const tokens = createTokenStore(storage);
    return { ...setup({ tokens }), tokens, storage };
  };
  const seeded = () => {
    const storage = memoryStorage();
    storage.setItem(KEY, 'R0');
    return storage;
  };
  function respondRefresh(respond: (n: number) => Response) {
    const sent: string[] = [];
    const protectedCalls: (string | null)[] = [];
    server.use(
      http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
        sent.push(((await request.json()) as { refresh: string }).refresh);
        return respond(sent.length);
      }),
      http.get(`${BASE}/api/v1/me/`, ({ request }) => {
        protectedCalls.push(request.headers.get('Authorization'));
        return HttpResponse.json(profile);
      }),
    );
    return { sent, protectedCalls };
  }

  it.each([
    ['coupure', () => HttpResponse.error()],
    ['503', () => HttpResponse.json(err('service_unavailable'), { status: 503 })],
    ['200 {}', () => HttpResponse.json({})],
    ['200 sans refresh', () => HttpResponse.json({ access: 'A1' })],
    ['200 sans accès', () => HttpResponse.json({ refresh: 'R1' })],
    ['200 vide', () => new HttpResponse('', { status: 200 })],
    ['204', () => new HttpResponse(null, { status: 204 })],
    ['200 HTML', () => new HttpResponse('<html>', { status: 200 })],
  ] as [string, (n: number) => Response][])(
    '%s après le délai : demande de se reconnecter, sans requête anonyme ni second envoi',
    async (_name, respond) => {
      // La réponse n'arrive qu'après le délai de grâce : plus aucun renvoi possible.
      const clocks = fakeClocks();
      const { sent, protectedCalls } = respondRefresh((n) => (clocks.advance(60_000), respond(n)));
      const { api, tokens } = reload();
      const error = await api.GET('/api/v1/me/').catch((e: unknown) => e);
      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ reconnect: true });
      expect(messageFor(error)).toMatch(/reconnecter/);
      expect(messageFor(error)).not.toMatch(/réessayez/i);
      await expect(api.GET('/api/v1/me/')).rejects.toMatchObject({ code: 'invalid_token' });
      expect(tokens.hasSession()).toBe(false);
      expect(sent).toEqual(['R0']);
      expect(protectedCalls).toEqual([]);
    },
  );

  it('un refus avant consommation (429) ne demande pas de se reconnecter', async () => {
    respondRefresh(() => HttpResponse.json(err('rate_limited'), { status: 429 }));
    const { api } = reload();
    const error = await api.GET('/api/v1/me/').catch((e: unknown) => e);
    expect((error as ApiError).reconnect).toBeFalsy();
  });

  it('nouveau refresh impossible à écrire : l’ancien ne repart pas au rechargement', async () => {
    const { sent } = respondRefresh((n) => HttpResponse.json(tokensBody(n)));
    const storage = seeded();
    const write = storage.setItem.bind(storage);
    storage.setItem = (key, value) => {
      if (key === KEY) throw new Error('quota');
      write(key, value);
    };
    const first = reload(storage);
    await first.api.GET('/api/v1/me/');
    expect(first.tokens.getRefresh()).toBe('R1');
    const second = reload(Object.assign(storage, { setItem: write }));
    await second.api.GET('/api/v1/me/').catch(() => undefined);
    expect(sent).toEqual(['R0']);
  });

  it('401 arrivé après l’échec du refresh : la même erreur, la session reste à l’écran', async () => {
    let release!: () => void;
    const released = new Promise<void>((r) => (release = r));
    const { sent } = respondRefresh(() => HttpResponse.error());
    server.use(
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
      // Une autre route : l'ordre d'arrivée de deux demandes identiques n'est pas garanti.
      http.get(`${BASE}/api/v1/shops/mine/`, async () => {
        await released;
        return HttpResponse.json(err('invalid_token'), { status: 401 });
      }),
    );
    const { api, tokens, onSessionExpired } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const first = api.GET('/api/v1/me/').catch((e: unknown) => e);
    const late = api.GET('/api/v1/shops/mine/').catch((e: unknown) => e);
    await expect(first).resolves.toMatchObject({ resumable: true });
    release();
    await expect(late).resolves.toMatchObject({ resumable: true, code: 'network_error' });
    expect(tokens.hasSession()).toBe(true);
    expect(onSessionExpired).not.toHaveBeenCalled();
    // Le 401 tardif ne relance rien de plus que les trois envois de la première demande.
    expect(sent).toEqual(['R0', 'R0', 'R0']);
  });
});

describe('gardes de session (réserve QA FE-001-b)', () => {
  /** PATCH refusé en 401, retenu jusqu'à `release()`. */
  function heldPatch() {
    let release!: () => void;
    let markStarted!: () => void;
    const released = new Promise<void>((r) => (release = r));
    const started = new Promise<void>((r) => (markStarted = r));
    const seen: (string | null)[] = [];
    server.use(
      http.patch(`${BASE}/api/v1/me/`, async ({ request }) => {
        seen.push(request.headers.get('Authorization'));
        markStarted();
        await released;
        return HttpResponse.json(err('invalid_token'), { status: 401 });
      }),
    );
    return { seen, started, release: () => release() };
  }

  it('connexion sans déconnexion préalable : l’écriture n’est pas rejouée', async () => {
    const patch = heldPatch();
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const pending = api.PATCH('/api/v1/me/', { body: { full_name: 'Ancienne' } });
    await patch.started;
    tokens.set({ access: 'B0', refresh: 'S0' });
    patch.release();
    await expect(pending).rejects.toMatchObject({ code: 'invalid_token' });
    expect(patch.seen).toEqual(['Bearer A0']);
  });

  it('session remplacée pendant le refresh : l’écriture n’est pas rejouée', async () => {
    const seen: (string | null)[] = [];
    let release!: () => void;
    let markStarted!: () => void;
    const released = new Promise<void>((r) => (release = r));
    const started = new Promise<void>((r) => (markStarted = r));
    server.use(
      http.patch(`${BASE}/api/v1/me/`, ({ request }) => {
        seen.push(request.headers.get('Authorization'));
        return HttpResponse.json(err('invalid_token'), { status: 401 });
      }),
      http.post(`${BASE}/api/v1/auth/refresh/`, async () => {
        markStarted();
        await released;
        return HttpResponse.json(tokensBody(1));
      }),
    );
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    const pending = api.PATCH('/api/v1/me/', { body: { full_name: 'Ancienne' } });
    await started;
    tokens.clear();
    tokens.set({ access: 'B0', refresh: 'S0' });
    release();
    await expect(pending).rejects.toMatchObject({ code: 'invalid_token' });
    expect(seen).toEqual(['Bearer A0']);
  });
});

describe('référentiels publics', () => {
  it.each(['categories', 'communes', 'trades'] as const)(
    '/ref/%s/ : ni jeton ni rafraîchissement, même avec une session à renouveler',
    async (name) => {
      let auth: string | null = 'x';
      let refreshes = 0;
      server.use(
        http.get(`${BASE}/api/v1/ref/${name}/`, ({ request }) => {
          auth = request.headers.get('Authorization');
          return HttpResponse.json([]);
        }),
        http.post(`${BASE}/api/v1/auth/refresh/`, () => {
          refreshes++;
          return HttpResponse.json(tokensBody(1));
        }),
      );
      // Rechargement de page : un refresh conservé, aucun jeton d'accès en mémoire.
      const storage = memoryStorage();
      storage.setItem('boutik224.refresh', 'R0');
      const tokens = createTokenStore(storage);
      const { api } = setup({ tokens });
      await api.GET(`/api/v1/ref/${name}/`);
      expect(auth).toBeNull();
      expect(refreshes).toBe(0);
    },
  );
});

describe('vitrine publique', () => {
  const shop = `${BASE}/api/v1/shops/7/`;
  const staleSession = () => {
    const storage = memoryStorage();
    storage.setItem('boutik224.refresh', 'R0');
    return createTokenStore(storage);
  };

  it('la lecture ne porte aucun jeton et ne renouvelle rien', async () => {
    let auth: string | null = 'x';
    server.use(
      http.get(shop, ({ request }) => {
        auth = request.headers.get('Authorization');
        return HttpResponse.json({ id: 7 });
      }),
    );
    const tokens = staleSession();
    const { api } = setup({ tokens });
    await api.GET('/api/v1/shops/{shop_id}/', { params: { path: { shop_id: 7 } } });
    expect(auth).toBeNull();
    expect(tokens.getRefresh()).toBe('R0');
  });

  it('la modification garde son jeton, comme « ma vitrine »', async () => {
    const sent: (string | null)[] = [];
    const seen = ({ request }: { request: Request }) => {
      sent.push(request.headers.get('Authorization'));
      return HttpResponse.json({ id: 7 });
    };
    server.use(http.patch(shop, seen), http.get(`${BASE}/api/v1/shops/mine/`, seen));
    const { api, tokens } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await api.PATCH('/api/v1/shops/{shop_id}/', {
      params: { path: { shop_id: 7 } },
      body: { name: 'x' },
    });
    await api.GET('/api/v1/shops/mine/');
    expect(sent).toEqual(['Bearer A0', 'Bearer A0']);
  });
});

describe('codes 401 du contrat', () => {
  // Lus dans le schéma généré : un code renommé par le backend fait échouer ce test.
  const schema = readFileSync('src/api/generated/schema.d.ts', 'utf8');
  const [, sentence = ''] = /Authentification requise\. (.*?) Dans les deux cas/.exec(schema) ?? [];
  const codes = [...sentence.matchAll(/`(\w+)` :/g)].map(([, code]) => code!);

  it('sont bien trouvés', () => {
    expect(codes).toEqual(['not_authenticated', 'invalid_token']);
  });

  it.each(codes)('%s : la session est renouvelée et la requête rejouée', async (code) => {
    server.use(
      http.get(`${BASE}/api/v1/me/`, ({ request }) =>
        request.headers.get('Authorization') === 'Bearer A1'
          ? HttpResponse.json({ id: 1 })
          : HttpResponse.json(err(code), { status: 401 }),
      ),
    );
    const sent: unknown[] = [];
    server.use(
      http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
        sent.push(await request.json());
        return HttpResponse.json({
          access: 'A1',
          refresh: 'R1',
          access_expires_in: 900,
          refresh_expires_in: 2592000,
        });
      }),
    );
    const { api, tokens, onSessionExpired } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await expect(api.GET('/api/v1/me/')).resolves.toMatchObject({ data: { id: 1 } });
    expect(sent).toEqual([{ refresh: 'R0' }]);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });
});

// FE-049, revue : l'écart automatique vaut exactement l'attente maximale, un rien suffisait à
// sauter le troisième envoi.
describe('renvoi du refresh, horloges simulées', () => {
  async function sends(afterSend: (n: number, clocks: ReturnType<typeof fakeClocks>) => void) {
    const clocks = fakeClocks();
    const sent: number[] = [];
    server.use(
      http.post(`${BASE}/api/v1/auth/refresh/`, () => {
        sent.push(clocks.now());
        afterSend(sent.length, clocks);
        return HttpResponse.error();
      }),
      http.get(`${BASE}/api/v1/me/`, () =>
        HttpResponse.json(err('invalid_token'), { status: 401 }),
      ),
    );
    const { api, tokens, sleeps } = setup();
    tokens.set({ access: 'A0', refresh: 'R0' });
    await api.GET('/api/v1/me/').catch(() => undefined);
    return { count: sent.length, sleeps };
  }

  it.each([0, 0.4, 0.6, 1.5])(
    'le deuxième envoi échoue en %s ms : trois envois, aucune attente au-delà de 3 s',
    async (ms) => {
      const { count, sleeps } = await sends((n, clocks) => n === 1 && clocks.advance(ms));
      expect(count).toBe(3);
      expect(Math.max(...sleeps)).toBeLessThanOrEqual(3000);
    },
  );

  it('l’horloge recule un peu pendant le deuxième envoi : toujours trois envois', async () => {
    const { count, sleeps } = await sends((n, clocks) => {
      if (n === 1) clocks.shiftWall(50);
      if (n === 2) clocks.shiftWall(-50);
    });
    expect(count).toBe(3);
    expect(Math.max(...sleeps)).toBeLessThanOrEqual(3000);
  });
});
