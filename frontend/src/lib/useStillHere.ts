import { useCallback, useContext, useEffect, useRef } from 'react';
import { UNSAFE_NavigationContext, useLocation } from 'react-router-dom';

/**
 * Pour une réponse qui arrive plus tard : la personne est-elle toujours sur cette page ? À appeler
 * avant de changer d'adresse.
 *
 * Le montage ne suffit pas. L'adresse change dès l'appui, mais la page reste affichée, donc montée,
 * tant que le code de la suivante n'est pas arrivé (transition React) : on lit l'adresse de
 * l'historique, que le routeur n'expose que par ce contexte. Sans `basename`, elle se compare
 * directement à celle du rendu.
 */
export function useStillHere(): () => boolean {
  const { navigator } = useContext(UNSAFE_NavigationContext);
  const history = navigator as unknown as { location: { pathname: string } };
  const { pathname } = useLocation();
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  return useCallback(
    () => mounted.current && history.location.pathname === pathname,
    [history, pathname],
  );
}
