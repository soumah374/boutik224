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
    expect([...Array(storage.length).keys()].map((i) => storage.getItem(storage.key(i)!))).toEqual([
      'R1',
    ]);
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
