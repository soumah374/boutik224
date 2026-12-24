import { useEffect, useRef, useState } from 'react';
import { useStillOnPage } from '../../lib/useStillOnPage';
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
  const stillOnPage = useStillOnPage();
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
    // Demande abandonnée : ne rien modifier. Page quittée : ne pas toucher à l'adresse, mais finir
    // l'attente, car on peut y revenir avant même qu'elle ait disparu.
    const current = () => {
      // Une page rouverte est une autre instance : la demande de l'ancienne ne la concerne pas.
      if (!mounted.current || id !== request.current) return false;
      if (stillOnPage()) return true;
      setState({ kind: 'idle' });
      return false;
    };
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
