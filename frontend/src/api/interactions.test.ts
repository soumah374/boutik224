/** Signalement de fréquentation (FE-023) : une requête d'arrière-plan qui ne touche pas la session. */
import { createApiClient } from './client';
import { createTokenStore } from './tokens';
import { memoryStorage } from '../test/render';
import { API, apiError } from '../test/server';

function setup(respond: () => Response = () => new Response(null, { status: 202 })) {
  const calls: { url: string; init: RequestInit }[] = [];
  const tokens = createTokenStore(memoryStorage());
  const onSessionExpired = vi.fn();
  const api = createApiClient({
    baseUrl: API,
    tokens,
    onSessionExpired,
    sleep: () => Promise.resolve(),
    fetchImpl: (input, init) => {
      calls.push({ url: String(input), init: init! });
      return Promise.resolve(respond());
    },
  });
  const signal = () =>
    api.POST('/api/v1/shops/{shop_id}/interactions/', {
      params: { path: { shop_id: 7 } },
      body: { kind: 'call' },
      keepalive: true,
    });
  const authorization = () => new Headers(calls[0]!.init.headers).get('Authorization');
  return { api, tokens, calls, signal, authorization, onSessionExpired };
}

const refused = (status: number, code: string) => () =>
  Response.json(apiError(code, 'x'), { status });

describe('signalement d’une interaction', () => {
  it('`keepalive` parvient à fetch, pour survivre au passage en arrière-plan', async () => {
    const { calls, signal } = setup();
    await signal().catch(() => undefined);
    expect(calls[0]!.url).toBe(`${API}/api/v1/shops/7/interactions/`);
    expect(calls[0]!.init.keepalive).toBe(true);
  });

  it('les autres requêtes ne le demandent pas', async () => {
    const { api, calls } = setup(() => Response.json([]));
    await api.GET('/api/v1/ref/trades/');
    expect(calls[0]!.init.keepalive).toBeFalsy();
  });

  it('avec un jeton d’accès, la session est reconnue', async () => {
    const { tokens, signal, authorization } = setup();
    tokens.set({ access: 'access-1', refresh: 'refresh-1' });
    await signal().catch(() => undefined);
    expect(authorization()).toBe('Bearer access-1');
  });

  it('après un rechargement (pas d’accès en mémoire) : aucun rafraîchissement', async () => {
    const storage = memoryStorage({ 'boutik224.refresh': 'refresh-1' });
    const calls: string[] = [];
    const api = createApiClient({
      baseUrl: API,
      tokens: createTokenStore(storage),
      onSessionExpired: () => undefined,
      fetchImpl: (input) => {
        calls.push(String(input));
        return Promise.resolve(new Response(null, { status: 202 }));
      },
    });
    await api.POST('/api/v1/shops/{shop_id}/interactions/', {
      params: { path: { shop_id: 7 } },
      body: { kind: 'view' },
    });
    expect(calls).toEqual([`${API}/api/v1/shops/7/interactions/`]);
  });

  it('401 : un seul envoi, ni rafraîchissement ni déconnexion', async () => {
    const { tokens, calls, signal, onSessionExpired } = setup(refused(401, 'invalid_token'));
    tokens.set({ access: 'perime', refresh: 'refresh-1' });
    await expect(signal()).rejects.toMatchObject({ status: 401 });
    expect(calls).toHaveLength(1);
    expect(tokens.getRefresh()).toBe('refresh-1');
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it.each([429, 500, 503])('%i : aucune nouvelle tentative', async (status) => {
    const { calls, signal } = setup(refused(status, 'x'));
    await expect(signal()).rejects.toMatchObject({ status });
    expect(calls).toHaveLength(1);
  });
});
