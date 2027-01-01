import { useEffect, useRef, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { PageSkeleton } from '../../components/layout/AppShell';
import { Redirect } from '../../components/layout/Redirect';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useProfile } from '../profile/profileApi';
import { postponeKey } from './postpone';

export const CONSENT_PATH = '/accord';

/**
 * Pages d'un compte : mène à la demande d'accord tant que des textes sont en attente. Décidé à
 * l'arrivée sur une page : un texte publié pendant une saisie ne la retire pas, la page suivante
 * demande. La page s'affiche sans attendre le profil ; s'il arrive après le début d'une saisie,
 * elle reste aussi.
 */
export function LegalGate({ children }: { children: ReactNode }) {
  const { pathname, search, hash } = useLocation();
  const stillOnPage = useStillOnPage();
  const { consentPostponed } = useServices();
  const profile = useProfile().data;
  const legal = profile?.legal;
  /** Page déjà admise. */
  const admitted = useRef<string>();
  /** Page où la saisie a commencé avant de savoir s'il fallait un accord. */
  const typed = useRef<string>();

  useEffect(() => {
    if (legal) return;
    const note = () => void (typed.current = pathname);
    document.addEventListener('input', note, true);
    return () => document.removeEventListener('input', note, true);
  }, [legal, pathname]);

  if (pathname === CONSENT_PATH || admitted.current === pathname || !legal) return children;
  if (
    !legal.published ||
    legal.pending.length === 0 ||
    typed.current === pathname ||
    consentPostponed.key === postponeKey(profile)
  ) {
    admitted.current = pathname;
    return children;
  }
  if (!stillOnPage()) return <PageSkeleton />;
  return <Redirect to={CONSENT_PATH} replace state={{ from: pathname + search + hash }} />;
}
