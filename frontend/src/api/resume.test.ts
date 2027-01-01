// @vitest-environment node
/**
 * Reprise d'un renouvellement au sort inconnu (FE-014). Le serveur accepte le dernier refresh
 * remplacé pendant 60 s au plus après la rotation (BE-013-b) ; au-delà, il révoque l'appareil.
 */
import { delay, http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { fakeClocks } from '../test/clocks';
import { createApiClient, type ApiClientOptions } from './client';
import { ApiError, messageFor } from './errors';
import { createTokenStore } from './tokens';

type Clocks = ReturnType<typeof fakeClocks>;

const BASE = 'http://api.test';
const REFRESH = 'boutik224.refresh';
const SENT = 'boutik224.refresh_sent';
const SEEN = 'boutik224.refresh_seen';
const server = setupServer();
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
afterAll(() => server.close());

let clock: Clocks;
beforeEach(() => {
  clock = fakeClocks();
});

const err = (code: string) => ({ code, message: 'm', details: {} });
const pair = (n: number) => ({
  access: `A${n}`,
  refresh: `R${n}`,
  access_expires_in: 900,
  refresh_expires_in: 2592000,
});
const ok = (n = 1) => HttpResponse.json(pair(n));
const cut = () => HttpResponse.error();
const status = (code: number, headers?: Record<string, string>) => () =>
  HttpResponse.json(err('x'), { status: code, ...(headers && { headers }) });
const truncated = () =>
  new HttpResponse(
    new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('{"'));
      },
    }),
    { status: 200, headers: { 'Content-Type': 'application/json' } },
  );

const memoryStorage = (initial: Record<string, string> = {}): Storage => {
  const m = new Map(Object.entries(initial));
  return {
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => void m.set(k, v),
    removeItem: (k) => void m.delete(k),
  } as Storage;
};

type Respond = (n: number, refresh: string) => Response | Promise<Response>;

function api(respond: Respond) {
  const sent: string[] = [];
  const urls: string[] = [];
  const protectedCalls: (string | null)[] = [];
  server.use(
    http.post(`${BASE}/api/v1/auth/refresh/`, async ({ request }) => {
      urls.push(request.url);
      const { refresh } = (await request.json()) as { refresh: string };
      sent.push(refresh);
      return respond(sent.length, refresh);
    }),
    http.get(`${BASE}/api/v1/me/`, ({ request }) => {
      protectedCalls.push(request.headers.get('Authorization'));
      return HttpResponse.json({ id: 42 });
    }),
  );
  return { sent, urls, protectedCalls };
}

/** Une page : ses jetons en mémoire, sur le stockage partagé. */
function page(storage = seeded(), options: Partial<ApiClientOptions> = {}) {
  const tokens = createTokenStore(storage);
  const onSessionExpired = vi.fn();
  const sleeps: number[] = [];
  const client = createApiClient({
    baseUrl: BASE,
    tokens,
    onSessionExpired,
    sleep: async (ms) => {
      sleeps.push(ms);
      clock.advance(ms);
    },
    ...options,
  });
  const me = () => client.GET('/api/v1/me/');
  const failure = () =>
    me().then(
      () => {
        throw new Error('la requête devait échouer');
      },
      (error: unknown) => error as ApiError,
    );
  return { tokens, storage, onSessionExpired, sleeps, me, failure };
}
const seeded = () => memoryStorage({ [REFRESH]: 'R0' });
const marker = (storage: Storage) => storage.getItem(SENT);

describe('sort inconnu : le même jeton repart dans le délai', () => {
  it.each([
    ['coupure réseau', cut, {}],
    ['délai dépassé', async () => (await delay(200), ok()), { timeoutMs: 50 }],
    ['corps tronqué', truncated, { timeoutMs: 50 }],
    ['500', status(500), {}],
    ['503', status(503), {}],
    ['504', status(504), {}],
    ['200 inexploitable', () => HttpResponse.json({}), {}],
    ['200 HTML (portail captif)', () => new HttpResponse('<html>', { status: 200 }), {}],
  ] as [string, () => Response | Promise<Response>, Partial<ApiClientOptions>][])(
    '%s : la session continue',
    async (_name, failure, options) => {
      const { sent, protectedCalls } = api((n) => (n === 1 ? failure() : ok()));
      const { me, sleeps, tokens, storage } = page(seeded(), options);
      await me();
      expect(sent).toEqual(['R0', 'R0']);
      expect(sleeps).toEqual([1000]);
      expect(protectedCalls).toEqual(['Bearer A1']);
      expect(tokens.getRefresh()).toBe('R1');
      expect(marker(storage)).toBeNull();
    },
  );

  it('attend de plus en plus, et s’arrête à trois envois par demande', async () => {
    const { sent, protectedCalls } = api(cut);
    const { failure, sleeps, tokens, onSessionExpired } = page();
    const error = await failure();
    expect(sent).toEqual(['R0', 'R0', 'R0']);
    expect(sleeps).toEqual([1000, 3000]);
    expect(protectedCalls).toEqual([]);
    expect(error).toMatchObject({ code: 'network_error', reconnect: false, resumable: true });
    expect(messageFor(error)).toMatch(/Réessayez tout de suite/);
    expect(tokens.hasSession()).toBe(true);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('le jeton ne passe ni par l’URL ni par la console, et rien d’autre n’est stocké', async () => {
    const logs = (['log', 'info', 'warn', 'error', 'debug'] as const).map((level) =>
      vi.spyOn(console, level),
    );
    const { urls } = api(cut);
    const storage = seeded();
    const written = vi.spyOn(storage, 'setItem');
    await page(storage).failure();
    expect(urls).toEqual(Array(3).fill(`${BASE}/api/v1/auth/refresh/`));
    logs.forEach((log) => expect(log).not.toHaveBeenCalled());
    // Des horodatages, un compte et la fin du jeton déjà stocké, rien d'autre.
    const values = (wanted: string) =>
      written.mock.calls.filter(([key]) => key === wanted).map(([, value]) => value);
    expect(new Set(written.mock.calls.map(([key]) => key))).toEqual(new Set([SENT, SEEN]));
    expect(values(SENT)).toHaveLength(3);
    values(SENT).forEach((value) => expect(value).toMatch(/^\d{13}:\d:\d+:R0$/));
    values(SEEN).forEach((value) => expect(value).toMatch(/^\d{13}:\d{13}$/));
  });
});

describe('limite comptée depuis le premier envoi', () => {
  it.each([
    [34_999, 2],
    [35_000, 1],
    [60_000, 1],
  ])('après %i ms : %i envoi(s) au total', async (elapsed, total) => {
    const clocks = clock;
    const { sent } = api((n) => (n === 1 ? cut() : ok()));
    // Une seule tentative automatique possible : l'attente fait passer le temps voulu.
    const { me } = page(seeded(), { sleep: async () => clocks.advance(elapsed) });
    await me().catch(() => undefined);
    expect(sent).toHaveLength(total);
  });

  it('un renvoi ne repousse pas la limite', async () => {
    const clocks = clock;
    const { sent } = api(cut);
    const { failure, storage } = page(seeded(), {
      sleep: async () => clocks.advance(12_000),
    });
    const first = clocks.now();
    const error = await failure();
    // 0, 12 et 24 s. Le troisième envoi n'a pas déplacé l'origine.
    expect(sent).toHaveLength(3);
    expect(marker(storage)).toBe(`${first}:3:32000:R0`);
    expect(error).toMatchObject({ resumable: true });
    clocks.advance(11_000);
    await expect(failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toHaveLength(3);
  });

  it('la fenêtre raccourcit quand le délai maximal d’une requête s’allonge', async () => {
    const clocks = clock;
    const { sent } = api(cut);
    const { failure } = page(seeded(), {
      timeoutMs: 30_000,
      sleep: async () => clocks.advance(25_000),
    });
    const error = await failure();
    expect(sent).toHaveLength(1);
    expect(error).toMatchObject({ reconnect: true });
  });

  it('une attente étirée (onglet en arrière-plan) annule le renvoi', async () => {
    const clocks = clock;
    const { sent } = api(cut);
    const { failure, tokens } = page(seeded(), { sleep: async () => clocks.advance(600_000) });
    await expect(failure()).resolves.toMatchObject({ reconnect: true });
    expect(sent).toHaveLength(1);
    expect(tokens.hasSession()).toBe(true);
  });
});

describe('après un rechargement', () => {
  async function lostThenReload(wait: (clocks: Clocks) => void) {
    const clocks = clock;
    let failing = true;
    const spy = api(() => (failing ? cut() : ok()));
    const storage = seeded();
    await page(storage).failure();
    failing = false;
    wait(clocks);
    spy.sent.length = 0;
    return { ...spy, clocks, storage, next: page(storage) };
  }

  it('dans le délai : le jeton repart et la session continue', async () => {
    const { sent, next, protectedCalls } = await lostThenReload((c) => c.advance(20_000));
    await next.me();
    expect(sent).toEqual(['R0']);
    expect(protectedCalls).toEqual(['Bearer A1']);
  });

  it.each([
    ['délai dépassé', (c: Clocks) => c.advance(35_000)],
    ['heure reculée avant le premier envoi', (c) => c.shiftWall(-600_000)],
    ['heure avancée', (c) => c.shiftWall(3_600_000)],
  ] as [string, (c: Clocks) => void][])('%s : session fermée sans envoi', async (_name, wait) => {
    const { sent, next, storage } = await lostThenReload(wait);
    await expect(next.failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual([]);
    expect(storage.getItem(REFRESH)).toBeNull();
    expect(next.onSessionExpired).toHaveBeenCalledTimes(1);
  });

  it.each(['1', 'abc', '12:', ':1', '-5:1'])(
    'marqueur « %s » (ancienne version ou illisible) : aucun renvoi',
    async (value) => {
      const { sent } = api(() => ok());
      const storage = seeded();
      storage.setItem(SENT, value);
      await expect(page(storage).failure()).resolves.toMatchObject({ code: 'invalid_token' });
      expect(sent).toEqual([]);
    },
  );
});

describe('doute sur l’horloge : pas de renvoi', () => {
  it.each([
    ['heure reculée', -10_000],
    ['heure avancée, ou veille', 10_000],
  ])('%s pendant la page', async (_name, shift) => {
    const clocks = clock;
    const { sent } = api(cut);
    const { failure, storage } = page(seeded(), { sleep: async () => clocks.shiftWall(shift) });
    await expect(failure()).resolves.toMatchObject({ reconnect: true });
    expect(sent).toHaveLength(1);
    // Le doute est retenu : un rechargement, sur la seule horloge murale, ne le lève pas.
    expect(marker(storage)).toBe('1');
  });

  it('un petit ajustement de l’heure ne gêne pas', async () => {
    const clocks = clock;
    const { sent } = api((n) => (n === 1 ? cut() : ok()));
    await page(seeded(), { sleep: async () => clocks.shiftWall(500) }).me();
    expect(sent).toHaveLength(2);
  });
});

describe('hors ligne puis retour du réseau', () => {
  const network = () => {
    const state = { onLine: true };
    const locks = navigator.locks;
    vi.stubGlobal('navigator', {
      locks,
      get onLine() {
        return state.onLine;
      },
    });
    return state;
  };

  it('hors ligne pendant l’attente : rien ne part, puis le jeton repart au retour', async () => {
    const state = network();
    const { sent } = api((n) => (n === 1 ? cut() : ok()));
    let drop = true;
    const { me, failure, tokens } = page(seeded(), {
      sleep: async () => {
        if (drop) state.onLine = false;
        drop = false;
      },
    });
    await expect(failure()).resolves.toMatchObject({ resumable: true });
    await expect(failure()).resolves.toMatchObject({ code: 'network_error', resumable: true });
    expect(sent).toEqual(['R0']);
    expect(tokens.hasSession()).toBe(true);
    state.onLine = true;
    await me();
    expect(sent).toEqual(['R0', 'R0']);
  });

  it('retour après le délai : session fermée sans renvoi', async () => {
    const clocks = clock;
    const state = network();
    const { sent } = api(cut);
    const { failure } = page(seeded(), { sleep: async () => void (state.onLine = false) });
    await failure();
    clocks.advance(120_000);
    await expect(failure()).resolves.toMatchObject({ code: 'network_error', resumable: false });
    state.onLine = true;
    await expect(failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual(['R0']);
  });
});

describe('réponses à un renvoi', () => {
  it('401 (délai serveur à 0, ou dépassé) : session terminée', async () => {
    const { sent } = api((n) => (n === 1 ? cut() : status(401)()));
    const { failure, tokens, onSessionExpired } = page();
    await expect(failure()).resolves.toMatchObject({ status: 401 });
    expect(sent).toHaveLength(2);
    expect(tokens.hasSession()).toBe(false);
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });

  // Au-delà de 3 s, la demande ne patiente pas d'elle-même : la suivante attend le créneau.
  it('429 : le renvoi attend Retry-After', async () => {
    const limited = status(429, { 'Retry-After': '7' });
    const { sent } = api((n) => [cut(), limited(), ok()][n - 1]!);
    const { me, failure, sleeps } = page();
    await expect(failure()).resolves.toMatchObject({ status: 429, resumable: true });
    await me();
    expect(sleeps).toEqual([1000, 7000]);
    expect(sent).toHaveLength(3);
  });

  it('429 dont le Retry-After dépasse le délai : reconnexion, sans autre envoi', async () => {
    const { sent } = api((n) => (n === 1 ? cut() : status(429, { 'Retry-After': '120' })()));
    const { failure } = page();
    await expect(failure()).resolves.toMatchObject({ status: 429, reconnect: true });
    await expect(failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toHaveLength(2);
  });

  it('429 à un renvoi : le premier envoi a pu aboutir, le marqueur reste', async () => {
    const clocks = clock;
    const { sent } = api((n) => (n === 1 ? cut() : status(429)()));
    const { failure, storage } = page();
    await failure();
    expect(marker(storage)).not.toBeNull();
    clocks.advance(40_000);
    sent.length = 0;
    await failure();
    expect(sent).toEqual([]);
  });

  it('400 à un renvoi : plus d’envoi automatique, le marqueur reste', async () => {
    const { sent } = api((n) => (n === 1 ? cut() : status(400)()));
    const { failure, storage } = page();
    await failure();
    expect(sent).toHaveLength(2);
    expect(marker(storage)).not.toBeNull();
  });
});

describe('session changée entre deux envois', () => {
  it.each([
    ['déconnexion', false],
    ['nouvelle connexion', true],
  ])('%s ici : ni renvoi, ni résurrection, ni fermeture', async (_name, login) => {
    const { sent } = api(cut);
    const storage = seeded();
    const tab = page(storage, {
      sleep: async () => {
        tab.tokens.clear();
        if (login) tab.tokens.set({ access: 'B0', refresh: 'S0' });
      },
    });
    await tab.failure().catch(() => undefined);
    expect(sent).toEqual(['R0']);
    expect(storage.getItem(REFRESH)).toBe(login ? 'S0' : null);
    expect(tab.onSessionExpired).not.toHaveBeenCalled();
  });

  it('connexion dans un autre onglet, pas encore signalée : l’ancien jeton ne repart pas', async () => {
    const { sent } = api(cut);
    const storage = seeded();
    const other = createTokenStore(storage);
    const tab = page(storage, {
      sleep: async () => other.set({ access: 'B0', refresh: 'S0' }),
    });
    await tab.failure().catch(() => undefined);
    expect(sent).toEqual(['R0']);
    expect(storage.getItem(REFRESH)).toBe('S0');
    expect(tab.onSessionExpired).not.toHaveBeenCalled();
  });

  it('pendant l’attente du verrou : rien ne part au nom de l’ancienne demande', async () => {
    const { sent } = api(() => ok());
    const storage = seeded();
    storage.setItem('boutik224.session', 's1');
    let release!: () => void;
    const held = new Promise<void>((resolve) => (release = resolve));
    void navigator.locks.request('boutik224.refresh:s1', {}, () => held);
    const tab = page(storage, { timeoutMs: 1000 });
    const pending = tab.me();
    await delay(20);
    tab.tokens.set({ access: 'B0', refresh: 'S0' });
    release();
    await pending;
    expect(sent).toEqual([]);
    expect(storage.getItem(REFRESH)).toBe('S0');
  });

  it('jeton remplacé ailleurs pendant l’envoi : un 401 ne ferme pas la session', async () => {
    const storage = seeded();
    const other = createTokenStore(storage);
    api(() => {
      other.rotate(pair(7));
      return status(401)();
    });
    const tab = page(storage);
    await tab.failure();
    expect(storage.getItem(REFRESH)).toBe('R7');
    expect(tab.onSessionExpired).not.toHaveBeenCalled();
  });
});

describe('plusieurs onglets', () => {
  /** Compte les envois en même temps au serveur. */
  function slow(respond: Respond) {
    const state = { running: 0, most: 0 };
    const spy = api(async (n, refresh) => {
      state.most = Math.max(state.most, ++state.running);
      await delay(20);
      state.running--;
      return respond(n, refresh);
    });
    return { ...spy, state };
  }

  it('un seul envoi à la fois, le second onglet prend le nouveau jeton', async () => {
    const { sent, state } = slow((n) => ok(n));
    const storage = seeded();
    await Promise.all([page(storage).me(), page(storage).me()]);
    expect(state.most).toBe(1);
    expect(sent).toEqual(['R0', 'R1']);
    expect(storage.getItem(REFRESH)).toBe('R2');
  });

  it('après la coupure d’un onglet, l’autre renvoie le même jeton, un à la fois', async () => {
    const { sent, state } = slow((n) => (n <= 3 ? cut() : ok()));
    const storage = seeded();
    const first = page(storage);
    const second = page(storage);
    const [a] = await Promise.all([first.failure(), second.me()]);
    expect(a).toMatchObject({ resumable: true });
    expect(state.most).toBe(1);
    expect(sent).toEqual(['R0', 'R0', 'R0', 'R0']);
    expect(second.onSessionExpired).not.toHaveBeenCalled();
    expect(storage.getItem(REFRESH)).toBe('R1');
  });

  it('verrou non obtenu à temps : rien ne part, la session reste', async () => {
    const { sent } = api(() => ok());
    void navigator.locks.request('boutik224.refresh:s1', {}, () => new Promise(() => undefined));
    const storage = seeded();
    storage.setItem('boutik224.session', 's1');
    const { failure, tokens } = page(storage, { timeoutMs: 30 });
    await expect(failure()).resolves.toMatchObject({ code: 'timeout', reconnect: false });
    expect(sent).toEqual([]);
    expect(tokens.hasSession()).toBe(true);
  });

  it.each([
    ['absents', undefined],
    ['refusés', { request: () => Promise.reject(new DOMException('refus', 'SecurityError')) }],
  ])('Web Locks %s : aucun renvoi, comme avant', async (_name, locks) => {
    Object.defineProperty(navigator, 'locks', { configurable: true, value: locks });
    const { sent } = api(cut);
    const { failure, sleeps } = page();
    await expect(failure()).resolves.toMatchObject({ reconnect: true });
    await expect(failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual(['R0']);
    expect(sleeps).toEqual([]);
  });
});

describe('deux onglets déjà ouverts sur le même stockage (QA BE-013-b, intégration)', () => {
  const delayed = () =>
    api(async (n) => {
      await delay(20);
      return ok(n);
    });
  const noLocks = () =>
    Object.defineProperty(navigator, 'locks', { configurable: true, value: undefined });

  it('avec Web Locks : le même jeton n’est envoyé qu’une fois', async () => {
    const { sent } = delayed();
    const storage = seeded();
    const [first, second] = [page(storage), page(storage)];
    await Promise.all([first.me(), second.me()]);
    expect(sent.filter((token) => token === 'R0')).toHaveLength(1);
  });

  it('sans Web Locks : un seul envoi, et la session de personne n’est fermée', async () => {
    noLocks();
    const { sent } = delayed();
    const storage = seeded();
    const [first, second] = [page(storage), page(storage)];
    const [, blocked] = await Promise.all([first.me(), second.failure()]);
    expect(sent).toEqual(['R0']);
    expect(blocked).toMatchObject({ code: 'timeout', reconnect: false });
    expect(second.onSessionExpired).not.toHaveBeenCalled();
    expect(storage.getItem(REFRESH)).toBe('R1');
    // Le jeton reçu par le premier sert au second, sans nouveau code.
    await second.me();
    expect(sent).toEqual(['R0', 'R1']);
  });

  it('sans Web Locks, envoi d’un autre onglet resté sans réponse : fermeture après son délai', async () => {
    noLocks();
    const clocks = clock;
    const { sent } = api(cut);
    const storage = seeded();
    await page(storage).failure();
    const other = page(storage);
    await expect(other.failure()).resolves.toMatchObject({ code: 'timeout' });
    clocks.advance(20_000);
    await expect(other.failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual(['R0']);
  });
});

describe('stockage qui refuse toute écriture (navigation privée)', () => {
  it('le renouvellement n’est pas pris pour une déconnexion', async () => {
    api((n) => (n === 1 ? cut() : ok(n)));
    const refuse = () => {
      throw new Error('quota');
    };
    const storage = { getItem: () => null, setItem: refuse, removeItem: refuse } as unknown;
    const tab = page(storage as Storage);
    tab.tokens.set({ access: '', refresh: 'R0' });
    await tab.me();
    expect(tab.tokens.getRefresh()).toBe('R2');
    expect(tab.onSessionExpired).not.toHaveBeenCalled();
  });
});

describe('calendrier des envois (QA FE-014, majeur 2)', () => {
  /** Instants des envois, en ms depuis le premier. */
  function timed(respond: Respond) {
    const start = clock.now();
    const at: number[] = [];
    const spy = api((n, refresh) => {
      at.push(clock.now() - start);
      return respond(n, refresh);
    });
    return { ...spy, at, start };
  }

  it('un appui pendant une coupure brève ne condamne pas la session', async () => {
    let online = false;
    const { at } = timed(() => (online ? ok() : cut()));
    const { me, failure, onSessionExpired } = page();
    await failure();
    clock.advance(1_000);
    await expect(failure()).resolves.toMatchObject({ resumable: true, reconnect: false });
    online = true;
    await me();
    expect(at).toEqual([0, 1_000, 4_000, 12_000, 20_000]);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it('une demande trop précoce attend son créneau au lieu de compter un essai', async () => {
    const { at } = timed(cut);
    const { failure, sleeps } = page();
    await failure();
    await failure();
    expect(at).toEqual([0, 1_000, 4_000, 12_000]);
    expect(sleeps).toEqual([1_000, 3_000, 8_000]);
  });

  it('sept envois au plus pour un jeton, le dernier à 34 s ; la session tient jusque-là', async () => {
    const { at, sent } = timed(cut);
    const { failure, tokens, onSessionExpired } = page();
    let last = await failure();
    while (last.resumable) {
      expect(tokens.hasSession()).toBe(true);
      last = await failure();
    }
    expect(at).toEqual([0, 1_000, 4_000, 12_000, 20_000, 28_000, 34_000]);
    expect(last).toMatchObject({ reconnect: true });
    await expect(failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toHaveLength(7);
    expect(onSessionExpired).toHaveBeenCalledTimes(1);
  });

  it('minuterie en avance d’une milliseconde : toujours sept envois au plus', async () => {
    const { at, sent } = timed(() => (clock.advance(5), cut()));
    const { failure } = page(seeded(), { sleep: async (ms) => clock.advance(ms - 1) });
    let last = await failure();
    while (last.resumable) last = await failure();
    expect(sent).toHaveLength(7);
    expect(Math.max(...at)).toBeLessThan(35_000);
  });

  it('l’envoi de 34 s échoue : plus de « Réessayer », reconnexion annoncée aussitôt', async () => {
    // Deux échecs lents : le troisième et dernier envoi de la demande tombe au créneau de 34 s.
    const { at } = timed((n) => (clock.advance(n < 3 ? 17_000 : 0), cut()));
    await expect(page().failure()).resolves.toMatchObject({ resumable: false, reconnect: true });
    expect(at).toEqual([0, 17_000, 34_000]);
  });

  it('deux onglets et un rechargement partagent le même calendrier', async () => {
    const { at } = timed(cut);
    const storage = seeded();
    await page(storage).failure();
    await page(storage).failure();
    await page(storage).failure();
    expect(at).toEqual([0, 1_000, 4_000, 12_000, 20_000]);
  });

  it('429 au troisième envoi avec une longue attente : reconnexion annoncée', async () => {
    const limited = status(429, { 'Retry-After': '600' });
    api((n) => (n < 3 ? cut() : limited()));
    const error = await page().failure();
    expect(error).toMatchObject({ reconnect: true, resumable: false });
    expect(messageFor(error)).not.toMatch(/dans 10 minutes/);
  });

  it('Retry-After qui tient dans la fenêtre : la demande suivante l’attend aussi', async () => {
    const limited = status(429, { 'Retry-After': '20' });
    const { at } = timed((n) => [cut(), limited(), ok()][n - 1]!);
    const { me, failure } = page();
    await expect(failure()).resolves.toMatchObject({ status: 429, resumable: true });
    await me();
    expect(at).toEqual([0, 1_000, 21_000]);
  });

  it('échecs lents : trois envois au plus par demande, même avec du temps devant elle', async () => {
    const { at } = timed(() => (clock.advance(10_000), cut()));
    await page().failure();
    expect(at).toEqual([0, 10_000, 20_000]);
  });

  it('erreur du serveur : le message ne parle pas de coupure', async () => {
    api(status(503));
    const error = await page().failure();
    expect(messageFor(error)).toMatch(/service rencontre un problème.*tout de suite/i);
    expect(messageFor(error)).not.toMatch(/coupé/);
  });
});

describe('jeton déjà parti, puis rechargement (QA FE-014, majeur 3)', () => {
  it.each([429, 400])('un %i ne l’innocente pas : marqueur et origine conservés', async (code) => {
    let reached = false;
    api(() => (reached ? status(code)() : cut()));
    const storage = seeded();
    const first = clock.now();
    await page(storage).failure();
    reached = true;
    await page(storage).failure();
    expect(marker(storage)).toMatch(new RegExp(`^${first}:4:`));
  });
});

describe('écritures concurrentes et jeton non conservé (QA FE-014, mineur 3)', () => {
  it('jeton remplacé ailleurs pendant l’envoi : notre réponse ne l’écrase pas', async () => {
    const storage = seeded();
    const other = createTokenStore(storage);
    api(() => {
      other.rotate(pair(7));
      return ok();
    });
    await page(storage).me();
    expect(storage.getItem(REFRESH)).toBe('R7');
  });

  it('nouveau jeton non écrit : ses envois ne touchent pas au marqueur conservé', async () => {
    api((n) => (n === 1 ? ok() : cut()));
    const storage = seeded();
    const write = storage.setItem.bind(storage);
    storage.setItem = (key, value) => {
      if (key === REFRESH) throw new Error('quota');
      write(key, value);
    };
    const tab = page(storage);
    await tab.me();
    const kept = marker(storage);
    expect(kept).toMatch(/:R0$/);
    tab.tokens.set({ access: '', refresh: tab.tokens.getRefresh()! });
    const written = vi.spyOn(storage, 'setItem');
    await tab.failure();
    expect(written.mock.calls.filter(([key]) => key === SENT)).toEqual([]);
  });
});

describe('pendant l’attente d’un créneau, avant tout envoi de la demande', () => {
  /** Une demande perdue, puis une seconde qui doit attendre son créneau. */
  async function waiting(during: (tokens: ReturnType<typeof createTokenStore>) => void) {
    const spy = api(cut);
    let second = false;
    const tab = page(seeded(), {
      sleep: async (ms) => {
        clock.advance(ms);
        if (second) during(tab.tokens);
      },
    });
    await tab.failure();
    spy.sent.length = 0;
    second = true;
    return { ...spy, tab };
  }

  it('onglet ralenti au-delà de la fenêtre : reconnexion annoncée, rien ne part', async () => {
    const { sent, tab } = await waiting(() => clock.advance(600_000));
    const error = await tab.failure();
    expect(error).toMatchObject({ reconnect: true });
    expect(messageFor(error)).toMatch(/reconnecter/);
    expect(sent).toEqual([]);
  });

  it('renouvelé par un autre onglet : la demande aboutit avec le nouveau jeton', async () => {
    const { sent, protectedCalls, tab } = await waiting((tokens) => tokens.rotate(pair(7)));
    await tab.me();
    expect(sent).toEqual([]);
    expect(protectedCalls).toEqual(['Bearer A7']);
    expect(tab.onSessionExpired).not.toHaveBeenCalled();
  });

  it('nouvelle connexion : rien ne part au nom de l’ancienne', async () => {
    const { sent, tab } = await waiting((tokens) => tokens.set({ access: 'B0', refresh: 'S0' }));
    await tab.me().catch(() => undefined);
    expect(sent).toEqual([]);
    expect(tab.storage.getItem(REFRESH)).toBe('S0');
    expect(tab.onSessionExpired).not.toHaveBeenCalled();
  });
});

describe('heure reculée puis rechargement (FE-049-a)', () => {
  // Sans DOM dans ce fichier : la fenêtre et le document ne servent qu'à leurs événements.
  let view: EventTarget & { visibilityState?: string };
  beforeEach(() => {
    vi.stubGlobal('window', new EventTarget());
    view = new EventTarget();
    vi.stubGlobal('document', view);
  });

  /** La page s'en va (rechargement, fermeture propre). */
  const leave = () => window.dispatchEvent(new Event('pagehide'));
  /** Écran éteint, autre application, puis retour : dernier signe sûr avant qu'on tue la page. */
  function turn(state: 'hidden' | 'visible') {
    view.visibilityState = state;
    view.dispatchEvent(new Event('visibilitychange'));
  }
  const notified = () => window.dispatchEvent(Object.assign(new Event('storage'), { key: SENT }));

  /** Envois coupés (à 0, 1 et 4 s) sur une page, puis le réseau revient. */
  async function lost() {
    let failing = true;
    const spy = api(() => (failing ? cut() : ok()));
    const storage = seeded();
    const first = page(storage);
    await first.failure();
    failing = false;
    spy.sent.length = 0;
    return { ...spy, storage, first };
  }

  async function refused(sent: string[], storage: Storage) {
    const next = page(storage);
    await expect(next.failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual([]);
    expect(next.onSessionExpired).toHaveBeenCalledTimes(1);
  }

  async function resumed(sent: string[], storage: Storage) {
    await page(storage).me();
    expect(sent).toEqual(['R0']);
  }

  it('reculée juste avant de recharger : aucun renvoi', async () => {
    const { sent, storage } = await lost();
    clock.advance(26_000);
    clock.shiftWall(-10_000);
    leave();
    await refused(sent, storage);
  });

  it('page cachée puis tuée sans prévenir : le dernier instant vu suffit à refuser', async () => {
    const { sent, storage } = await lost();
    clock.advance(26_000);
    turn('hidden');
    vi.stubGlobal('window', new EventTarget());
    clock.shiftWall(-10_000);
    await refused(sent, storage);
  });

  it('recul vu au retour sur la page : remettre l’heure ne le lève pas', async () => {
    const { sent, storage } = await lost();
    clock.shiftWall(-10_000);
    turn('visible');
    clock.shiftWall(10_000);
    await refused(sent, storage);
  });

  it('fenêtre passée puis page cachée : reculer l’heure ensuite ne la rouvre pas', async () => {
    const { sent, storage } = await lost();
    clock.advance(40_000);
    turn('hidden');
    vi.stubGlobal('window', new EventTarget());
    clock.shiftWall(-30_000);
    await refused(sent, storage);
  });

  it('un autre onglet, ouvert pendant l’envoi perdu, voit l’heure reculer', async () => {
    let failing = true;
    const { sent } = api(() => (failing ? cut() : ok()));
    const storage = seeded();
    const first = page(storage);
    const second = page(storage);
    await first.failure();
    notified();
    failing = false;
    sent.length = 0;
    clock.advance(26_000);
    clock.shiftWall(-10_000);
    await expect(second.failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual([]);
  });

  /** Écran éteint : l'heure murale avance, l'horloge monotone du téléphone s'arrête. */
  function sleepFor(ms: number) {
    turn('hidden');
    clock.shiftWall(ms);
    turn('visible');
  }

  it('écran éteint quelques secondes puis rechargement : le jeton repart', async () => {
    const { sent, storage } = await lost();
    sleepFor(10_000);
    leave();
    await resumed(sent, storage);
  });

  it.each([
    ['la veille, puis l’heure reculée d’autant', 12_000, -10_000],
    ['l’heure avancée puis remise, que rien ne distingue d’une veille', 3_600_000, -3_600_000],
  ])('%s, puis rechargement : aucun renvoi', async (_name, ahead, back) => {
    const { sent, storage } = await lost();
    sleepFor(ahead);
    clock.advance(2_000);
    clock.shiftWall(back);
    leave();
    await refused(sent, storage);
  });

  it('page restée ouverte : la veille ne masque pas un recul', async () => {
    const { sent, first } = await lost();
    sleepFor(12_000);
    clock.advance(2_000);
    clock.shiftWall(-10_000);
    await expect(first.failure()).resolves.toMatchObject({ code: 'invalid_token' });
    expect(sent).toEqual([]);
  });

  it('de petits reculs ne s’additionnent pas d’une page à l’autre', async () => {
    const { sent, storage } = await lost();
    clock.advance(10_000);
    leave();
    for (let n = 0; n < 2; n++) {
      // La page précédente n'existe plus : ses écouteurs non plus.
      vi.stubGlobal('window', new EventTarget());
      clock.shiftWall(-1_900);
      if (n === 0) page(storage);
    }
    await refused(sent, storage);
  });

  it('heure stable : le jeton repart après rechargement, et rien ne reste ensuite', async () => {
    const add = vi.spyOn(window, 'addEventListener');
    const remove = vi.spyOn(window, 'removeEventListener');
    const timers = vi.spyOn(globalThis, 'setInterval');
    const { sent, storage } = await lost();
    clock.advance(16_000);
    leave();
    await resumed(sent, storage);
    expect(storage.getItem(SEEN)).toBeNull();
    // Envoi terminé : les deux pages n'écoutent plus le départ (la seconde l'a fait à sa réussite).
    leave();
    const listened = (spy: typeof add) => spy.mock.calls.filter(([type]) => type === 'pagehide');
    expect(listened(remove).length).toBeGreaterThanOrEqual(2);
    expect(timers).not.toHaveBeenCalled();
    expect(add).toHaveBeenCalled();
  });

  it('heure fausse mais stable : la reprise reste permise', async () => {
    clock.shiftWall(-3_600_000);
    const { sent, storage } = await lost();
    clock.advance(10_000);
    leave();
    await resumed(sent, storage);
  });

  it('heure corrigée d’un coup sans envoi en attente : personne n’est déconnecté', async () => {
    const { sent } = api((n) => ok(n));
    const storage = seeded();
    await page(storage).me();
    clock.shiftWall(-3_600_000);
    turn('visible');
    leave();
    const next = page(storage);
    await next.me();
    expect(sent).toEqual(['R0', 'R1']);
    expect(next.onSessionExpired).not.toHaveBeenCalled();
  });
});

describe('page qui n’a rien envoyé, puis veille ou heure avancée : session gardée (FE-049-a, B1)', () => {
  // Sans DOM dans ce fichier : la fenêtre ne sert qu'à ses événements.
  beforeEach(() => vi.stubGlobal('window', new EventTarget()));

  describe.each([
    ['second onglet déjà ouvert', true],
    ['page ouverte ou rechargée ensuite', false],
  ])('%s', (_name, openedBefore) => {
    it.each([
      ['3 s', 3_000],
      ['10 s', 10_000],
    ])('avance de %s de l’horloge murale seule : le jeton repart', async (_shift, shift) => {
      let failing = true;
      const { sent } = api(() => (failing ? cut() : ok()));
      const storage = seeded();
      const first = page(storage);
      const open = openedBefore ? page(storage) : null;
      await first.failure();
      window.dispatchEvent(Object.assign(new Event('storage'), { key: SENT }));
      const other = open ?? page(storage);
      // Veille (l'horloge monotone du téléphone s'arrête) ou heure remise à plus tard.
      clock.shiftWall(shift);
      failing = false;
      sent.length = 0;
      await other.me();
      expect(sent).toEqual(['R0']);
      expect(other.onSessionExpired).not.toHaveBeenCalled();
    });
  });
});

describe('Retry-After égal à l’attente automatique maximale (FE-049-a)', () => {
  it.each([0, 0.4, 0.5, 1.5])('premier échec en %s ms : deux renvois', async (ms) => {
    const { sent } = api(() => {
      clock.advance(ms);
      return status(503, { 'Retry-After': '3' })();
    });
    const { failure } = page();
    await failure();
    expect(sent).toHaveLength(3);
  });
});
