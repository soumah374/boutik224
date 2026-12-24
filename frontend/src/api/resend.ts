/**
 * Règles du renvoi d'un refresh au sort inconnu (FE-014).
 *
 * Le serveur accepte le dernier refresh remplacé pendant 60 s au plus après la rotation (BE-013-b,
 * réglage non communiqué au client) ; au-delà, il révoque l'appareil. La rotation n'a pas pu avoir
 * lieu avant le premier envoi : mesurer depuis celui-ci ne fait que raccourcir la fenêtre. Un renvoi
 * arrive au plus tard un délai maximal de requête après son départ, d'où :
 *
 *     dernier départ = 60 s - délai maximal d'une requête - marge
 *                    = 60 - 20 - 5 = 35 s après le premier envoi.
 */
const SERVER_GRACE_MS = 60_000;
/** Écart d'horloge entre serveurs, minuteries, traitement. */
const SAFETY_MARGIN_MS = 5_000;
/** Au-delà de cet écart entre les deux horloges : heure réglée ou veille, donc doute. */
const CLOCK_TOLERANCE_MS = 2_000;

/** Envois d'un même jeton, le premier compris, tous onglets et rechargements confondus. */
export const MAX_SENDS = 5;
/** Attentes avant les renvois automatiques d'une même demande. */
export const RESEND_DELAYS_MS = [1_000, 3_000];

export const resendWindowMs = (timeoutMs: number) =>
  Math.max(0, SERVER_GRACE_MS - timeoutMs - SAFETY_MARGIN_MS);

/**
 * Temps écoulé depuis le premier envoi, ou `null` dans le doute.
 *
 * L'instant conservé est celui de l'horloge murale, seule à survivre à un rechargement. Tant que la
 * page vit, on la compare à `performance.now()`, insensible aux réglages : les deux doivent avancer
 * ensemble (à la différence de `verifyBlocks.ts`, où l'on retient la plus avancée sans rien refuser).
 */
export function createSendClock(): (first: number) => number | null {
  let seen: { first: number; wall: number; monotonic: number } | null = null;
  return (first) => {
    const wall = Date.now();
    const monotonic = performance.now();
    if (seen?.first !== first) seen = { first, wall, monotonic };
    const before = seen.wall - first;
    const wallDelta = wall - seen.wall;
    const monotonicDelta = monotonic - seen.monotonic;
    if (before < 0 || Math.abs(wallDelta - monotonicDelta) > CLOCK_TOLERANCE_MS) return null;
    return before + Math.max(wallDelta, monotonicDelta);
  };
}
