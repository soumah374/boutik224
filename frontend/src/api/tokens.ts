/**
 * Jetons de session. L'accès reste en mémoire ; le refresh est conservé dans le stockage du
 * navigateur pour survivre à un rechargement. Aucune autre donnée n'y est écrite.
 */
const REFRESH_KEY = 'boutik224.refresh';
/** Présent tant que le refresh conservé a été envoyé sans que son remplaçant soit reçu. */
const SENT_KEY = 'boutik224.refresh_sent';
const DEVICE_KEY = 'boutik224.device_id';
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export interface TokenPairValue {
  access: string;
  refresh: string;
}

export interface TokenStore {
  getAccess(): string | null;
  getRefresh(): string | null;
  /** Nouvelle session (connexion). */
  set(tokens: TokenPairValue): void;
  /** Nouveaux jetons de la même session (rafraîchissement). */
  rotate(tokens: TokenPairValue): void;
  /** Change à chaque connexion ou déconnexion, pas lors d'un rafraîchissement. */
  sessionId(): number;
  /** Vrai si le refresh courant est déjà parti : le serveur a pu le consommer. */
  isRefreshSent(): boolean;
  setRefreshSent(sent: boolean): void;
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
  let session = 0;
  // Conservé avec le jeton : un rechargement pendant l'envoi ne doit pas le faire repartir.
  let sent = storage ? safely(() => storage.getItem(SENT_KEY)) !== null : false;
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((l) => l());

  function setRefreshSent(value: boolean) {
    sent = value;
    if (storage) {
      safely(() => (value ? storage.setItem(SENT_KEY, '1') : storage.removeItem(SENT_KEY)));
    }
  }

  /**
   * Faux si le nouveau refresh n'a pas pu être écrit : l'ancien, consommé, est alors retiré et le
   * marqueur d'envoi reste, pour qu'un rechargement ne le fasse pas repartir.
   */
  function persist(value: string): boolean {
    if (!storage) return true;
    const written = safely(() => {
      storage.setItem(REFRESH_KEY, value);
      return true;
    });
    if (!written) safely(() => storage.removeItem(REFRESH_KEY));
    return written === true;
  }

  function rotate(tokens: TokenPairValue) {
    access = tokens.access;
    refresh = tokens.refresh;
    if (persist(tokens.refresh)) setRefreshSent(false);
    else sent = false;
    notify();
  }

  return {
    getAccess: () => access,
    getRefresh: () => refresh,
    rotate,
    set(tokens) {
      session += 1;
      rotate(tokens);
    },
    clear() {
      session += 1;
      access = null;
      refresh = null;
      if (storage) safely(() => storage.removeItem(REFRESH_KEY));
      setRefreshSent(false);
      notify();
    },
    sessionId: () => session,
    isRefreshSent: () => sent,
    setRefreshSent,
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
