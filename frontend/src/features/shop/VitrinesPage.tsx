import { House, LogIn, Store } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, Navigate } from 'react-router-dom';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useSession } from '../auth/useSession';
import { useProfile } from '../profile/profileApi';
import styles from './VitrinesPage.module.css';

/** Au-delà, la page s'affiche sans attendre le rôle. */
const ROLE_WAIT_MS = 4000;

/**
 * Destination publique de « Vitrine » hors démonstration : sans recherche (BE-030), on ne liste
 * rien ; on dit comment ouvrir une vitrine, et où gérer la sienne. Le professionnel connecté va
 * droit à la sienne ; tant que son rôle est inconnu, un lien l'y mène.
 */
export default function VitrinesPage() {
  const { t } = useTranslation();
  const { isAuthenticated } = useSession();
  const profile = useProfile({ enabled: isAuthenticated });
  const role = profile.data?.role;
  const stillOnPage = useStillOnPage();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), ROLE_WAIT_MS);
    return () => clearTimeout(timer);
  }, []);
  useDocumentTitle(t('vitrines.title'));
  const toOwnShop = isAuthenticated && role === 'pro';
  // Rôle connu après le départ, la page encore affichée : ne pas rediriger.
  if (toOwnShop && stillOnPage()) return <Navigate to="/vitrine" replace />;
  // Lecture en cours seulement : hors ligne ou en échec, la page s'affiche.
  if (toOwnShop || (isAuthenticated && profile.isLoading && !slow)) {
    return (
      <main className={styles.page}>
        <div role="status" aria-label={t('common.loading')} className="skeleton" />
      </main>
    );
  }
  return (
    <main className={styles.page}>
      <h1>{t('vitrines.title')}</h1>
      <p>{t('vitrines.how')}</p>
      {!isAuthenticated && (
        <>
          <h2>{t('vitrines.mine')}</h2>
          <Link
            className={cx(button.button, button.secondary, styles.action)}
            to="/connexion"
            state={{ from: '/vitrine' }}
          >
            <LogIn size={22} />
            <span>{t('vitrines.signIn')}</span>
          </Link>
        </>
      )}
      {isAuthenticated && role === undefined && (
        <Link className={cx(button.button, button.secondary, styles.action)} to="/vitrine" replace>
          <Store size={22} />
          <span>{t('profile.myShop')}</span>
        </Link>
      )}
      <Link className={cx(button.button, button.quiet, styles.action)} to="/">
        <House size={22} />
        <span>{t('soon.home')}</span>
      </Link>
    </main>
  );
}
