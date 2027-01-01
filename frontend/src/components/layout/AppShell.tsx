import { House, LayoutDashboard, Store, WalletCards } from 'lucide-react';
import { lazy, Suspense, useCallback, useEffect, useState, type ComponentType } from 'react';
import { useTranslation } from 'react-i18next';
import { Outlet, useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { useSession } from '../../features/auth/useSession';
import { useProfile } from '../../features/profile/profileApi';
import { useMyShop } from '../../features/shop/shopApi';
import { useAnnounceArrival } from '../../features/welcome/useAnnounceArrival';
import { BottomNav } from '../ui/BottomNav';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { OfflineBanner } from '../ui/OfflineBanner';
import { useMediaQuery } from '../ui/useMediaQuery';
import { AppHeader } from './AppHeader';
import { LegalLinks } from './LegalLinks';
import styles from './AppShell.module.css';
import { ContactSlotContext } from './contactSlot';
import { MotifSlotContext } from './motifSlot';

export interface ShellDemo {
  /** La vitrine d'exemple. */
  vitrine: string;
  Footer: ComponentType;
}

// Développement et `build:demo` seulement. La condition est écrite ici pour que la version de
// production n'embarque ni le pied de page ni les entrées de démonstration.
const DEMO: ShellDemo | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? { vitrine: '/shops/demo-aissatou', Footer: lazy(() => import('../../demo/DemoFooter')) }
    : null;

/** Pages publiques, qui portent le pied de page ; les autres ont leurs propres liens. */
const PUBLIC_PAGE = /^\/(bienvenue|recherche|cartes|vitrines|shops\/[^/]+|annonces\/[^/]+)?$/;

export function PageSkeleton() {
  const { t } = useTranslation();
  return <div role="status" aria-label={t('common.loading')} className="skeleton" />;
}

/** En-tête, bandeau « Hors ligne », page courante et navigation. */
export function AppShell({ demo = DEMO }: { demo?: ShellDemo | null }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const { leaving, loginResume } = useServices();
  const { isAuthenticated } = useSession();
  const wide = useMediaQuery('(min-width: 768px)');
  const [motifs, setMotifs] = useState(0);
  const [contactSlot, setContactSlot] = useState<HTMLElement | null>(null);
  useAnnounceArrival('contenu');
  // Arrivé à l'accueil, le départ volontaire est terminé.
  useEffect(() => {
    if (pathname === '/') leaving.set(false);
  }, [pathname, leaving]);
  // Le numéro gardé pour l’aide (FE-042) et les textes (FE-043) ne sert qu’à revenir à la connexion.
  useEffect(() => {
    if (!/^\/(aide|connexion|conditions|confidentialite)\/?$/.test(pathname)) loginResume.clear();
  }, [pathname, loginResume]);
  const claim = useCallback(() => {
    setMotifs((n) => n + 1);
    return () => setMotifs((n) => n - 1);
  }, []);

  // Jamais d'impasse : « Ma vitrine » au professionnel, la page publique tant que le rôle est
  // inconnu ; aux autres et sans session, la vitrine d'exemple ou la page publique.
  // Le rôle est lu dans le cache, jamais demandé ici : consulter une page publique n'envoie rien
  // de la session. Les pages qui le lisent (profil, vitrines) le font connaître.
  const role = useProfile({ enabled: false }).data?.role;
  // Remis en client, on garde le chemin de sa vitrine dès qu'un écran l'a lue.
  const owner = Boolean(useMyShop({ enabled: false }).data);
  const visitor = demo?.vitrine ?? '/vitrines';
  // Un client voit ce que voit un visiteur.
  const signedIn = role === undefined ? '/vitrines' : visitor;
  const mine = role === 'pro' || owner ? '/vitrine' : signedIn;
  const vitrine = isAuthenticated ? mine : visitor;
  const items = [
    { to: '/', label: t('nav.home'), icon: House },
    { to: '/cartes', label: t('nav.cards'), icon: WalletCards },
    { to: vitrine, label: t('nav.shop'), icon: Store },
    ...(isAuthenticated && role === 'admin'
      ? [{ to: '/administration', label: t('nav.admin'), icon: LayoutDashboard }]
      : []),
  ];
  // La fiche d'un autre commerçant (/shops/:id) n'est pas « Vitrine ».
  // Une sous-page reste dans sa rubrique.
  const section = ['/cartes', '/administration'].find((to) => pathname.startsWith(to));
  const current = /^\/vitrines?(\/|$)/.test(pathname) ? vitrine : (section ?? pathname);

  return (
    <MotifSlotContext.Provider value={claim}>
      <div className={styles.shell}>
        <a className={styles.skip} href="#contenu">
          {t('nav.skip')}
        </a>
        <AppHeader band={pathname === '/' && motifs === 0}>
          {wide && (
            <BottomNav
              variant="top"
              current={current}
              items={
                demo ? [...items, { to: '/style', label: t('nav.components'), icon: Store }] : items
              }
            />
          )}
        </AppHeader>
        <div className={styles.offline}>
          <OfflineBanner global />
        </div>
        <div id="contenu" className={styles.content} tabIndex={-1}>
          <ContactSlotContext.Provider value={contactSlot}>
            <ErrorBoundary resetKey={pathname}>
              <Suspense fallback={<PageSkeleton />}>
                <Outlet />
              </Suspense>
            </ErrorBoundary>
          </ContactSlotContext.Provider>
        </div>
        {(demo || PUBLIC_PAGE.test(pathname)) && (
          <footer className={styles.footer}>
            {PUBLIC_PAGE.test(pathname) && <LegalLinks />}
            {demo && (
              <Suspense fallback={null}>
                <demo.Footer />
              </Suspense>
            )}
          </footer>
        )}
        <div className={styles.bottom}>
          <div ref={setContactSlot} className={styles.slot} />
          {!wide && <BottomNav items={items} current={current} />}
        </div>
      </div>
    </MotifSlotContext.Provider>
  );
}
