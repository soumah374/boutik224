import { House, LogIn, Store } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, Navigate } from 'react-router-dom';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useSession } from '../auth/useSession';
import { useProfile } from '../profile/profileApi';
import styles from './VitrinesPage.module.css';

/**
 * Destination publique de « Vitrine » hors démonstration : sans recherche (BE-030), on ne liste
 * rien ; on dit comment ouvrir une vitrine, et où gérer la sienne. Le professionnel connecté va
 * droit à la sienne ; tant que son rôle est inconnu, un lien l'y mène.
 */
export default function VitrinesPage() {
  const { t } = useTranslation();
  const { isAuthenticated } = useSession();
  const role = useProfile({ enabled: isAuthenticated }).data?.role;
  useDocumentTitle(t('vitrines.title'));
  if (isAuthenticated && role === 'pro') return <Navigate to="/vitrine" replace />;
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
        <Link className={cx(button.button, button.secondary, styles.action)} to="/vitrine">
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
