import { useNavigate } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';

/** Termine la session côté navigateur (le serveur l'a déjà révoquée) et retourne à l'accueil. */
export function useEndSession() {
  const { tokens, sessionExpired, leaving } = useServices();
  const navigate = useNavigate();
  return (destination: string) => {
    leaving.set(destination === '/');
    tokens.clear();
    sessionExpired.set(false);
    navigate(destination, { replace: true });
  };
}
