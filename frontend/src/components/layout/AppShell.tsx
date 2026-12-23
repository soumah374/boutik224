import { CreditCard, House, Search, User } from 'lucide-react';
import { Suspense, useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Outlet, useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { BottomNav } from '../ui/BottomNav';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { OfflineBanner } from '../ui/OfflineBanner';
import { AppHeader } from './AppHeader';
import styles from './AppShell.module.css';
import { ContactSlotContext } from './contactSlot';
import { MotifSlotContext } from './motifSlot';

/** La vitrine professionnelle est rangée sous « Profil », le détail d'une carte sous « Cartes ». */
const sectionOf = (pathname: string) => {
  if (pathname.startsWith('/vitrine')) return '/profil';
  return pathname.startsWith('/cartes') ? '/cartes' : pathname;
};

export function PageSkeleton() {
  const { t } = useTranslation();
  return <div role="status" aria-label={t('common.loading')} className="skeleton" />;
}

/** En-tête, bandeau « Hors ligne », page courante et navigation basse. */
export function AppShell() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const { leaving } = useServices();
  const [motifs, setMotifs] = useState(0);
  const [contactSlot, setContactSlot] = useState<HTMLElement | null>(null);
  // Arrivé à l'accueil, le départ volontaire est terminé.
  useEffect(() => {
    if (pathname === '/') leaving.set(false);
  }, [pathname, leaving]);
  const claim = useCallback(() => {
    setMotifs((n) => n + 1);
    return () => setMotifs((n) => n - 1);
  }, []);
  const items = [
    { to: '/', label: t('nav.home'), icon: House },
    { to: '/recherche', label: t('nav.search'), icon: Search },
    { to: '/cartes', label: t('nav.cards'), icon: CreditCard },
    { to: '/profil', label: t('nav.profile'), icon: User },
  ];
  return (
    <MotifSlotContext.Provider value={claim}>
      <div className={styles.shell}>
        <AppHeader band={motifs === 0} />
        <div className={styles.offline}>
          <OfflineBanner global />
        </div>
        <div className={styles.content}>
          <ContactSlotContext.Provider value={contactSlot}>
            <ErrorBoundary resetKey={pathname}>
              <Suspense fallback={<PageSkeleton />}>
                <Outlet />
              </Suspense>
            </ErrorBoundary>
          </ContactSlotContext.Provider>
        </div>
        <div className={styles.bottom}>
          <div ref={setContactSlot} className={styles.slot} />
          <BottomNav items={items} current={sectionOf(pathname)} />
        </div>
      </div>
    </MotifSlotContext.Provider>
  );
}
