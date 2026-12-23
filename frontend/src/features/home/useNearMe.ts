import { useEffect, useRef, useState } from 'react';
import type { Commune } from '../shop/referentialsApi';
import { nearestQuartier } from './nearest';

export type NearState =
  | { kind: 'idle' | 'locating' | 'denied' | 'failed' | 'unsupported' | 'far' | 'imprecise' }
  | { kind: 'found'; quartier: string };

/** Au-delà (antenne-relais), la position ne permet pas de distinguer deux quartiers voisins. */
const MAX_ACCURACY_M = 2000;

/** Code `PERMISSION_DENIED` de l'API de géolocalisation. */
const DENIED = 1;

/** La position n'est demandée qu'à l'appel de `locate` ; elle n'est ni envoyée ni gardée. */
export function useNearMe(
  communes: Commune[],
  onFound: (commune: string, quartier: string) => void,
) {
  const [state, setState] = useState<NearState>({ kind: 'idle' });
  const mounted = useRef(true);
  /** Seule la réponse de la demande en cours compte. */
  const request = useRef(0);
  // La réponse arrive plus tard : elle s'applique à l'adresse et aux listes du moment, pas à
  // celles de l'appui.
  const latest = useRef({ communes, onFound });
  useEffect(() => {
    latest.current = { communes, onFound };
  });
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  /** Un choix fait à la main l'emporte sur une position encore attendue. */
  const cancel = () => {
    request.current += 1;
    setState({ kind: 'idle' });
  };

  const locate = () => {
    if (!navigator.geolocation) return setState({ kind: 'unsupported' });
    setState({ kind: 'locating' });
    const id = ++request.current;
    // Page quittée ou demande abandonnée : ne rien modifier.
    const current = () => mounted.current && id === request.current;
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (!current()) return;
        if (!(coords.accuracy <= MAX_ACCURACY_M)) return setState({ kind: 'imprecise' });
        const position = { lat: coords.latitude, lng: coords.longitude };
        const best = nearestQuartier(latest.current.communes, position);
        if (!best) return setState({ kind: 'far' });
        latest.current.onFound(best.commune, best.quartier);
        setState({ kind: 'found', quartier: best.quartier });
      },
      (error) => {
        if (current()) setState({ kind: error.code === DENIED ? 'denied' : 'failed' });
      },
      { timeout: 10_000, maximumAge: 60_000 },
    );
  };

  return { state, locate, cancel };
}
