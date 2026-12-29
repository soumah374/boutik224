import { useEffect, useReducer } from 'react';

/** Redessine chaque seconde tant qu'un compte à rebours court, et au retour sur l'onglet. */
export function useCountdownTick(active: boolean): void {
  const [, tick] = useReducer((count: number) => count + 1, 0);
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(tick, 1000);
    document.addEventListener('visibilitychange', tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', tick);
    };
  }, [active]);
}
