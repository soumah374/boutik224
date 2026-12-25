import { useCallback, useContext } from 'react';
import { UNSAFE_NavigationContext, useLocation } from 'react-router-dom';

/**
 * Pour une réponse qui arrive plus tard : l'adresse est-elle toujours celle de cette page ? À
 * appeler avant d'en changer.
 *
 * Seule l'adresse compte. Elle change dès l'appui, alors que la page reste affichée tant que le code
 * de la suivante n'est pas arrivé (`useDeferredValue` dans `AppRoutes`) ; et la personne peut être
 * revenue sur la page après que l'instance qui attendait la réponse a disparu.
 *
 * L'adresse du moment n'est donnée que par l'historique de React Router, accessible par une API
 * interne. Elle suppose `BrowserRouter` sans `basename` : voir useStillOnPage.test.tsx.
 */
export function useStillOnPage(): () => boolean {
  const { navigator } = useContext(UNSAFE_NavigationContext);
  const history = navigator as unknown as { location?: { pathname: string } };
  if (!history.location) {
    throw new Error('useStillOnPage : React Router n’expose plus l’adresse de l’historique.');
  }
  const { pathname } = useLocation();
  return useCallback(() => history.location?.pathname === pathname, [history, pathname]);
}
