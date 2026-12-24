// @vitest-environment node
import { createTokenStore, getOrCreateDeviceId } from './tokens';

class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  get length() {
    return this.data.size;
  }
  clear() {
    this.data.clear();
  }
  getItem(key: string) {
    return this.data.get(key) ?? null;
  }
  key(i: number) {
    return [...this.data.keys()][i] ?? null;
  }
  removeItem(key: string) {
    this.data.delete(key);
  }
  setItem(key: string, value: string) {
    this.data.set(key, value);
  }
}

describe('createTokenStore', () => {
  it("garde l'accès en mémoire seulement et persiste le refresh", () => {
    const storage = new MemoryStorage();
    const store = createTokenStore(storage);
    store.set({ access: 'A1', refresh: 'R1' });
    expect(store.getAccess()).toBe('A1');
    expect(store.getRefresh()).toBe('R1');
    expect(store.hasSession()).toBe(true);
    const stored = [...Array(storage.length).keys()].map((i) => storage.getItem(storage.key(i)!));
    // Le refresh, et le repère aléatoire de la session.
    expect(stored).toHaveLength(2);
    expect(stored).toContain('R1');
    expect(stored).not.toContain('A1');
  });

  it('restaure le refresh après rechargement, sans accès', () => {
    const storage = new MemoryStorage();
    createTokenStore(storage).set({ access: 'A1', refresh: 'R1' });
    const reloaded = createTokenStore(storage);
    expect(reloaded.getAccess()).toBeNull();
    expect(reloaded.getRefresh()).toBe('R1');
    expect(reloaded.hasSession()).toBe(true);
  });

  it('clear efface tout et prévient les abonnés', () => {
    const storage = new MemoryStorage();
    const store = createTokenStore(storage);
    const listener = vi.fn();
    store.subscribe(listener);
    store.set({ access: 'A1', refresh: 'R1' });
    store.clear();
    expect(store.hasSession()).toBe(false);
    expect(store.getAccess()).toBeNull();
    expect(storage.length).toBe(0);
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it('fonctionne sans stockage disponible (navigation privée)', () => {
    const broken = {
      getItem: () => {
        throw new Error('denied');
      },
      setItem: () => {
        throw new Error('denied');
      },
      removeItem: () => {
        throw new Error('denied');
      },
    } as unknown as Storage;
    const store = createTokenStore(broken);
    store.set({ access: 'A', refresh: 'R' });
    expect(store.getRefresh()).toBe('R');
  });
});

describe('getOrCreateDeviceId', () => {
  it('génère un UUID v4 une fois puis le réutilise', () => {
    const storage = new MemoryStorage();
    const first = getOrCreateDeviceId(storage);
    expect(first).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(getOrCreateDeviceId(storage)).toBe(first);
  });

  it('régénère un identifiant si la valeur stockée est corrompue', () => {
    const storage = new MemoryStorage();
    storage.setItem('boutik224.device_id', 'pas-un-uuid');
    expect(getOrCreateDeviceId(storage)).not.toBe('pas-un-uuid');
  });
});

describe('plusieurs onglets sur le même stockage', () => {
  const pair = (n: string) => ({ access: `A${n}`, refresh: `R${n}` });
  let notify: (event: { key: string | null }) => void = () => {};

  beforeEach(() => {
    vi.stubGlobal('window', {
      addEventListener: (_: string, listener: typeof notify) => (notify = listener),
      removeEventListener: () => undefined,
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  /** L'onglet observé, puis un second qui écrit dans le même stockage. */
  function tabs() {
    const storage = new MemoryStorage();
    const here = createTokenStore(storage);
    here.set(pair('1'));
    here.subscribe(() => undefined);
    const session = here.sessionId();
    return { storage, here, session, there: createTokenStore(storage) };
  }

  it('rafraîchissement ailleurs : même session, nouveau refresh repris', () => {
    const { here, there, session } = tabs();
    there.rotate(pair('2'));
    notify({ key: 'boutik224.refresh' });
    expect(here.getRefresh()).toBe('R2');
    expect(here.getAccess()).toBe('A1');
    expect(here.sessionId()).toBe(session);
  });

  it('connexion ailleurs : nouvelle session, l’ancien accès est oublié', () => {
    const { here, there, session } = tabs();
    there.set(pair('2'));
    notify({ key: 'boutik224.session' });
    expect(here.getRefresh()).toBe('R2');
    expect(here.getAccess()).toBeNull();
    expect(here.sessionId()).not.toBe(session);
  });

  it('déconnexion ailleurs : plus de session', () => {
    const { here, there, session } = tabs();
    there.clear();
    notify({ key: null });
    expect(here.hasSession()).toBe(false);
    expect(here.getAccess()).toBeNull();
    expect(here.sessionId()).not.toBe(session);
  });

  it('avant d’être prévenu, un onglet en retard n’écrase ni ne ferme la session de l’autre', () => {
    for (const late of ['rotate', 'clear'] as const) {
      const { storage, here, there } = tabs();
      there.set(pair('2'));
      if (late === 'rotate') here.rotate(pair('1bis'));
      else here.clear();
      expect(storage.getItem('boutik224.refresh')).toBe('R2');
      expect(here.getRefresh()).toBe('R2');
      expect(here.getAccess()).toBeNull();
    }
  });

  /**
   * Comme un navigateur : l'autre onglet voit les écritures une à une, chacune suivie de son
   * événement, sans les suivantes.
   */
  function replay(write: (there: ReturnType<typeof createTokenStore>) => void) {
    const { storage, here, there, session } = tabs();
    const seen = new MemoryStorage();
    for (let i = 0; i < storage.length; i++)
      seen.setItem(storage.key(i)!, storage.getItem(storage.key(i)!)!);
    const writes: [string, string | null][] = [];
    const set = storage.setItem.bind(storage);
    const remove = storage.removeItem.bind(storage);
    storage.setItem = (key, value) => (writes.push([key, value]), set(key, value));
    storage.removeItem = (key) => (writes.push([key, null]), remove(key));
    write(there);
    storage.setItem = set;
    storage.removeItem = remove;
    // L'onglet observé ne lit que ce qui lui est déjà parvenu.
    storage.getItem = (key) => seen.getItem(key);
    const states: string[] = [];
    for (const [key, value] of writes) {
      if (value === null) seen.removeItem(key);
      else seen.setItem(key, value);
      notify({ key });
      const changed = here.sessionId() !== session;
      const sent = here.getSent() !== null;
      states.push(`${changed ? 'nouvelle' : 'même'} ${here.getRefresh()} ${sent}`);
    }
    return states;
  }

  it('connexion ailleurs, écriture par écriture : jamais l’ancien refresh sous la nouvelle session', () => {
    const states = replay((there) => {
      there.setSent({ first: 1, count: 1, notBefore: 0 });
      there.set(pair('2'));
    });
    expect(states.filter((state) => state.startsWith('nouvelle R1'))).toEqual([]);
    expect(states.at(-1)).toBe('nouvelle R2 false');
  });

  it('rafraîchissement ailleurs, écriture par écriture : le nouveau refresh n’est pas dit envoyé', () => {
    const states = replay((there) => {
      there.setSent({ first: 1, count: 1, notBefore: 0 });
      there.rotate(pair('2'));
    });
    expect(states.at(-1)).toBe('même R2 false');
    expect(states.filter((state) => state.endsWith('R2 true'))).toEqual([]);
  });

  it('le repère de session n’est pas une donnée du compte', () => {
    const { storage } = tabs();
    expect(storage.getItem('boutik224.session')).toMatch(/^[0-9a-f-]{36}$/);
  });
});
