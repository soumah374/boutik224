/**
 * Blocages 429 de la vérification du code, par numéro et par sorte de code (le serveur les compte
 * à part). En mémoire seulement (un numéro est une
 * donnée personnelle) : ils survivent à la navigation, pas au rechargement de la page. Le serveur
 * reste seul juge ; ici, on évite d'inviter à des essais ou à des SMS voués à l'échec.
 */
import { useEffect, useReducer, useSyncExternalStore } from 'react';
import { phoneKey } from './phoneKey';

/** Code reçu par SMS, ou donné par l'équipe. */
export type CodePath = 'sms' | 'team';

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
  get(phone: string, path: CodePath): VerifyBlock | undefined;
  block(phone: string, path: CodePath, retryAfter: number | undefined): void;
  allowTeamCode(phone: string): void;
  /** Sans `path`, lève les blocages des deux sortes de code. */
  clear(phone: string, path?: CodePath): void;
  clearExpired(phone: string, path: CodePath): void;
  subscribe(listener: () => void): () => void;
}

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
  const key = (phone: string, path: CodePath) => `${path}:${phoneKey(phone)}`;
  const set = (phone: string, path: CodePath, block: VerifyBlock) => {
    blocks.set(key(phone, path), block);
    notify();
  };
  const clear = (phone: string, path?: CodePath) => {
    const paths: CodePath[] = path ? [path] : ['sms', 'team'];
    const removed = paths.filter((item) => blocks.delete(key(phone, item)));
    if (removed.length) notify();
  };
  const get = (phone: string, path: CodePath) => blocks.get(key(phone, path));

  return {
    get,
    clear,
    block(phone, path, retryAfter) {
      const delayKnown = retryAfter !== undefined && retryAfter > 0;
      const seconds = delayKnown ? Math.min(retryAfter, MAX_DELAY_SECONDS) : UNKNOWN_DELAY_SECONDS;
      set(phone, path, {
        remainingMs: countdown(seconds * 1000),
        delayKnown,
        teamCode: false,
        teamCodeRefused: get(phone, path)?.teamCode ?? false,
      });
    },
    allowTeamCode(phone) {
      const block = get(phone, 'team');
      if (block) set(phone, 'team', { ...block, teamCode: true });
    },
    clearExpired(phone, path) {
      const block = get(phone, path);
      if (block && block.remainingMs() <= 0) clear(phone, path);
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

/** Blocage d'un numéro et secondes restantes, tenus à jour jusqu'à l'échéance. */
export function useVerifyBlock(blocks: VerifyBlocks, phone: string, path: CodePath) {
  const block = useSyncExternalStore(blocks.subscribe, () => blocks.get(phone, path));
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
