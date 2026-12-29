/**
 * Identifiant de la dernière demande de SMS (BE-012-b) : sans lui, le code reçu ne sert à rien.
 *
 * Il est gardé en mémoire et, pour survivre à un rechargement pendant la lecture du SMS, dans le
 * `sessionStorage` de l'onglet avec sa seule échéance. Ce n'est pas une donnée personnelle et il
 * est inutile sans le code. Le numéro reste en mémoire seulement : après un rechargement, la
 * personne le ressaisit.
 */
import { samePhone } from './phoneKey';

const KEY = 'boutik224.sms_challenge';
/** Durée de validité d'un code côté serveur ; on ne garde jamais l'identifiant plus longtemps. */
const MAX_SECONDS = 300;

export interface SmsChallenge {
  id: string;
  /** Numéro de la demande ; inconnu après un rechargement. */
  phone?: string;
}

export interface SmsChallenges {
  /** La dernière demande, même échue : le serveur reste seul juge à la vérification. */
  latest(): SmsChallenge | undefined;
  /** La dernière demande tant que son code peut encore servir. */
  pending(): SmsChallenge | undefined;
  /** Réserve le rang d'une demande, à donner à `save` : la réponse la plus récente l'emporte. */
  begin(): number;
  save(rank: number, phone: string, id: string, expiresIn: number): void;
  /** La personne passe à ce numéro : la demande faite pour un autre ne la concerne plus. */
  keepOnly(phone: string): void;
  clear(): void;
  subscribe(listener: () => void): () => void;
}

interface Entry {
  challenge: SmsChallenge;
  until: number;
  rank: number;
}

/** Le stockage peut être refusé (navigation privée, réglages) : on s'en passe alors. */
function attempt<T>(action: () => T): T | undefined {
  try {
    return action();
  } catch {
    return undefined;
  }
}

function restore(storage: Storage | undefined): Entry | undefined {
  const raw = attempt(() => storage?.getItem(KEY));
  if (!raw) return undefined;
  const stored = attempt(() => JSON.parse(raw) as { id?: unknown; until?: unknown });
  const { id, until } = stored ?? {};
  const left = typeof until === 'number' ? until - Date.now() : 0;
  // Une échéance trop lointaine vient d'une horloge reculée ou d'un contenu modifié.
  if (typeof id !== 'string' || !id || left <= 0 || left > MAX_SECONDS * 1000) {
    attempt(() => storage?.removeItem(KEY));
    return undefined;
  }
  return { challenge: { id }, until: until as number, rank: 0 };
}

export function createSmsChallenges(storage: Storage | undefined): SmsChallenges {
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((listener) => listener());
  let entry: Entry | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let ranks = 0;
  /** Les réponses aux demandes antérieures à ce rang arrivent trop tard. */
  let floor = 0;
  let expired = false;

  const erase = () => {
    clearTimeout(timer);
    attempt(() => storage?.removeItem(KEY));
  };
  const keep = (next: Entry) => {
    erase();
    entry = next;
    expired = false;
    attempt(() =>
      storage?.setItem(KEY, JSON.stringify({ id: next.challenge.id, until: next.until })),
    );
    timer = setTimeout(() => {
      expired = true;
      erase();
      notify();
    }, next.until - Date.now());
  };

  const restored = restore(storage);
  if (restored) keep(restored);

  const clear = () => {
    floor = ranks;
    if (!entry) return;
    erase();
    entry = undefined;
    notify();
  };

  return {
    latest: () => entry?.challenge,
    // La veille suspend les minuteurs : l'échéance est aussi relue à chaque demande.
    pending: () => (entry && !expired && entry.until > Date.now() ? entry.challenge : undefined),
    begin: () => ++ranks,
    save(rank, phone, id, expiresIn) {
      if (rank <= floor || (entry && rank < entry.rank)) return;
      const seconds = Math.min(expiresIn > 0 ? expiresIn : MAX_SECONDS, MAX_SECONDS);
      const until = Date.now() + seconds * 1000;
      keep({ challenge: { id, phone }, until, rank });
      notify();
    },
    keepOnly(phone) {
      const known = entry?.challenge.phone;
      // Numéro inconnu (page rechargée) : ce peut être une faute de frappe, on garde.
      if (!known || samePhone(known, phone)) return;
      erase();
      entry = undefined;
      notify();
    },
    clear,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
