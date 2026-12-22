import { Navigate, Outlet } from 'react-router-dom';
import { useSession } from './useSession';

export function RequireAuth() {
  const { isAuthenticated } = useSession();
  return isAuthenticated ? <Outlet /> : <Navigate to="/connexion" replace />;
}
