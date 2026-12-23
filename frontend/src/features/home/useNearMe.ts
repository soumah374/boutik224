import { useEffect, useRef, useState } from 'react';
import type { Commune } from '../shop/referentialsApi';
import { nearestQuartier } from './nearest';

export type NearState =
  | { kind: 'idle' | 'locating' | 'denied' | 'failed' | 'unsupported' | 'far' }
  | { kind: 'found'; quartier: string };

/** Code `PERMISSION_DENIED` de l'API de géolocalisation. */
const DENIED = 1;

/** La position n'est demandée qu'à l'appel de `locate` ; elle n'est ni envoyée ni gardée. */
export function useNearMe(
  communes: Commune[],
  onFound: (commune: string, quartier: string) => void,
) {
  const [state, setState] = useState<NearState>({ kind: 'idle' });
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const locate = () => {
    if (!navigator.geolocation) return setState({ kind: 'unsupported' });
    setState({ kind: 'locating' });
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        // Page quittée entre-temps : ne pas modifier l'adresse d'un autre écran.
        if (!mounted.current) return;
        const best = nearestQuartier(communes, { lat: coords.latitude, lng: coords.longitude });
        if (!best) return setState({ kind: 'far' });
        onFound(best.commune, best.quartier);
        setState({ kind: 'found', quartier: best.quartier });
      },
      (error) => {
        if (mounted.current) setState({ kind: error.code === DENIED ? 'denied' : 'failed' });
      },
      { timeout: 10_000, maximumAge: 60_000 },
    );
  };

  return { state, locate };
}
