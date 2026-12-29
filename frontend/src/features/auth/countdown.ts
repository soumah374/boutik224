/**
 * Compte à rebours sur deux horloges, en retenant à chaque lecture celle qui a le plus avancé :
 * `performance.now()` ignore les réglages de l'heure, `Date.now()` compte la veille de l'appareil.
 * Une horloge reculée n'ajoute donc rien ; une horloge avancée finit plus tôt, sans gravité.
 */
export function countdown(durationMs: number): () => number {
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
