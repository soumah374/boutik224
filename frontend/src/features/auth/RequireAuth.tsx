import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { useSession } from './useSession';

export function RequireAuth() {
  const { isAuthenticated } = useSession();
  const { pathname, search, hash } = useLocation();
  const { leaving } = useServices();
  // La page demandée est retenue (en mémoire d'historique) pour y revenir après la connexion.
  if (isAuthenticated) return <Outlet />;
  // Départ volontaire : la page protégée ne doit pas détourner le retour à l'accueil.
  if (leaving.get()) return <Navigate to="/" replace />;
  return <Navigate to="/connexion" replace state={{ from: pathname + search + hash }} />;
}
