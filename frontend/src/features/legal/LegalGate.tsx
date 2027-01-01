import { useRef, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { PageSkeleton } from '../../components/layout/AppShell';
import { Redirect } from '../../components/layout/Redirect';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useProfile } from '../profile/profileApi';

export const CONSENT_PATH = '/accord';

/**
 * Pages d'un compte : mène à la demande d'accord tant que des textes sont en attente. Décidé à
 * l'arrivée sur une page : un texte publié pendant une saisie ne la retire pas, la page suivante
 * demande. La page s'affiche sans attendre le profil.
 */
export function LegalGate({ children }: { children: ReactNode }) {
  const { pathname, search, hash } = useLocation();
  const stillOnPage = useStillOnPage();
  const legal = useProfile().data?.legal;
  /** Page déjà admise. */
  const admitted = useRef<string>();

  if (pathname === CONSENT_PATH || admitted.current === pathname || !legal) return children;
  if (!legal.published || legal.pending.length === 0) {
    admitted.current = pathname;
    return children;
  }
  if (!stillOnPage()) return <PageSkeleton />;
  return <Redirect to={CONSENT_PATH} replace state={{ from: pathname + search + hash }} />;
}
