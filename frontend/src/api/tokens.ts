/**
 * Jetons de session. L'accès reste en mémoire ; le refresh est conservé dans le stockage du
 * navigateur pour survivre à un rechargement. Aucune autre donnée n'y est écrite.
 */
const REFRESH_KEY = 'boutik224.refresh';
const DEVICE_KEY = 'boutik224.device_id';
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export interface TokenPairValue {
  access: string;
  refresh: string;
}

export interface TokenStore {
  getAccess(): string | null;
  getRefresh(): string | null;
  set(tokens: TokenPairValue): void;
  clear(): void;
  hasSession(): boolean;
  subscribe(listener: () => void): () => void;
}

function defaultStorage(): Storage | undefined {
  try {
    return globalThis.localStorage;
  } catch {
    return undefined;
  }
}

function safely<T>(fn: () => T): T | null {
  try {
    return fn();
  } catch {
    return null;
  }
}

export function createTokenStore(storage: Storage | undefined = defaultStorage()): TokenStore {
  let access: string | null = null;
  let refresh: string | null = storage ? safely(() => storage.getItem(REFRESH_KEY)) : null;
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((l) => l());

  return {
    getAccess: () => access,
    getRefresh: () => refresh,
    set(tokens) {
      access = tokens.access;
      refresh = tokens.refresh;
      if (storage) safely(() => storage.setItem(REFRESH_KEY, tokens.refresh));
      notify();
    },
    clear() {
      access = null;
      refresh = null;
      if (storage) safely(() => storage.removeItem(REFRESH_KEY));
      notify();
    },
    hasSession: () => refresh !== null,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

/** Identifiant d'installation (UUID v4), créé une fois et conservé (`device_id` de l'API). */
export function getOrCreateDeviceId(storage: Storage | undefined = defaultStorage()): string {
  const existing = storage ? safely(() => storage.getItem(DEVICE_KEY)) : null;
  if (existing && UUID_V4.test(existing)) return existing;
  const id = crypto.randomUUID();
  if (storage) safely(() => storage.setItem(DEVICE_KEY, id));
  return id;
}
