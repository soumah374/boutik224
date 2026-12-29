/**
 * La seule porte vers un SMS, commune à tous les écrans : une demande à la fois pour un numéro, et
 * 45 s entre deux, comptées depuis le départ de la dernière. La place se prend de façon synchrone :
 * un second toucher, même avant que l'écran se redessine, est refusé.
 *
 * Seule l'heure de départ va dans le `sessionStorage`, jamais le numéro : après un rechargement,
 * le délai restant vaut pour tout numéro.
 */
import { countdown } from './countdown';
import { phoneKey } from './phoneKey';

const KEY = 'boutik224.sms_sent';
const DELAY_MS = 45_000;
/** Après un échec net, seul le double toucher reste à couvrir. */
const AFTER_FAILURE_MS = 2_000;
/** Au-delà, on borne un délai imposé : le serveur, resté seul juge, répondra de nouveau 429. */
const MAX_IMPOSED_MS = 3_600_000;

/**
 * `failed` : aucun SMS n'est parti, on peut corriger et recommencer. `limited` : quota atteint.
 * `unknown` : un SMS a pu partir, ou le quota être décompté.
 */
export type SendOutcome = 'sent' | 'failed' | 'limited' | 'unknown';

export interface SmsTicket {
  /** Heure de départ de la demande. */
  at: number;
  /** `retryAfter` : secondes imposées par le serveur, pour `limited`. */
  settle(outcome: SendOutcome, retryAfter?: number): void;
}

export interface SmsGuard {
  /** Prend la place pour ce numéro ; rien si une demande est en route ou trop récente. */
  take(phone: string): SmsTicket | undefined;
  /** Une demande pour ce numéro attend sa réponse. */
  busy(phone: string): boolean;
  /** Millisecondes avant de pouvoir demander un SMS à ce numéro. */
  waitMs(phone: string): number;
  clear(): void;
  /** Change à chaque évolution, pour `useSyncExternalStore`. */
  version(): number;
  subscribe(listener: () => void): () => void;
}

interface Sent {
  at: number;
  left: () => number;
  busy: boolean;
}

function attempt<T>(action: () => T): T | undefined {
  try {
    return action();
  } catch {
    return undefined;
  }
}

function restore(storage: Storage | undefined): (() => number) | undefined {
  const at = Number(attempt(() => storage?.getItem(KEY)) ?? NaN);
  const left = at + DELAY_MS - Date.now();
  // Une heure à venir vient d'une horloge reculée ou d'un contenu modifié : on l'ignore.
  return left > 0 && left <= DELAY_MS ? countdown(left) : undefined;
}

export function createSmsGuard(storage: Storage | undefined): SmsGuard {
  const numbers = new Map<string, Sent>();
  const listeners = new Set<() => void>();
  let restored = restore(storage);
  let version = 0;

  const notify = () => {
    version++;
    listeners.forEach((listener) => listener());
  };
  const persist = () => {
    const kept = [...numbers.values()].filter(
      (sent) => sent.busy || sent.left() > AFTER_FAILURE_MS,
    );
    attempt(() =>
      kept.length
        ? storage?.setItem(KEY, String(Math.max(...kept.map((sent) => sent.at))))
        : storage?.removeItem(KEY),
    );
  };
  const waitMs = (phone: string) =>
    Math.max(numbers.get(phoneKey(phone))?.left() ?? 0, restored?.() ?? 0);
  const busy = (phone: string) => numbers.get(phoneKey(phone))?.busy ?? false;

  return {
    waitMs,
    busy,
    take(phone) {
      if (busy(phone) || waitMs(phone) > 0) return undefined;
      const sent: Sent = { at: Date.now(), left: countdown(DELAY_MS), busy: true };
      numbers.set(phoneKey(phone), sent);
      persist();
      notify();
      return {
        at: sent.at,
        settle(outcome, retryAfter) {
          sent.busy = false;
          if (outcome === 'failed') {
            sent.left = countdown(Math.max(0, AFTER_FAILURE_MS - (Date.now() - sent.at)));
          }
          if (outcome === 'limited' && retryAfter) {
            sent.left = countdown(Math.min(retryAfter * 1000, MAX_IMPOSED_MS));
          }
          // Connexion ouverte entre-temps : cette demande ne compte plus.
          if (numbers.get(phoneKey(phone)) !== sent) return;
          persist();
          notify();
        },
      };
    },
    clear() {
      numbers.clear();
      restored = undefined;
      persist();
      notify();
    },
    version: () => version,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
