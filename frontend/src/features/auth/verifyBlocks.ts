/**
 * Blocages 429 de la vérification du code, par numéro. En mémoire seulement (un numéro est une
 * donnée personnelle) : ils survivent à la navigation, pas au rechargement de la page. Le serveur
 * reste seul juge ; ici, on évite d'inviter à des essais ou à des SMS voués à l'échec.
 */
import { useEffect, useReducer, useSyncExternalStore } from 'react';

/** Sans `Retry-After` exploitable : attente courte, pour ne pas enfermer la personne. */
const UNKNOWN_DELAY_SECONDS = 60;
/** Au-delà, on borne : le serveur, resté seul juge, répondra de nouveau 429. */
const MAX_DELAY_SECONDS = 3600;

export interface VerifyBlock {
  /** Millisecondes restantes, jamais plus que le délai imposé. */
  remainingMs: () => number;
  delayKnown: boolean;
  /** La personne a un code de l'équipe, qui lève le blocage côté serveur : saisie rouverte. */
  teamCode: boolean;
  /** Un essai avec le code de l'équipe vient d'être refusé sans que le code soit lu. */
  teamCodeRefused: boolean;
}

export interface VerifyBlocks {
  get(phone: string): VerifyBlock | undefined;
  block(phone: string, retryAfter: number | undefined): void;
  allowTeamCode(phone: string): void;
  clear(phone: string): void;
  clearExpired(phone: string): void;
  subscribe(listener: () => void): () => void;
}

/** Les 9 derniers chiffres : « 622 12 34 56 » et « +224622123456 » sont le même numéro. */
const phoneKey = (phone: string) => phone.replace(/\D/g, '').slice(-9);

/**
 * Compte à rebours sur deux horloges, en retenant à chaque lecture celle qui a le plus avancé :
 * `performance.now()` ignore les réglages de l'heure, `Date.now()` compte la veille de l'appareil.
 * Une horloge reculée n'ajoute donc rien ; une horloge avancée finit plus tôt, sans gravité.
 */
function countdown(durationMs: number): () => number {
  let elapsed = 0;
  let wall = Date.now();
  let monotonic = performance.now();
  return () => {
    const nextWall = Date.now();
    const nextMonotonic = performance.now();
    elapsed += Math.max(0, nextWall - wall, nextMonotonic - monotonic);
    wall = nextWall;
    monotonic = nextMonotonic;
    return Math.max(0, durationMs - elapsed);
  };
}

export function createVerifyBlocks(): VerifyBlocks {
  const blocks = new Map<string, VerifyBlock>();
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((listener) => listener());
  const set = (phone: string, block: VerifyBlock) => {
    blocks.set(phoneKey(phone), block);
    notify();
  };
  const clear = (phone: string) => {
    if (blocks.delete(phoneKey(phone))) notify();
  };
  const get = (phone: string) => blocks.get(phoneKey(phone));

  return {
    get,
    clear,
    block(phone, retryAfter) {
      const delayKnown = retryAfter !== undefined && retryAfter > 0;
      const seconds = delayKnown ? Math.min(retryAfter, MAX_DELAY_SECONDS) : UNKNOWN_DELAY_SECONDS;
      set(phone, {
        remainingMs: countdown(seconds * 1000),
        delayKnown,
        teamCode: false,
        teamCodeRefused: get(phone)?.teamCode ?? false,
      });
    },
    allowTeamCode(phone) {
      const block = get(phone);
      if (block) set(phone, { ...block, teamCode: true });
    },
    clearExpired(phone) {
      const block = get(phone);
      if (block && block.remainingMs() <= 0) clear(phone);
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

/** Blocage d'un numéro et secondes restantes, tenus à jour jusqu'à l'échéance. */
export function useVerifyBlock(blocks: VerifyBlocks, phone: string) {
  const block = useSyncExternalStore(blocks.subscribe, () => blocks.get(phone));
  const [, tick] = useReducer((count: number) => count + 1, 0);
  const remaining = block ? Math.ceil(block.remainingMs() / 1000) : 0;
  const active = remaining > 0;

  useEffect(() => {
    if (!active) return;
    const timer = setInterval(tick, 1000);
    document.addEventListener('visibilitychange', tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', tick);
    };
  }, [active]);

  return { block, remaining, active };
}
