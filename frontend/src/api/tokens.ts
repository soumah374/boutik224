/**
 * Jetons de session. L'accès reste en mémoire ; le refresh est conservé dans le stockage du
 * navigateur pour survivre à un rechargement. Aucune donnée du compte n'y est écrite.
 * Les onglets partagent ce stockage : chacun suit la session que les autres y écrivent.
 */
const REFRESH_KEY = 'boutik224.refresh';
/**
 * Présent tant que le refresh conservé a été envoyé sans que son remplaçant soit reçu :
 * `<instant du premier envoi>:<nombre d'envois>:<prochain envoi permis, en ms après le premier>:
 * <fin du jeton>`. La fin du jeton (déjà conservé
 * à côté) évite qu'un onglet qui lit entre deux écritures attribue les envois de l'ancien au
 * nouveau. Toute autre forme interdit le renvoi.
 */
export const SENT_KEY = 'boutik224.refresh_sent';
/**
 * Dernier instant où un envoi en attente a été vu :
 * `<premier envoi>:<instant>`, ou `<premier envoi>:?` une fois le doute constaté. Clé à part, liée à un
 * envoi par son premier instant : on l'écrit sans toucher au marqueur, donc sans l'écraser ni le
 * reporter sur un autre jeton.
 */
export const SEEN_KEY = 'boutik224.refresh_seen';
const DEVICE_KEY = 'boutik224.device_id';
/** Repère aléatoire de la connexion : change quand on se connecte, pas au rafraîchissement. */
const SESSION_KEY = 'boutik224.session';
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export interface TokenPairValue {
  access: string;
  refresh: string;
}

/** `unknown` : parti, sans que l'on sache quand (ancienne version, doute sur l'horloge). */
export type SentRefresh =
  { first: number; count: number; notBefore: number; seen?: number } | 'unknown';

const tail = (refresh: string | null) => (refresh ?? '').slice(-12);

/** `null` : les envois notés sont ceux d'un autre jeton. */
function parseSent(value: string, refresh: string | null): SentRefresh | null {
  const match = /^(\d+):(\d+):(\d+):(.+)$/.exec(value);
  if (!match) return 'unknown';
  const [, first, count, notBefore, end] = match;
  if (end !== tail(refresh)) return null;
  return { first: Number(first), count: Number(count), notBefore: Number(notBefore) };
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
  /** Envois du refresh courant : non nul, le serveur a pu le consommer. */
  getSent(): SentRefresh | null;
  setSent(sent: SentRefresh | null): void;
  /** Dernier instant vu de l'envoi parti à `first` ; `null` : doute, définitif. */
  markSeen(first: number, instant: number | null): void;
  /** Reprend ce qu'un autre onglet a écrit, sans attendre d'en être prévenu. */
  sync(): void;
  /** Repère aléatoire de la connexion, commun aux onglets. */
  sessionMarker(): string | null;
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
  /** Copie des envois du jeton courant, si le stockage ne les garde pas. */
  let sent: SentRefresh | null = null;
  /** Faux si le refresh courant n'a pas pu être écrit : aucun autre onglet ne le connaît. */
  let saved = true;
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((l) => l());

  /** Lu dans le stockage à chaque fois : un autre onglet a pu envoyer ce jeton. */
  function getSent(): SentRefresh | null {
    const stored = saved ? peek(SENT_KEY) : null;
    const value = typeof stored === 'string' ? parseSent(stored, refresh) : sent;
    if (!value || value === 'unknown') return value;
    const mark = saved ? peek(SEEN_KEY) : null;
    const [first, instant] = typeof mark === 'string' ? mark.split(':') : [];
    if (Number(first) !== value.first) return value;
    return instant === '?' ? 'unknown' : { ...value, seen: Number(instant) };
  }

  function markSeen(first: number, instant: number | null) {
    if (!storage || !saved) {
      if (instant === null) sent = 'unknown';
      return;
    }
    safely(() => storage.setItem(SEEN_KEY, `${first}:${instant ?? '?'}`));
  }

  function setSent(value: SentRefresh | null) {
    sent = value;
    // Le marqueur conservé est celui du jeton conservé : on n'y touche pas pour un autre.
    if (!storage || !saved) return;
    const text =
      value &&
      (value === 'unknown'
        ? '1'
        : `${value.first}:${value.count}:${value.notBefore}:${tail(refresh)}`);
    safely(() => (text ? storage.setItem(SENT_KEY, text) : storage.removeItem(SENT_KEY)));
    if (!value || value === 'unknown') safely(() => storage.removeItem(SEEN_KEY));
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
    // Sans écriture possible, un stockage vide ne dit rien d'une déconnexion.
    const signedOut = saved && stored === null && theirs === null && refresh !== null;
    const switched = theirs !== marker || signedOut;
    if (switched) {
      // Autre connexion, ou déconnexion : l'accès en mémoire n'est plus le bon.
      session += 1;
      marker = theirs;
      access = null;
    } else if (stored === null || stored === refresh) return;
    refresh = stored;
    // Jeton écrit par un autre onglet : ses envois sont dans le stockage.
    sent = null;
    saved = true;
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
    saved = persist(tokens.refresh);
    setSent(null);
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
      saved = true;
      setSent(null);
      mark(null);
      notify();
    },
    sessionId: () => session,
    getSent,
    setSent,
    markSeen,
    sync,
    sessionMarker: () => marker,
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
