import { Outlet, useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { PageSkeleton } from '../../components/layout/AppShell';
import { Redirect } from '../../components/layout/Redirect';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { LegalGate } from '../legal/LegalGate';
import { useSession } from './useSession';

export function RequireAuth() {
  const { isAuthenticated } = useSession();
  const { pathname, search, hash, state } = useLocation();
  const { leaving } = useServices();
  const stillOnPage = useStillOnPage();
  // La page demandée est retenue (en mémoire d'historique) pour y revenir après la connexion.
  if (isAuthenticated) {
    return (
      <LegalGate>
        <Outlet />
      </LegalGate>
    );
  }
  // Une autre page est déjà demandée (ou la redirection déjà faite) et son code n'est pas arrivé :
  // rediriger encore la remplacerait, et bouclerait tant que cet écran reste affiché.
  if (!stillOnPage()) return <PageSkeleton />;
  // Départ volontaire : la page protégée ne doit pas détourner le retour à l'accueil.
  if (leaving.get()) return <Redirect to="/" replace />;
  // Venue de l'accueil des nouveaux venus, la personne entend le titre de la connexion.
  const { fromWelcome } = (state ?? {}) as { fromWelcome?: boolean };
  return (
    <Redirect
      to="/connexion"
      replace
      state={{ from: pathname + search + hash, ...(fromWelcome && { fromWelcome }) }}
    />
  );
}
