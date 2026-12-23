/**
 * Jetons de session. L'accès reste en mémoire ; le refresh est conservé dans le stockage du
 * navigateur pour survivre à un rechargement. Aucune donnée du compte n'y est écrite.
 * Les onglets partagent ce stockage : chacun suit la session que les autres y écrivent.
 */
const REFRESH_KEY = 'boutik224.refresh';
/** Présent tant que le refresh conservé a été envoyé sans que son remplaçant soit reçu. */
const SENT_KEY = 'boutik224.refresh_sent';
const DEVICE_KEY = 'boutik224.device_id';
/** Repère aléatoire de la connexion : change quand on se connecte, pas au rafraîchissement. */
const SESSION_KEY = 'boutik224.session';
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
  /** Change à chaque connexion ou déconnexion (ici ou dans un autre onglet), pas au rafraîchissement. */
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
  /** `undefined` : stockage illisible, on ne peut rien en conclure. */
  const peek = (key: string) => {
    try {
      return storage?.getItem(key);
    } catch {
      return undefined;
    }
  };
  let marker = peek(SESSION_KEY) ?? null;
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

  /** Reprend ce qu'un autre onglet a écrit. */
  function sync() {
    const stored = peek(REFRESH_KEY);
    const theirs = peek(SESSION_KEY);
    if (stored === undefined || theirs === undefined) return;
    const signedOut = stored === null && theirs === null && refresh !== null;
    const switched = theirs !== marker || signedOut;
    if (switched) {
      // Autre connexion, ou déconnexion : l'accès en mémoire n'est plus le bon.
      session += 1;
      marker = theirs;
      access = null;
    } else if (stored === null || stored === refresh) return;
    refresh = stored;
    // Un jeton écrit par un autre onglet vient d'arriver : il n'a pas encore servi.
    sent = false;
    notify();
  }

  /** La session a changé ailleurs sans que cet onglet en soit encore prévenu. */
  function outdated(): boolean {
    const theirs = peek(SESSION_KEY);
    return theirs !== undefined && theirs !== marker;
  }

  const onStorage = ({ key }: StorageEvent) => {
    if (key === null || key === REFRESH_KEY || key === SESSION_KEY) sync();
  };

  function mark(value: string | null) {
    if (storage) {
      safely(() =>
        value === null ? storage.removeItem(SESSION_KEY) : storage.setItem(SESSION_KEY, value),
      );
    }
    // Ce qui est réellement écrit, pour ne pas se croire dépassé si l'écriture échoue.
    marker = peek(SESSION_KEY) ?? null;
  }

  /** `login` : repère d'une nouvelle connexion, écrit en dernier pour qu'un autre onglet, prévenu
   * écriture par écriture, ne lise jamais l'ancien refresh sous le nouveau repère. */
  function apply(tokens: TokenPairValue, login?: string) {
    access = tokens.access;
    refresh = tokens.refresh;
    if (persist(tokens.refresh)) setRefreshSent(false);
    else sent = false;
    if (login !== undefined) mark(login);
    notify();
  }

  return {
    getAccess: () => access,
    getRefresh: () => refresh,
    rotate(tokens) {
      // Ne rien écrire par-dessus la session d'un autre onglet.
      if (outdated()) sync();
      else apply(tokens);
    },
    set(tokens) {
      session += 1;
      apply(tokens, crypto.randomUUID());
    },
    clear() {
      if (outdated()) return sync();
      session += 1;
      access = null;
      refresh = null;
      if (storage) safely(() => storage.removeItem(REFRESH_KEY));
      setRefreshSent(false);
      mark(null);
      notify();
    },
    sessionId: () => session,
    isRefreshSent: () => sent,
    setRefreshSent,
    hasSession: () => refresh !== null,
    subscribe(listener) {
      if (listeners.size === 0) globalThis.window?.addEventListener('storage', onStorage);
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
        if (listeners.size === 0) globalThis.window?.removeEventListener('storage', onStorage);
      };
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
