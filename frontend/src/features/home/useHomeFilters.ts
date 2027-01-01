import { useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';

/** Les filtres de l'accueil, dans l'adresse. */
export const FILTERS = ['q', 'metier', 'commune', 'quartier'] as const;

type Filter = (typeof FILTERS)[number];

/**
 * Choix faits sur l'accueil, gardés dans l'adresse : ils survivent au retour arrière et se
 * partagent, sans rien écrire sur le téléphone.
 */
export function useHomeFilters() {
  const [params, setParams] = useSearchParams();
  const update = useCallback(
    (patch: Partial<Record<Filter, string>>) =>
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          for (const [name, value] of Object.entries(patch)) {
            if (value) next.set(name, value);
            else next.delete(name);
          }
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );
  const get = (name: Filter) => params.get(name) ?? '';
  return {
    q: get('q'),
    metier: get('metier'),
    commune: get('commune'),
    quartier: get('quartier'),
    update,
  };
}
