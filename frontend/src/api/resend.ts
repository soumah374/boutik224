/**
 * Règles du renvoi d'un refresh au sort inconnu (FE-014).
 *
 * Le serveur accepte le dernier refresh remplacé pendant un délai de grâce après la rotation
 * (BE-013-b, `REFRESH_REUSE_GRACE_SECONDS`, de 0 à 60 s) ; au-delà, il révoque l'appareil. Ce réglage
 * n'est pas communiqué au client, qui suppose la valeur par défaut, 60 s. La rotation n'a pas pu avoir
 * lieu avant le premier envoi : mesurer depuis celui-ci ne fait que raccourcir la fenêtre. Un renvoi
 * arrive au plus tard un délai maximal de requête après son départ, d'où :
 *
 *     dernier départ = 60 s - délai maximal d'une requête - marge
 *                    = 60 - 20 - 5 = 35 s après le premier envoi.
 *
 * Un renvoi parti à 34 s peut donc arriver jusqu'à 54 s : un serveur réglé sous 55 s (60 s avec la
 * marge), ou antérieur à BE-013-b, peut révoquer l'appareil. Abaisser le réglage exige de revoir
 * ces constantes.
 *
 * Les envois sont bornés par le temps, et non par un budget que des échecs rapides épuiseraient :
 * écarts d'au moins 1, 3 puis 8 s, et un dernier créneau à 34 s, soit sept envois au plus pour un
 * jeton (0, 1, 4, 12, 20, 28 et 34 s), tous onglets et rechargements confondus. Le quota du serveur
 * est de 60 envois par 15 min et par adresse IP.
 */
const SERVER_GRACE_MS = 60_000;
/** Écart d'horloge entre serveurs, minuteries, traitement. */
const SAFETY_MARGIN_MS = 5_000;
/** Au-delà de cet écart entre les deux horloges : heure réglée ou veille, donc doute. */
const CLOCK_TOLERANCE_MS = 2_000;

/** Écart minimal après le premier envoi, le deuxième, puis chacun des suivants. */
const SPACING_MS = [1_000, 3_000, 8_000];
/** Borne par jeton : une minuterie en avance d'une milliseconde ouvrirait sinon un huitième envoi. */
const MAX_SENDS = 7;
/** Le dernier créneau précède la fin de la fenêtre de cette durée. */
const LAST_SEND_MARGIN_MS = 1_000;

/** Renvois qu'une demande fait d'elle-même, sans attendre plus que cela pour chacun. */
export const AUTO_RESENDS = 2;
export const MAX_AUTO_WAIT_MS = 3_000;

export const resendWindowMs = (timeoutMs: number) =>
  Math.max(0, SERVER_GRACE_MS - timeoutMs - SAFETY_MARGIN_MS);

/**
 * Premier instant, compté depuis le premier envoi, où le jeton pourra repartir après son envoi
 * numéro `count` fait à `elapsed`. La fin de la fenêtre signifie : plus jamais.
 */
export function nextSendAt(count: number, elapsed: number, windowMs: number): number {
  const latest = windowMs - LAST_SEND_MARGIN_MS;
  if (count >= MAX_SENDS || elapsed >= latest) return windowMs;
  const spacing = SPACING_MS[Math.min(count, SPACING_MS.length) - 1] ?? 0;
  return Math.min(elapsed + spacing, latest);
}

/**
 * Temps écoulé depuis le premier envoi. Dans le doute : `null` si l'heure a avancé d'un coup (réglage
 * ou veille), `'setBack'` si elle a reculé.
 *
 * L'instant conservé est celui de l'horloge murale, seule à survivre à un rechargement. Tant que la
 * page vit, on la compare à `performance.now()`, insensible aux réglages : les deux doivent avancer
 * ensemble (à la différence de `verifyBlocks.ts`, où l'on retient la plus avancée sans rien refuser).
 *
 * D'une page à l'autre, `lastSeen` (dernier instant vu, noté par le client quand la page est cachée
 * ou s'en va) borne ce qu'une heure reculée pourrait cacher. Reste indétectable : un recul fait
 * application fermée, plus petit que le temps écoulé depuis `lastSeen`.
 */
export function createSendClock(): (first: number, lastSeen?: number) => number | 'setBack' | null {
  let anchor: { first: number; wall: number; monotonic: number; elapsed: number } | null = null;
  return (first, lastSeen = first) => {
    const wall = Date.now();
    const monotonic = performance.now();
    if (anchor?.first !== first) anchor = { first, wall, monotonic, elapsed: 0 };
    const before = anchor.wall - first;
    const wallDelta = wall - anchor.wall;
    const monotonicDelta = monotonic - anchor.monotonic;
    const drift = wallDelta - monotonicDelta;
    if (before < 0 || wall < lastSeen - CLOCK_TOLERANCE_MS || drift < -CLOCK_TOLERANCE_MS) {
      return 'setBack';
    }
    if (drift > CLOCK_TOLERANCE_MS) return null;
    // Jamais moins qu'à la lecture précédente : une horloge murale qui recule un peu allongerait
    // sinon l'attente du créneau déjà noté.
    anchor.elapsed = Math.max(
      anchor.elapsed,
      before + Math.max(wallDelta, monotonicDelta),
      lastSeen - first,
    );
    return anchor.elapsed;
  };
}
